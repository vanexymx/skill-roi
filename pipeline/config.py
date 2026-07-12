"""Pipeline configuration: one file per environment under pipeline/config/.

    config/config.toml           local (committed)  — sink = "local", no DB
    config/config.sandbox.toml   sandbox (gitignored) — sink = "postgres"
    config/config.prod.toml      prod (gitignored)    — sink = "postgres"

--env / PIPELINE_ENV picks the environment (default "local"). Non-local
files are deep-merged over config.toml, so they only state what differs.

Database credentials come from the environment file's [database] section;
the DATABASE_URL env var is the fallback when that file or section is
absent (e.g. CI, where gitignored configs don't exist). ADZUNA_APP_ID /
ADZUNA_APP_KEY always come from the environment — never config files.
"""
import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:
    import tomli as tomllib

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = Path(__file__).resolve().parent / "config"
load_dotenv(PROJECT_ROOT / ".env")

SINKS = ("local", "postgres")


def _deep_merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _parse(path: Path) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


class Settings:
    """Resolved configuration for one environment."""

    def __init__(self, env: str, data: dict):
        self.env = env
        self.sink = data.get("sink", "local")
        if self.sink not in SINKS:
            raise SystemExit(f"invalid sink '{self.sink}' (expected: {', '.join(SINKS)})")

        self.sources = list(data.get("sources", []))
        self._collect = data.get("collect", {})
        self._database = data.get("database", {})

        self.raw_dir = self._path(os.getenv("RAW_DIR") or data.get("raw_dir", "data/raw"))
        self.processed_dir = self._path(data.get("processed_dir", "data/processed"))
        self.taxonomy_csv = self._path(data.get("taxonomy_csv", "taxonomy/skill_taxonomy.csv"))
        self.courses_csv = self._path(data.get("courses_csv", "taxonomy/courses.csv"))

        self.min_jobs_per_title = int(
            os.getenv("MIN_JOBS_PER_TITLE")
            or data.get("aggregate", {}).get("min_jobs_per_title", 2)
        )

    @staticmethod
    def _path(value) -> Path:
        p = Path(value)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def database_url(self) -> str:
        db = self._database
        if db.get("host"):
            return (
                f"postgresql://{db.get('user', 'skillroi')}:{db.get('password', '')}"
                f"@{db['host']}:{db.get('port', 5432)}/{db.get('dbname', 'skillroi')}"
            )
        if os.getenv("DATABASE_URL"):
            return os.environ["DATABASE_URL"]
        raise SystemExit(
            f"no database configured for env '{self.env}': fill in [database] in "
            f"config/config.{self.env}.toml or set the DATABASE_URL env var"
        )

    def source_options(self, name: str) -> dict:
        """Per-source collect options: generic keys overridden by the
        source's own table, plus API credentials from the environment."""
        generic = {k: v for k, v in self._collect.items() if not isinstance(v, dict)}
        options = {**generic, **self._collect.get(name, {})}
        if name == "adzuna":
            options.setdefault("app_id", os.getenv("ADZUNA_APP_ID", ""))
            options.setdefault("app_key", os.getenv("ADZUNA_APP_KEY", ""))
            if os.getenv("ADZUNA_COUNTRY"):
                options["country"] = os.getenv("ADZUNA_COUNTRY")
        return options

    def raw_run_dir(self, source: str, run_date: date) -> Path:
        return self.raw_dir / source / run_date.isoformat()


def load_settings(env: str = None) -> Settings:
    env = env or os.getenv("PIPELINE_ENV", "local")
    data = _parse(CONFIG_DIR / "config.toml")

    if env != "local":
        env_file = CONFIG_DIR / f"config.{env}.toml"
        if env_file.exists():
            data = _deep_merge(data, _parse(env_file))
        elif os.getenv("DATABASE_URL"):
            # CI case: gitignored env configs don't exist on the runner;
            # DATABASE_URL is the secret-provided target.
            print(f"[config]  {env_file.name} not found; using DATABASE_URL "
                  f"with sink=postgres")
            data = {**data, "sink": "postgres", "database": {}}
        else:
            available = sorted(p.name for p in CONFIG_DIR.glob("config*.toml"))
            raise SystemExit(
                f"no config for env '{env}': create {env_file} "
                f"(present: {', '.join(available)}) or set DATABASE_URL"
            )
    return Settings(env, data)
