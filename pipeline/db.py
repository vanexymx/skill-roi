"""Database connection helper."""
import psycopg

from .config import Settings


def connect(settings: Settings) -> psycopg.Connection:
    return psycopg.connect(settings.database_url)
