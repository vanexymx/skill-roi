# Data Dictionary

The pipeline turns two curated inputs (`taxonomy/`) into three datasets per
run (one folder per run date under `data/processed/`).

## Conventions

- All text matching (aliases, normalized titles) is **lowercase**;
  display names keep their natural casing.
- The time dimension is `career_skill_summary.snapshot_date` — one snapshot
  per weekly run; re-running the same date is idempotent.

## Inputs — taxonomy/

### skill_taxonomy.csv — canonical skills (348 at seed time)

| Column | Description |
|---|---|
| `skill_name` | Canonical display name, e.g. `Apache Airflow` |
| `category` | One of: `programming_language`, `frontend`, `backend`, `mobile`, `database`, `data_engineering`, `ml_ai`, `analytics`, `bi_tools`, `cloud`, `devops`, `tools`, `testing`, `security`, `networking`, `methodology`, `design`, `soft_skill`, `business` |
| `aliases` | Pipe-separated lowercase surface forms (`k8s\|kube`); the lowercased skill name always matches too |

Short aliases that are real words when lowercased (`go`, `r`, `c`) only
count when they appear with canonical casing in the original text.

### courses.csv — curated learning resources (62 at seed time)

| Column | Description |
|---|---|
| `skill_name` | Skill the course teaches (matches `skill_taxonomy.csv`) |
| `platform` | `coursera`, `udemy`, `youtube`, `docs`, … |
| `course_name` | Display name |
| `url` | Link to the course |
| `is_free` | Free vs. paid |

## Outputs — data/processed/\<run-date\>/

### jobs.csv — one row per cleaned posting

| Column | Description |
|---|---|
| `source` | Origin, e.g. `remotive`, `arbeitnow`, `adzuna`, `kaggle_linkedin` |
| `source_job_id` | ID within the source; `(source, source_job_id)` is the natural key that makes re-ingestion idempotent |
| `title` | Title as posted |
| `normalized_title` | Lowercased, seniority-stripped title (`Sr. Data Engineer` → `data engineer`); join key for the summary's `job_title` |
| `company` | Hiring company |
| `location` | Free-form location string |
| `salary_min` / `salary_max` | Parsed salary range, when available |
| `salary_currency` | ISO code, e.g. `USD` |
| `posted_date` | Date posted at the source (`YYYY-MM-DD`, may be empty) |
| `content_hash` | Hash of title+company+description for cross-source dedupe |
| `description` | Full description text (input to skill extraction) |

### job_skills.csv — skills found in each posting

| Column | Description |
|---|---|
| `source` / `source_job_id` | The posting (natural key into jobs.csv) |
| `skill_name` | Canonical skill matched in title/description |
| `category` | The skill's taxonomy category |

### career_skill_summary.csv — the ranking

| Column | Description |
|---|---|
| `snapshot_date` | Date of the pipeline run |
| `job_title` | Normalized role title (matches `jobs.normalized_title`) |
| `skill_name` / `category` | The ranked skill |
| `frequency` | Postings for this title mentioning the skill |
| `job_count` | Total postings for this title in the snapshot |
| `frequency_pct` | `100 * frequency / job_count` — comparable across snapshots even as volume varies |

Only titles with at least `min_jobs_per_title` postings (config, default 2)
are summarized.

> The optional postgres sink stores the same shapes as relational tables
> (surrogate keys, alias/skill lookup tables); the CSVs above are the
> reference schema.
