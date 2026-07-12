"""Publish pipeline outputs as the static site's JSON datasets.

Reads one processed run (default: the latest under processed_dir) and
writes what the page in docs/ fetches:

    docs/data/index.json          [{ title, slug, job_count }] — search box
    docs/data/roles/<slug>.json   { title, snapshot_date, job_count,
                                    skills: [{ name, category, freq, pct }] }
    docs/data/meta.json           run date, totals, source list
    docs/data/skills.json         { alias (lowercase): canonical skill name }
                                  — client-side matching for the gap checker
    docs/data/courses.json        { skill name: [{ platform, name, url, free }] }

    python -m pipeline.publish                  # latest run
    python -m pipeline.publish --date 2026-07-11
"""
import argparse
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from .config import PROJECT_ROOT, load_settings
from .transform.skill_extractor import load_taxonomy_csv

SITE_DATA_DIR = PROJECT_ROOT / "docs" / "data"


def slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "role"


def latest_run_dir(processed_dir: Path) -> Path:
    runs = sorted(
        d for d in processed_dir.iterdir()
        if d.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d.name)
    )
    if not runs:
        raise SystemExit(f"no processed runs under {processed_dir} — "
                         f"run the pipeline first")
    return runs[-1]


def read_summary(run_dir: Path) -> dict:
    """career_skill_summary.csv -> {title: {snapshot_date, job_count, skills}}."""
    roles = {}
    with open(run_dir / "career_skill_summary.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            role = roles.setdefault(row["job_title"], {
                "snapshot_date": row["snapshot_date"],
                "job_count": int(row["job_count"]),
                "skills": [],
            })
            role["skills"].append({
                "name": row["skill_name"],
                "category": row["category"],
                "freq": int(row["frequency"]),
                "pct": float(row["frequency_pct"]),
            })
    for role in roles.values():
        role["skills"].sort(key=lambda s: (-s["pct"], s["name"]))
    return roles


def read_jobs_meta(run_dir: Path) -> dict:
    total, sources = 0, set()
    with open(run_dir / "jobs.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            total += 1
            sources.add(row["source"])
    return {"total_jobs": total, "sources": sorted(sources)}


def read_courses(path: Path) -> dict:
    """courses.csv -> {skill_name: [{platform, name, url, free}]}."""
    courses = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            courses.setdefault(row["skill_name"], []).append({
                "platform": row["platform"],
                "name": row["course_name"],
                "url": row["url"],
                "free": row["is_free"].strip().lower() == "true",
            })
    return courses


def publish_reference(settings, out_dir: Path) -> tuple:
    """Taxonomy-derived reference data the page loads once per visit."""
    alias_to_skill, _ = load_taxonomy_csv(settings.taxonomy_csv)
    (out_dir / "skills.json").write_text(
        json.dumps(alias_to_skill, ensure_ascii=False), encoding="utf-8")
    courses = read_courses(settings.courses_csv)
    (out_dir / "courses.json").write_text(
        json.dumps(courses, ensure_ascii=False), encoding="utf-8")
    return len(alias_to_skill), len(courses)


def publish(run_dir: Path, out_dir: Path) -> dict:
    roles = read_summary(run_dir)

    # Stable slug per title; suffix the rare collision after normalization.
    slugs = {}
    for title in sorted(roles):
        slug, n = slugify(title), 2
        while slug in slugs.values():
            slug = f"{slugify(title)}-{n}"
            n += 1
        slugs[title] = slug

    roles_dir = out_dir / "roles"
    roles_dir.mkdir(parents=True, exist_ok=True)
    for stale in roles_dir.glob("*.json"):
        stale.unlink()

    for title, role in roles.items():
        payload = {"title": title, "slug": slugs[title], **role}
        (roles_dir / f"{slugs[title]}.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    index = sorted(
        ({"title": t, "slug": slugs[t], "job_count": r["job_count"]}
         for t, r in roles.items()),
        key=lambda e: (-e["job_count"], e["title"]),
    )
    (out_dir / "index.json").write_text(
        json.dumps(index, ensure_ascii=False), encoding="utf-8")

    meta = {
        "snapshot_date": run_dir.name,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "role_count": len(roles),
        **read_jobs_meta(run_dir),
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", default=None, help="config environment")
    parser.add_argument("--date", default=None,
                        help="processed run date YYYY-MM-DD (default: latest)")
    parser.add_argument("--out", default=None,
                        help=f"output dir (default: {SITE_DATA_DIR})")
    args = parser.parse_args(argv)

    settings = load_settings(args.env)
    run_dir = (settings.processed_dir / args.date if args.date
               else latest_run_dir(settings.processed_dir))
    if not run_dir.is_dir():
        raise SystemExit(f"no processed run at {run_dir}")

    out_dir = Path(args.out) if args.out else SITE_DATA_DIR
    meta = publish(run_dir, out_dir)
    n_aliases, n_course_skills = publish_reference(settings, out_dir)
    print(f"[publish] {meta['role_count']} roles from {meta['total_jobs']} jobs "
          f"({run_dir.name}) -> {out_dir}")
    print(f"[publish] reference: {n_aliases} aliases, "
          f"courses for {n_course_skills} skills")
    return 0


if __name__ == "__main__":
    sys.exit(main())
