# pipeline/

The weekly ETL in two modules — **collect** (fetch + archive) →
**transform** (clean + skill extraction + ranking) — orchestrated by
`run_pipeline.py`.

```bash
# Local run — no database needed; CSVs land under data/processed/<date>/
python -m pipeline.run_pipeline

# Sandbox / prod — load into Postgres (needs config/config.<env>.toml)
python -m pipeline.run_pipeline --env sandbox

# One-off historical bootstrap (~124k LinkedIn postings; cap with --limit)
python -m pipeline.run_pipeline --sources kaggle_linkedin --limit 20000
```

Flags: `--env`, `--sources`, `--limit`, `--snapshot-date` (rerun for a past
date), `--skip-aggregate`.

## Configuration — config/ (one file per environment)

```
config/config.toml           local    committed   sink = "local"  (CSV files)
config/config.sandbox.toml   sandbox  gitignored  sink = "postgres"
config/config.prod.toml      prod     gitignored  sink = "postgres"
```

`--env <name>` (or `PIPELINE_ENV`) picks the file; non-local files are
merged over `config.toml`, so they only state what differs — typically
`sink` and `[database]`. Shared settings live in `config.toml`:

- `sink` — `"local"` writes CSVs under `processed_dir`; `"postgres"` loads
  a database
- `sources` — which collectors the default run uses
- `max_days_old` — generic recency window (adzuna pushes it to the API;
  others filter after parsing; kaggle disables it)
- `raw_dir` / `processed_dir` — raw payload archive / local-sink output
- `taxonomy_csv` — alias source for skill extraction in local mode

Credentials: keep them in the gitignored env files or in env vars —
`DATABASE_URL` is the fallback when an env file has no `[database]`, and
`ADZUNA_APP_ID`/`ADZUNA_APP_KEY` always come from the environment.

**The pipeline is self-contained:** with the default local sink it needs no
running database — the whole flow (collect → clean → extract → aggregate)
produces `jobs.csv`, `job_skills.csv`, and `career_skill_summary.csv`.

## Modules

- `collect/` — one class per source, all subclassing `base.BaseCollector`;
  the `COLLECTORS` registry maps name → class. Collectors split `fetch()`
  (API → raw payloads, archived under `data/raw/<source>/<date>/`) from
  `parse()` (payload → common-shape records), so records can be rebuilt
  from archived payloads via `records_from_raw()` without re-fetching.
- `transform/` — `JobProcessor` (HTML strip, title normalization
  `Sr. Data Engineer (Remote)` → `data engineer`, dedupe via
  `(source, source_job_id)` + `content_hash`), `SkillExtractor`
  (alias-regex matching with custom word boundaries; handles `c++`, `.net`;
  case-sensitive guard for ambiguous `Go`/`R`/`C`), and `SummaryAggregator`
  (role × skill × `snapshot_date` ranking).
- `storage.py` — `LocalStore`: the file sink (one CSV per dataset per run
  date under `data/processed/`)
- `publish.py` — latest run → `docs/data/*.json` (role index + one file
  per role + meta), plus taxonomy reference data (alias map for the
  client-side gap checker, course catalog), all fetched by the site in
  `docs/`
- `run_pipeline.py` — single-entry orchestrator

## Data sources (researched 2026-06-12)

Major boards (LinkedIn, Indeed, Glassdoor, JobStreet) prohibit scraping, so we
use legal APIs and public datasets. The hard requirement is **full job
descriptions** — that's what skill extraction reads.

| Source | Auth | Volume | Descriptions | Role in pipeline |
|---|---|---|---|---|
| [Kaggle: LinkedIn postings 2023–24](https://www.kaggle.com/datasets/arshkon/linkedin-job-postings) | none (public) | ~124k | full | one-off historical bootstrap |
| [Remotive API](https://github.com/remotive-com/remote-jobs-api) | none | ~30/snapshot | full HTML | weekly, remote tech roles |
| [Arbeitnow API](https://www.arbeitnow.com/blog/job-board-api) | none | ~1k/snapshot | full HTML | weekly, EU/German market |
| [Adzuna API](https://developer.adzuna.com/) | free key (250 req/day) | ~1k/run, 19 countries | truncated snippets | weekly, breadth + salary data (optional) |
| [USAJobs API](https://developer.usajobs.gov/) | free key | high | full | candidate; US federal roles only (skews public sector) — not yet wired |

To enable Adzuna: register at developer.adzuna.com, then set `ADZUNA_APP_ID`,
`ADZUNA_APP_KEY` in `.env` (country lives in config.toml, `ADZUNA_COUNTRY`
env var overrides).

## Weekly schedule

Any scheduler that can execute `python -m pipeline.run_pipeline` works —
cron, CI, a workflow engine. Outputs are keyed by `snapshot_date`, so
re-running a date is idempotent, and a missed week can be backfilled with
`--snapshot-date`.
