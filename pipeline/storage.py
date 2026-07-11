"""Local file sink: pipeline outputs as CSVs, no database required.

One folder per run date, mirroring the three Postgres tables the pipeline
would otherwise populate:

    <processed_dir>/<run-date>/jobs.csv
    <processed_dir>/<run-date>/job_skills.csv
    <processed_dir>/<run-date>/career_skill_summary.csv

The csv module's quoting handles multi-line descriptions, so the files
round-trip cleanly and open in Excel.
"""
import csv
from datetime import date
from pathlib import Path

JOB_COLUMNS = [
    "source", "source_job_id", "title", "normalized_title", "company",
    "location", "salary_min", "salary_max", "salary_currency",
    "posted_date", "content_hash", "description",
]
PAIR_COLUMNS = ["source", "source_job_id", "skill_name", "category"]
SUMMARY_COLUMNS = [
    "snapshot_date", "job_title", "skill_name", "category",
    "frequency", "job_count", "frequency_pct",
]


class LocalStore:
    """Writes pipeline outputs for one run date."""

    def __init__(self, processed_dir, run_date=None):
        self.run_date = run_date or date.today()
        self.out_dir = Path(processed_dir) / self.run_date.isoformat()
        self.out_dir.mkdir(parents=True, exist_ok=True)

    def _write(self, name, columns, rows) -> Path:
        path = self.out_dir / name
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        return path

    def save_jobs(self, batch) -> Path:
        return self._write("jobs.csv", JOB_COLUMNS, batch)

    def save_job_skills(self, pairs) -> Path:
        return self._write("job_skills.csv", PAIR_COLUMNS, pairs)

    def save_summary(self, rows) -> Path:
        return self._write("career_skill_summary.csv", SUMMARY_COLUMNS, rows)
