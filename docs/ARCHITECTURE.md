# Architecture

One offline pipeline does all the expensive work on a weekly schedule;
everything downstream reads small, pre-aggregated datasets. No per-request
computation anywhere.

```mermaid
flowchart TB
    subgraph offline["Offline — weekly pipeline run"]
        SRC["Job sources<br/>(Remotive / Arbeitnow / Adzuna APIs, Kaggle dataset)"]
        COL["collect<br/>fetch + archive raw payloads"]
        RAW[("data/raw/&lt;source&gt;/&lt;date&gt;/")]
        CLN["transform — clean<br/>dedupe, title normalization"]
        EXT["transform — extract<br/>alias matching vs taxonomy"]
        AGG["transform — aggregate<br/>role × skill × snapshot_date"]
    end

    TAX[("taxonomy/<br/>skills + aliases")]
    OUT[("datasets<br/>jobs · job_skills · career_skill_summary")]
    PUB["publish.py<br/>datasets → docs/data/*.json"]
    SITE["docs/ site (GitHub Pages)<br/>search a role → ranked skills"]

    SRC --> COL --> RAW --> CLN --> EXT --> AGG --> OUT --> PUB --> SITE
    TAX --> EXT
```

## Key decisions

| Decision | Choice | Why |
|---|---|---|
| Skill matching | Alias table + word-boundary matching (no LLM) | Zero per-run cost; aliases are data, not code |
| Time dimension | `snapshot_date` on the summary from day one | Trend analysis needs weekly history; retrofitting is painful |
| Storage | File sink by default; backends behind one interface | Runs anywhere with no services; swapping a backend never touches collect/transform |
| Dedupe | `(source, source_job_id)` + `content_hash` | Idempotent re-runs; catches cross-source duplicates |
| Raw archive | JSON payloads per source per run date | Replay/reprocess without re-fetching (`records_from_raw`) |
| Orchestration | Single `run_pipeline.py` entry point | Any weekly scheduler can drive it; stages are also callable as separate tasks |

## Data flow per weekly run

1. **Collect** — fetch new postings from each source; archive the raw payloads.
2. **Clean** — parse to the common record shape; dedupe; normalize titles
   (`Sr. Data Engineer (Remote)` → `data engineer`).
3. **Extract** — scan title + description for taxonomy alias matches.
4. **Aggregate** — recompute the role × skill ranking for this `snapshot_date`.
