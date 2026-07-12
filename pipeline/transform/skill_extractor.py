"""Skill extractor: match skill_aliases against job descriptions -> job_skills.

Matching rules:
- One compiled alternation regex over title + description, longest alias first.
- Custom boundaries instead of \\b so 'c++', 'c#', '.net' match correctly and
  'r' doesn't fire inside 'river'.
- A few aliases are real words when lowercased ('go', 'r', 'c'); those only
  count when they appear with canonical casing in the original text (Go, R, C).

SkillExtractor is a class because the compiled matcher is real state: built
once from the taxonomy, reused across every batch. The taxonomy can come
from the database (`from_db`, aliases map to skill_ids) or from the taxonomy
CSV (`from_csv`, aliases map to skill names — no database needed).
"""
import csv
import re

# alias -> required exact casing in the original text
CASE_SENSITIVE = {"go": "Go", "r": "R", "c": "C", "d3": "D3"}

_BOUNDARY_L = r"(?<![a-z0-9+#])"
_BOUNDARY_R = r"(?![a-z0-9+#])"


def _norm(alias: str) -> str:
    """Collapse whitespace/hyphen runs so matched text maps back to its alias."""
    return re.sub(r"[\s\-]+", " ", alias)


def load_taxonomy_csv(path):
    """Taxonomy CSV -> (alias -> skill name, skill name -> category).
    Aliases are lowercased; every skill's lowercased name aliases itself."""
    alias_to_skill, categories = {}, {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            name = row["skill_name"].strip()
            categories[name] = row.get("category", "").strip()
            aliases = {name.lower()}
            aliases.update(
                a.strip().lower()
                for a in (row.get("aliases") or "").split("|") if a.strip()
            )
            for alias in aliases:
                alias_to_skill[alias] = name
    return alias_to_skill, categories


class SkillExtractor:
    """Matches taxonomy aliases in job text; DB and file modes."""

    def __init__(self, alias_to_skill, conn=None, categories=None):
        self.conn = conn
        self.categories = categories or {}  # skill value -> category (csv mode)
        self._rx_i, self._rx_s, self._lookup = self._build_matcher(alias_to_skill)

    @classmethod
    def from_db(cls, conn):
        """Aliases from the skill_aliases table; values are skill_ids."""
        with conn.cursor() as cur:
            cur.execute("SELECT alias, skill_id FROM skill_aliases")
            return cls(dict(cur.fetchall()), conn=conn)

    @classmethod
    def from_csv(cls, path):
        """Aliases from the taxonomy CSV (skill_name, category, aliases
        pipe-separated); values are skill names. No database."""
        alias_to_skill, categories = load_taxonomy_csv(path)
        return cls(alias_to_skill, categories=categories)

    @staticmethod
    def _build_matcher(alias_to_skill):
        """Returns (case-insensitive regex, case-sensitive regex, lookup)."""
        insensitive, sensitive = [], []
        lookup = {}
        for alias, skill_id in alias_to_skill.items():
            lookup[_norm(alias)] = skill_id
        for alias in sorted(alias_to_skill, key=len, reverse=True):
            # Let spaces/hyphens in aliases match either form in the text.
            pattern = re.sub(r"(\\ |\\\-)", r"[\\s\\-]+", re.escape(alias))
            if alias in CASE_SENSITIVE:
                sensitive.append(
                    _BOUNDARY_L.replace("a-z", "A-Za-z")
                    + re.escape(CASE_SENSITIVE[alias])
                    + _BOUNDARY_R.replace("a-z", "A-Za-z")
                )
            else:
                insensitive.append(_BOUNDARY_L + pattern + _BOUNDARY_R)
        rx_i = re.compile("|".join(insensitive), re.IGNORECASE) if insensitive else None
        rx_s = re.compile("|".join(sensitive)) if sensitive else None
        return rx_i, rx_s, lookup

    def extract_skills(self, text) -> set:
        found = set()
        if self._rx_i:
            for m in self._rx_i.finditer(text):
                skill_id = self._lookup.get(_norm(m.group(0).lower()))
                if skill_id:
                    found.add(skill_id)
        if self._rx_s:
            for m in self._rx_s.finditer(text):
                skill_id = self._lookup.get(m.group(0).lower())
                if skill_id:
                    found.add(skill_id)
        return found

    def extract_pairs(self, records) -> list:
        """File mode: extract skills from in-memory cleaned records.
        Returns rows for job_skills.csv (skill_name + category)."""
        pairs = []
        for rec in records:
            text = f"{rec.get('title', '')}\n{rec.get('description') or ''}"
            for skill in sorted(self.extract_skills(text), key=str):
                pairs.append({
                    "source": rec.get("source"),
                    "source_job_id": rec.get("source_job_id"),
                    "skill_name": skill,
                    "category": self.categories.get(skill, ""),
                })
        return pairs

    def run(self, batch_size=1000) -> int:
        """DB mode: extract for all jobs not yet in job_skills. Returns pairs inserted."""
        total_pairs = 0
        last_id = 0
        while True:
            with self.conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT j.job_id, j.title, j.description
                    FROM jobs j
                    WHERE j.job_id > %s
                      AND NOT EXISTS (SELECT 1 FROM job_skills js WHERE js.job_id = j.job_id)
                    ORDER BY j.job_id
                    LIMIT %s
                    """,
                    (last_id, batch_size),
                )
                rows = cur.fetchall()
                if not rows:
                    break
                pairs = []
                for job_id, title, description in rows:
                    text = f"{title}\n{description or ''}"
                    for skill_id in self.extract_skills(text):
                        pairs.append((job_id, skill_id))
                    last_id = job_id
                if pairs:
                    cur.executemany(
                        "INSERT INTO job_skills (job_id, skill_id) VALUES (%s, %s) "
                        "ON CONFLICT DO NOTHING",
                        pairs,
                    )
                    total_pairs += len(pairs)
            self.conn.commit()
        return total_pairs
