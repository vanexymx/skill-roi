"""Arbeitnow job board API — free, paginated, full descriptions, no auth.

Docs: https://www.arbeitnow.com/blog/job-board-api
Mostly German/EU postings; useful extra volume, not the primary source.
"""
import time
from datetime import date

import requests

from .base import BaseCollector

API_URL = "https://www.arbeitnow.com/api/job-board-api"


class ArbeitnowCollector(BaseCollector):
    source = "arbeitnow"

    def fetch(self, limit=None):
        max_pages = int(self.options.get("max_pages") or 10)  # 100 jobs/page
        url = API_URL
        page = 1
        while url and page <= max_pages:
            resp = requests.get(url, timeout=60)
            resp.raise_for_status()
            payload = resp.json()
            yield f"page-{page}", payload
            url = (payload.get("links") or {}).get("next")
            page += 1
            time.sleep(1)

    def parse(self, payload):
        records = []
        for job in payload.get("data", []):
            posted = job.get("created_at")
            records.append({
                "source": self.source,
                "source_job_id": job["slug"],
                "title": job.get("title", ""),
                "company": job.get("company_name"),
                "location": job.get("location"),
                "salary_min": None,
                "salary_max": None,
                "salary_currency": None,
                "description": job.get("description", ""),
                "posted_date": date.fromtimestamp(posted).isoformat() if posted else None,
            })
        return records
