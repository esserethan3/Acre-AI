"""Database connection for pipeline modules run on the host (same settings as the API)."""
import os


def connect():
    import psycopg
    dsn = os.environ.get("PERMIAN_DSN") or "host=%s port=%s dbname=%s user=%s password=%s" % (
        os.environ.get("PGHOST", "localhost"), os.environ.get("PGPORT", "5432"), os.environ.get("PGDATABASE", "permian"),
        os.environ.get("PGUSER", "permian"), os.environ.get("PGPASSWORD", "permian"))
    return psycopg.connect(dsn, autocommit=True)
