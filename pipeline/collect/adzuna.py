"""Adzuna search API — large volume + salary data, free registration required.

Register at https://developer.adzuna.com to get ADZUNA_APP_ID / ADZUNA_APP_KEY
(free tier: ~25 req/min, 250 req/day). Descriptions are truncated snippets, so
skill extraction recall is lower here; titles + salary signal still earn it a
place. Skipped gracefully when keys are not configured.

max_days_old is pushed down to the API (server-side date filter); the base
class applies the same window client-side for consistency with other sources.
"""
import time

import requests

from .base import BaseCollector

PER_PAGE = 50


class AdzunaCollector(BaseCollector):
    source = "adzuna"

    def fetch(self, limit=None):
        app_id = self.options.get("app_id", "")
        app_key = self.options.get("app_key", "")
        if not (app_id and app_key):
            print("  adzuna: ADZUNA_APP_ID/ADZUNA_APP_KEY not set, skipping")
            return

        country = self.options.get("country", "us")
        max_pages = int(self.options.get("max_pages") or 20)  # 20 x 50 = 1,000/run
        params = {
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": PER_PAGE,
            "content-type": "application/json",
        }
        max_days_old = int(self.options.get("max_days_old") or 0)
        if max_days_old:
            params["max_days_old"] = max_days_old

        for page in range(1, max_pages + 1):
            url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"
            resp = requests.get(url, params=params, timeout=60)
            resp.raise_for_status()
            payload = resp.json()
            if not payload.get("results"):
                break
            yield f"page-{page}", payload
            time.sleep(3)  # stay under 25 req/min

    def parse(self, payload):
        records = []
        for job in payload.get("results", []):
            records.append({
                "source": self.source,
                "source_job_id": str(job["id"]),
                "title": job.get("title", ""),
                "company": (job.get("company") or {}).get("display_name"),
                "location": (job.get("location") or {}).get("display_name"),
                "salary_min": job.get("salary_min"),
                "salary_max": job.get("salary_max"),
                "salary_currency": None,  # implied by country endpoint
                "description": job.get("description", ""),
                "posted_date": (job.get("created") or "")[:10] or None,
            })
        return records
