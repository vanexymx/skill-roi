"""Remotive public API — remote tech jobs, full HTML descriptions, no auth.

Docs: https://github.com/remotive-com/remote-jobs-api
Terms ask for low polling frequency; one call per pipeline run is fine.
"""
import requests

from .base import BaseCollector

API_URL = "https://remotive.com/api/remote-jobs"


class RemotiveCollector(BaseCollector):
    source = "remotive"

    def fetch(self, limit=None):
        # config limit (0 = no cap) applies unless the caller passes one
        limit = limit or int(self.options.get("limit") or 0) or None
        params = {"limit": limit} if limit else {}
        resp = requests.get(API_URL, params=params, timeout=60)
        resp.raise_for_status()
        yield "remote-jobs", resp.json()

    def parse(self, payload):
        records = []
        for job in payload.get("jobs", []):
            records.append({
                "source": self.source,
                "source_job_id": str(job["id"]),
                "title": job.get("title", ""),
                "company": job.get("company_name"),
                "location": job.get("candidate_required_location"),
                "salary_min": None,          # Remotive salary is free text; kept in raw
                "salary_max": None,
                "salary_currency": None,
                "description": job.get("description", ""),
                "posted_date": (job.get("publication_date") or "")[:10] or None,
            })
        return records
