"""Processing (ETL Transform + Load): common-shape records -> jobs table.

- Strips HTML from descriptions (Remotive/Arbeitnow return HTML).
- Normalizes titles ("Sr. Data Engineer (Remote) - NYC" -> "data engineer").
- Dedupes via UNIQUE(source, source_job_id) and content_hash.

The transforms (strip_html, normalize_title, content_hash) stay module-level
pure functions so they are unit-testable without a database; JobProcessor
owns the dedupe/load cycle against a connection.
"""
import hashlib
import re
from html import unescape
from html.parser import HTMLParser


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.chunks = []

    def handle_data(self, data):
        self.chunks.append(data)


def strip_html(text: str) -> str:
    if "<" not in text:
        return text
    parser = _TextExtractor()
    parser.feed(unescape(text))
    return re.sub(r"[ \t]+", " ", " ".join(parser.chunks)).strip()


# Tokens that carry no role information once removed from a title.
_SENIORITY = (
    r"senior|sr\.?|junior|jr\.?|lead|principal|staff|chief|head of|entry[- ]?level|"
    r"mid[- ]?level|intern(?:ship)?|trainee|graduate|associate|apprentice|"
    r"vice president|vp|director of|expert"
)
_NOISE = (
    r"remote|hybrid|on[- ]?site|full[- ]?time|part[- ]?time|contract|freelance|"
    r"permanent|temporary|urgent|immediate start|m/w/d|w/m/d|f/m/x|m/f/d|all genders"
)


def normalize_title(title: str) -> str:
    t = title.lower()
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", t)          # parentheticals
    t = re.split(r"\s*[,|]\s*|\s+[-–—/]\s+", t)[0]       # keep segment before separator
    t = re.sub(rf"\b(?:{_SENIORITY})\b", " ", t)
    t = re.sub(rf"\b(?:{_NOISE})\b", " ", t)
    t = re.sub(r"\b(?:i{1,3}|iv|v|\d+)\b\s*$", " ", t)   # trailing levels: II, III, 2
    t = re.sub(r"[^a-z0-9+#./& ]", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .")
    return t or title.lower().strip()


def content_hash(title, company, description) -> str:
    basis = f"{(title or '').lower()}|{(company or '').lower()}|{(description or '')[:2000].lower()}"
    return hashlib.sha256(basis.encode()).hexdigest()


def clean_records(records, seen_hashes=None) -> list:
    """Strip/normalize records and drop duplicates. Pure transform — no
    database. `seen_hashes` (a mutable set) is consulted and updated, so
    callers can dedupe across batches/sources by passing the same set."""
    seen = seen_hashes if seen_hashes is not None else set()
    batch = []
    for rec in records:
        title = (rec.get("title") or "").strip()
        if not title:
            continue
        description = strip_html(rec.get("description") or "")
        chash = content_hash(title, rec.get("company"), description)
        if chash in seen:
            continue  # cross-source / re-posted duplicate
        seen.add(chash)
        batch.append({
            **rec,
            "title": title,
            "normalized_title": normalize_title(title),
            "description": description,
            "content_hash": chash,
        })
    return batch


INSERT_SQL = """
INSERT INTO jobs (source, source_job_id, title, normalized_title, company,
                  location, salary_min, salary_max, salary_currency,
                  description, content_hash, posted_date)
VALUES (%(source)s, %(source_job_id)s, %(title)s, %(normalized_title)s,
        %(company)s, %(location)s, %(salary_min)s, %(salary_max)s,
        %(salary_currency)s, %(description)s, %(content_hash)s, %(posted_date)s)
ON CONFLICT (source, source_job_id) DO NOTHING
"""


class JobProcessor:
    """Cleans collector records and loads them into the jobs table."""

    def __init__(self, conn):
        self.conn = conn

    def clean(self, records) -> list:
        """clean_records() seeded with the hashes already in the database."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT content_hash FROM jobs WHERE content_hash IS NOT NULL")
            existing = {row[0] for row in cur.fetchall()}
        return clean_records(records, existing)

    def load(self, batch) -> int:
        """Insert cleaned rows; returns number of newly inserted rows."""
        inserted = 0
        with self.conn.cursor() as cur:
            for i in range(0, len(batch), 500):
                chunk = batch[i:i + 500]
                cur.executemany(INSERT_SQL, chunk)
                inserted += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        self.conn.commit()
        return inserted

    def clean_and_load(self, records) -> int:
        return self.load(self.clean(records))
