"""Single-entry pipeline orchestrator: collect -> transform (clean -> skills -> rank).

Examples:
    # Local run, no database: CSVs land under data/processed/<date>/
    python -m pipeline.run_pipeline

    # Sandbox / prod: load into Postgres (config/config.<env>.toml)
    python -m pipeline.run_pipeline --env sandbox

    # One-off historical bootstrap (~124k postings available; cap with --limit)
    python -m pipeline.run_pipeline --env sandbox --sources kaggle_linkedin --limit 20000

Each environment is a file under pipeline/config/ (see config.py). The sink
setting decides where results go: "local" writes CSVs, "postgres" loads the
database. An external scheduler can also run the stages as separate tasks by
calling the same classes directly (collect -> JobProcessor ->
SkillExtractor -> SummaryAggregator).
"""
import argparse
import sys
import time
from datetime import date

from . import db
from .collect import COLLECTORS
from .config import load_settings
from .storage import LocalStore
from .transform import (
    JobProcessor,
    SkillExtractor,
    SummaryAggregator,
    clean_records,
    summarize_records,
)


def collect_source(name, settings, limit):
    collector = COLLECTORS[name](
        options=settings.source_options(name),
        raw_dir=settings.raw_dir,
    )
    print(f"[collect] {name} ...")
    return collector.collect(limit=limit)


def run_local(settings, sources, args):
    """File sink: clean -> CSVs, skills from the taxonomy CSV, no database."""
    store = LocalStore(settings.processed_dir)
    seen_hashes = set()
    batch = []
    for name in sources:
        records = collect_source(name, settings, args.limit)
        cleaned = clean_records(records, seen_hashes)
        batch.extend(cleaned)
        print(f"[process] {name}: {len(records)} fetched, {len(cleaned)} kept after dedupe")
    jobs_path = store.save_jobs(batch)

    print("[extract] matching skill aliases (taxonomy CSV) ...")
    extractor = SkillExtractor.from_csv(settings.taxonomy_csv)
    pairs = extractor.extract_pairs(batch)
    store.save_job_skills(pairs)
    print(f"[extract] {len(pairs)} job-skill pairs")

    if not args.skip_aggregate:
        snapshot = date.fromisoformat(args.snapshot_date) if args.snapshot_date else None
        rows = summarize_records(batch, pairs, settings.min_jobs_per_title, snapshot)
        store.save_summary(rows)
        print(f"[aggregate] {len(rows)} summary rows")

    print(f"[done] {len(batch)} jobs -> {jobs_path.parent}")


def run_postgres(settings, sources, args):
    """Database sink: dedupe against and load into Postgres."""
    conn = db.connect(settings)
    try:
        processor = JobProcessor(conn)
        total_new = 0
        for name in sources:
            records = collect_source(name, settings, args.limit)
            new = processor.clean_and_load(records)
            total_new += new
            print(f"[process] {name}: {len(records)} fetched, {new} new jobs inserted")

        print("[extract] matching skill aliases ...")
        pairs = SkillExtractor.from_db(conn).run()
        print(f"[extract] {pairs} job-skill pairs inserted")

        if not args.skip_aggregate:
            snapshot = (date.fromisoformat(args.snapshot_date)
                        if args.snapshot_date else None)
            aggregator = SummaryAggregator(conn, settings.min_jobs_per_title)
            rows = aggregator.run(snapshot_date=snapshot)
            print(f"[aggregate] {rows} summary rows upserted for the snapshot")

        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM jobs")
            jobs_total = cur.fetchone()[0]
        print(f"[done] +{total_new} new jobs (db total {jobs_total})")
    finally:
        conn.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", default=None,
                        help="environment: config/config[.<env>].toml "
                             "(default: $PIPELINE_ENV or 'local')")
    parser.add_argument("--sources", default=None,
                        help="comma-separated collector names "
                             "(default: sources list from config)")
    parser.add_argument("--limit", type=int, default=None,
                        help="max postings per source")
    parser.add_argument("--snapshot-date", default=None,
                        help="snapshot date YYYY-MM-DD (default: today; "
                             "scheduled reruns should pass their run date)")
    parser.add_argument("--skip-aggregate", action="store_true",
                        help="collect/process/extract only")
    args = parser.parse_args(argv)

    settings = load_settings(args.env)
    sources = ([s.strip() for s in args.sources.split(",") if s.strip()]
               if args.sources else settings.sources)
    unknown = [s for s in sources if s not in COLLECTORS]
    if unknown:
        parser.error(f"unknown sources: {', '.join(unknown)} "
                     f"(available: {', '.join(sorted(COLLECTORS))})")

    print(f"[config]  env={settings.env}  sink={settings.sink}")
    t0 = time.time()
    if settings.sink == "postgres":
        run_postgres(settings, sources, args)
    else:
        run_local(settings, sources, args)
    print(f"[time] {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
