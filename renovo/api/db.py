"""Connection pool and settings.

Everything comes from the environment, so moving to a managed Postgres is a
change to PERMIAN_DSN and nothing else.
"""
import os
from contextlib import contextmanager

from psycopg_pool import ConnectionPool

DSN = os.environ.get("PERMIAN_DSN") or (
    "host=%s port=%s dbname=%s user=%s password=%s" % (
        os.environ.get("PGHOST", "localhost"),
        os.environ.get("PGPORT", "5432"),
        os.environ.get("PGDATABASE", "permian"),
        os.environ.get("PGUSER", "permian"),
        os.environ.get("PGPASSWORD", "permian"),
    ))

POOL = ConnectionPool(
    DSN,
    min_size=int(os.environ.get("PERMIAN_POOL_MIN", "1")),
    max_size=int(os.environ.get("PERMIAN_POOL_MAX", "8")),
    open=False,
    # prepare_threshold=None: never server-prepare. The search queries use optional filters
    # ("%s IS NULL OR col = %s"); once prepared, Postgres switches to a generic plan that
    # seq-scans the whole table (a volume/page lookup went from 0.3 s to 10+ s and timed out).
    kwargs={"options": "-c statement_timeout=%s"
                       % os.environ.get("PERMIAN_STATEMENT_TIMEOUT_MS", "20000"),
            "prepare_threshold": None},
)


@contextmanager
def cursor(row_factory=None):
    """Set the row factory on the CURSOR, never the connection.

    Assigning conn.row_factory mutates a pooled connection, and that mutation
    survives the checkin -- so the next caller to borrow it silently gets dict
    rows and any positional access raises KeyError. The failure moves around
    depending on which connection a request happens to get, which makes it
    look like a query bug rather than a pooling one.
    """
    with POOL.connection() as conn:
        kwargs = {"row_factory": row_factory} if row_factory else {}
        with conn.cursor(**kwargs) as cur:
            yield cur


def one(sql, params=None):
    from psycopg.rows import dict_row
    with cursor(dict_row) as cur:
        cur.execute(sql, params or ())
        return cur.fetchone()


def rows(sql, params=None):
    from psycopg.rows import dict_row
    with cursor(dict_row) as cur:
        cur.execute(sql, params or ())
        return cur.fetchall()


def scalar_bytes(sql, params=None):
    with cursor() as cur:
        cur.execute(sql, params or ())
        r = cur.fetchone()
        return bytes(r[0]) if r and r[0] is not None else b""
