"""Abstract base collector: fetch raw payloads, archive them, parse records.

Subclasses implement `fetch()` (source API -> raw payloads) and `parse()`
(one payload -> common-shape records); the base class owns raw archiving,
the limit cap, and the generic max_days_old recency filter.

The fetch/parse split lets the same class serve two execution modes:
  - standalone:   collect() does fetch -> archive -> parse in one process
  - orchestrated: a collect task fetches and archives payloads; a separate
                  downstream task rebuilds records via records_from_raw()

Common record shape (consumed by transform.JobProcessor):
    source, source_job_id, title, company, location,
    salary_min, salary_max, salary_currency,
    description (may contain HTML), posted_date (YYYY-MM-DD or None)
"""
import json
from abc import ABC, abstractmethod
from datetime import date, timedelta
from pathlib import Path


class BaseCollector(ABC):
    source: str = ""  # subclass must set; used for raw dir + jobs.source

    def __init__(self, options=None, raw_dir="data/raw", run_date=None):
        self.options = dict(options or {})
        self.raw_dir = Path(raw_dir)
        self.run_date = run_date or date.today()

    # ── subclass contract ──────────────────────────────────────────────

    @abstractmethod
    def fetch(self, limit=None):
        """Call the source API; yield (payload_name, payload) pairs.
        Lazy generators are preferred so the limit cap stops paging early."""

    @abstractmethod
    def parse(self, payload) -> list:
        """One raw payload -> list of common-shape record dicts."""

    # ── shared behavior ────────────────────────────────────────────────

    def collect(self, limit=None) -> list:
        """Standalone mode: fetch -> archive raw -> parse -> filter."""
        records = []
        for name, payload in self.fetch(limit=limit):
            self.save_raw(name, payload)
            records.extend(self.parse(payload))
            if limit and len(records) >= limit:
                records = records[:limit]
                break
        return self._apply_recency(records)

    def records_from_raw(self, run_date=None) -> list:
        """Re-parse payloads archived for a run date, so a separate
        process can consume what a collect task fetched. Also the replay
        path for reprocessing after cleaner fixes."""
        day = (run_date or self.run_date).isoformat()
        run_dir = self.raw_dir / self.source / day
        if not run_dir.is_dir():
            return []
        records = []
        for path in sorted(run_dir.glob("*.json")):
            records.extend(self.parse(json.loads(path.read_text())))
        return self._apply_recency(records)

    def save_raw(self, name: str, payload) -> Path:
        out_dir = self.raw_dir / self.source / self.run_date.isoformat()
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{name}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False))
        return path

    def _apply_recency(self, records: list) -> list:
        """Drop postings older than max_days_old (0/absent = keep all).
        Records without a posted_date are kept — unknown is not old."""
        days = int(self.options.get("max_days_old") or 0)
        if not days:
            return records
        cutoff = (date.today() - timedelta(days=days)).isoformat()
        return [
            r for r in records
            if not r.get("posted_date") or r["posted_date"] >= cutoff
        ]
