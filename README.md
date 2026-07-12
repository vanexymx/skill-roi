# skill-roi — Skill Demand Rankings

Which skills does the job market actually ask for, role by role?
skill-roi collects job postings from legal APIs, extracts skills from the
full description text against a curated taxonomy (348 skills), and ranks
skill demand per role — refreshed weekly.

## How it works

Two pipeline modules produce the datasets; a static page presents them.

```
 job APIs / datasets           taxonomy/  (skills + aliases)
        │                          │
        ▼                          ▼
 ┌──────────────────┐       ┌────────────────────────────┐
 │ pipeline/collect │ ────▶ │     pipeline/transform     │
 │ fetch + archive  │  raw  │  clean → extract → rank    │
 └──────────────────┘       └────────────────────────────┘
                                         │
                          data/processed/<run-date>/*.csv
                                         │
                              pipeline/publish.py
                                         ▼
                             docs/data/*.json  ──▶  docs/ site
                                            (GitHub Pages: type a role,
                                             see its ranked skills)
```

1. **collect** — one collector class per source fetches postings and
   archives the raw API payloads (replayable, under `data/raw/`).
2. **transform** — cleans and dedupes postings, extracts skills by alias
   matching against the taxonomy, and aggregates a per-role ranking
   (`frequency_pct` = share of a role's postings mentioning each skill),
   stamped with a `snapshot_date` so weekly runs build a time series.
3. **site** — `publish.py` turns the latest run into small JSON files, and
   the static page in [docs/](docs/) searches and renders them entirely in
   the browser — no backend. Each ranked skill links curated courses, and
   a skill-gap checker marks what you already have (alias-aware: typing
   `js` counts as JavaScript) and tells you what's missing for the role.

## Quickstart

Python 3.9+ is the only requirement — no database, no services.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pipeline.run_pipeline        # collect + transform -> CSVs
python -m pipeline.publish             # CSVs -> docs/data/*.json
python3 -m http.server 8090 -d docs    # preview the site locally
```

Then open http://localhost:8090. See
[pipeline/README.md](pipeline/README.md) for sources, configuration, and
CLI flags; [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and
[docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) for design details.

## Repo layout

```
pipeline/   weekly ETL: collect/ + transform/, publish.py, run_pipeline.py
taxonomy/   curated skill taxonomy (348 skills + aliases) and course catalog
docs/       the GitHub Pages site (index.html + data/) + project docs
data/       working dirs created at runtime (gitignored): raw/, processed/
```

## Hosting on GitHub Pages

The site is plain static files, so hosting is free and needs no workflow:
repo **Settings → Pages → Source: Deploy from a branch → `main` /docs**.
The weekly refresh is then just:

```bash
python -m pipeline.run_pipeline && python -m pipeline.publish
git add docs/data && git commit -m "data: weekly snapshot" && git push
```

## Data sources

Major job boards prohibit scraping, so collection sticks to legal APIs and
public datasets. The hard requirement is **full description text** — that
is what skill extraction reads.

| Source | Auth | Role |
|---|---|---|
| [Remotive API](https://github.com/remotive-com/remote-jobs-api) | none | weekly — remote tech roles |
| [Arbeitnow API](https://www.arbeitnow.com/blog/job-board-api) | none | weekly — EU market |
| [Adzuna API](https://developer.adzuna.com/) | free key (optional) | weekly — breadth + salary data |
| [Kaggle: LinkedIn postings 2023–24](https://www.kaggle.com/datasets/arshkon/linkedin-job-postings) | none | one-off historical bootstrap (~124k) |

## Roadmap

- Demand trends once weekly snapshots accumulate
