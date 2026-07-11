"""Kaggle LinkedIn job postings bootstrap — one-off historical volume.

Dataset: https://www.kaggle.com/datasets/arshkon/linkedin-job-postings
~124k US postings (2023–2024) with full descriptions and salary columns.
Downloaded via kagglehub (public dataset, no credentials needed) into its
local cache; we record provenance instead of copying the CSV into data/raw.

This is a static bootstrap source for first-fill, not part of the weekly run,
so it overrides collect() directly: there are no API payloads to archive or
replay (kagglehub's cache already is the raw copy), and the recency filter
is disabled for it in config.toml (max_days_old = 0).
"""
import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

from .base import BaseCollector

DATASET = "arshkon/linkedin-job-postings"

# Description fields are big; default 128KB limit truncates rows.
csv.field_size_limit(sys.maxsize)


def _epoch_ms_to_date(value):
    try:
        return datetime.fromtimestamp(float(value) / 1000, tz=timezone.utc).date().isoformat()
    except (TypeError, ValueError):
        return None


def _num(value):
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


class KaggleLinkedinCollector(BaseCollector):
    source = "kaggle_linkedin"

    def fetch(self, limit=None):
        raise NotImplementedError(
            "kaggle_linkedin is a static dataset; use collect() directly"
        )

    def parse(self, payload):
        raise NotImplementedError(
            "kaggle_linkedin has no raw JSON payloads; use collect() directly"
        )

    def records_from_raw(self, run_date=None):
        raise NotImplementedError(
            "kaggle_linkedin archives no raw payloads; rerun collect() — "
            "kagglehub's dataset cache is the raw copy"
        )

    def collect(self, limit=None):
        import kagglehub

        path = kagglehub.dataset_download(DATASET)
        csv_path = None
        for candidate in ("postings.csv", "job_postings.csv"):
            matches = list(Path(path).rglob(candidate))
            if matches:
                csv_path = matches[0]
                break
        if csv_path is None:
            raise FileNotFoundError(f"no postings csv found under {path}")
        print(f"  kaggle: reading {csv_path}")

        records = []
        with open(csv_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                description = row.get("description") or ""
                if not description.strip():
                    continue
                records.append({
                    "source": self.source,
                    "source_job_id": str(row.get("job_id") or len(records)),
                    "title": row.get("title", ""),
                    "company": row.get("company_name") or None,
                    "location": row.get("location") or None,
                    "salary_min": _num(row.get("min_salary")),
                    "salary_max": _num(row.get("max_salary")),
                    "salary_currency": row.get("currency") or None,
                    "description": description,
                    "posted_date": _epoch_ms_to_date(
                        row.get("original_listed_time") or row.get("listed_time")
                    ),
                })
                if limit and len(records) >= limit:
                    break
        return self._apply_recency(records)
