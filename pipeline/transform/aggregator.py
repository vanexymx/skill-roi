"""Aggregator: recompute career_skill_summary for one snapshot_date.

Upsert keyed on (snapshot_date, job_title, skill_id), so re-running the
pipeline on the same day refreshes that day's snapshot instead of duplicating.

Scheduled reruns for a past date should pass that date as snapshot_date so
the refreshed rows land on the correct snapshot.

summarize_records() is the file-mode equivalent: same title × skill counting
over in-memory records/pairs, no database.
"""
from collections import Counter
from datetime import date


def summarize_records(records, pairs, min_jobs_per_title=2, snapshot_date=None):
    """Compute career_skill_summary rows from cleaned records + skill pairs.
    Mirrors SUMMARY_SQL: only titles with >= min_jobs_per_title postings."""
    snapshot = (snapshot_date or date.today()).isoformat()
    title_of = {}
    job_count = Counter()
    for rec in records:
        title = rec.get("normalized_title") or ""
        if not title:
            continue
        title_of[(rec.get("source"), rec.get("source_job_id"))] = title
        job_count[title] += 1

    freq = Counter()
    category_of = {}
    for pair in pairs:
        title = title_of.get((pair.get("source"), pair.get("source_job_id")))
        if not title or job_count[title] < min_jobs_per_title:
            continue
        freq[(title, pair["skill_name"])] += 1
        category_of[pair["skill_name"]] = pair.get("category", "")

    rows = []
    for (title, skill), frequency in freq.items():
        total = job_count[title]
        rows.append({
            "snapshot_date": snapshot,
            "job_title": title,
            "skill_name": skill,
            "category": category_of.get(skill, ""),
            "frequency": frequency,
            "job_count": total,
            "frequency_pct": round(100.0 * frequency / total, 2),
        })
    rows.sort(key=lambda r: (r["job_title"], -r["frequency"], r["skill_name"]))
    return rows

SUMMARY_SQL = """
WITH titled AS (
    SELECT normalized_title, count(*) AS job_count
    FROM jobs
    WHERE normalized_title IS NOT NULL AND normalized_title <> ''
    GROUP BY normalized_title
    HAVING count(*) >= %(min_jobs)s
)
INSERT INTO career_skill_summary
    (snapshot_date, job_title, skill_id, frequency, job_count, frequency_pct)
SELECT %(snapshot)s,
       j.normalized_title,
       js.skill_id,
       count(*) AS frequency,
       t.job_count,
       round(100.0 * count(*) / t.job_count, 2)
FROM jobs j
JOIN job_skills js USING (job_id)
JOIN titled t ON t.normalized_title = j.normalized_title
GROUP BY j.normalized_title, js.skill_id, t.job_count
ON CONFLICT (snapshot_date, job_title, skill_id) DO UPDATE
SET frequency = EXCLUDED.frequency,
    job_count = EXCLUDED.job_count,
    frequency_pct = EXCLUDED.frequency_pct
"""


class SummaryAggregator:
    """Upserts the per-title skill-frequency snapshot."""

    def __init__(self, conn, min_jobs_per_title=2):
        self.conn = conn
        self.min_jobs_per_title = min_jobs_per_title

    def run(self, snapshot_date=None) -> int:
        snapshot = snapshot_date or date.today()
        with self.conn.cursor() as cur:
            cur.execute(SUMMARY_SQL, {
                "snapshot": snapshot,
                "min_jobs": self.min_jobs_per_title,
            })
            rows = cur.rowcount
        self.conn.commit()
        return rows
