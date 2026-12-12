"""Shared helpers for the Permian loaders.

Two ways to write: straight into Postgres over a COPY stream (psycopg 3), or
out to COPY-format .tsv files for a server-side bulk load. The second exists so
a load can run where Python cannot reach the database, and so the transform can
be checked without a database at all.
"""
import os, sys, io, csv, re, json, contextlib

NULL = r"\N"


def env_dsn():
    dsn = os.environ.get("PERMIAN_DSN")
    if dsn:
        return dsn
    return "host=%s port=%s dbname=%s user=%s password=%s" % (
        os.environ.get("PGHOST", "localhost"),
        os.environ.get("PGPORT", "5432"),
        os.environ.get("PGDATABASE", "permian"),
        os.environ.get("PGUSER", "permian"),
        os.environ.get("PGPASSWORD", "permian"),
    )


def esc(v):
    """One COPY text field."""
    if v is None or v == "":
        return NULL if v is None else ""
    s = str(v)
    return (s.replace("\\", "\\\\").replace("\t", "\\t")
             .replace("\n", "\\n").replace("\r", "\\r"))


DROPPED = {"rings": 0, "features": 0}


def _clean_ring(ring, p=6):
    """Round, drop repeated points, close the ring, and reject what is left if
    it is not a polygon. PostGIS wants four points with the first repeated at
    the end -- three distinct vertices. Source shapefiles do contain slivers
    that collapse to a line once rounded, and those are not mappable."""
    out = []
    for x, y in ring:
        x, y = round(x, p), round(y, p)
        if not out or out[-1][0] != x or out[-1][1] != y:
            out.append((x, y))
    if len(out) >= 2 and out[0] == out[-1]:
        out.pop()                      # unclose, so the count below is distinct
    if len(out) < 3:
        DROPPED["rings"] += 1
        return None
    out.append(out[0])
    return out


def ring_wkt(ring):
    return "(" + ",".join("%.6f %.6f" % (x, y) for x, y in ring) + ")"


def multipolygon_wkt(rings):
    """The JSON stores a flat list of rings. Treat each as its own polygon --
    the source shapefiles carry parts, not nested holes, and a hole misread as
    a shell only ever adds area, never drops a parcel."""
    if not rings:
        return None
    parts = [r for r in (_clean_ring(x) for x in rings) if r]
    if not parts:
        DROPPED["features"] += 1
        return None
    return "SRID=4326;MULTIPOLYGON(%s)" % ",".join("(" + ring_wkt(r) + ")" for r in parts)


def point_wkt(lon, lat):
    return "SRID=4326;POINT(%.6f %.6f)" % (lon, lat)


def line_wkt(x1, y1, x2, y2):
    return "SRID=4326;LINESTRING(%.6f %.6f,%.6f %.6f)" % (x1, y1, x2, y2)


NORM_DROP = re.compile(r'[^A-Z0-9 ]+')
NORM_WS = re.compile(r'\s+')


def norm_name(s):
    """Grouping key for owner names: uppercase, punctuation out, spaces folded."""
    s = NORM_DROP.sub(" ", (s or "").upper())
    return NORM_WS.sub(" ", s).strip()


class Sink:
    """Collects rows for one table and flushes them via COPY."""

    def __init__(self, table, columns, emit_dir=None):
        self.table = table
        self.columns = columns
        self.emit_dir = emit_dir
        self.buf = io.StringIO()
        self.n = 0

    def add(self, *values):
        if len(values) != len(self.columns):
            raise ValueError("%s: %d values for %d columns"
                             % (self.table, len(values), len(self.columns)))
        self.buf.write("\t".join(esc(v) for v in values) + "\n")
        self.n += 1

    def flush(self, conn):
        if not self.n:
            return 0
        data = self.buf.getvalue()
        cols = ", ".join(self.columns)
        if self.emit_dir:
            path = os.path.join(self.emit_dir, "%s.tsv" % self.table)
            mode = "a" if os.path.exists(path) else "w"
            with open(path, mode, encoding="utf8") as fh:
                fh.write(data)
            marker = os.path.join(self.emit_dir, ".%s.declared" % self.table)
            if not os.path.exists(marker):
                open(marker, "w").close()
                with open(os.path.join(self.emit_dir, "_load.sql"), "a", encoding="utf8") as fh:
                    fh.write("\\copy %s (%s) FROM '%s.tsv'\n" % (self.table, cols, self.table))
        else:
            with conn.cursor() as cur:
                with cur.copy("COPY %s (%s) FROM STDIN" % (self.table, cols)) as cp:
                    cp.write(data)
        self.buf = io.StringIO()
        return self.n


@contextlib.contextmanager
def connect(emit_dir=None):
    """Yields a live connection, or None when emitting files."""
    if emit_dir:
        os.makedirs(emit_dir, exist_ok=True)
        for f in os.listdir(emit_dir):
            if f.endswith(".tsv") or f == "_load.sql" or f.endswith(".declared"):
                os.remove(os.path.join(emit_dir, f))
        yield None
        return
    try:
        import psycopg
    except ImportError:
        sys.exit("psycopg 3 is not installed. Either\n"
                 "    pip install \"psycopg[binary]\"\n"
                 "or re-run with --emit-dir to write COPY files instead.")
    with psycopg.connect(env_dsn()) as conn:
        yield conn
        conn.commit()
