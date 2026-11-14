"""One member at a time out of EPA's SDWA bulk archive, by HTTP range request.

ECHO publishes the federal SDWIS extract as a single 424 MB zip
(SDWA_latest_downloads.zip) whose members are national CSVs of 40 MB to 4 GB.
Nothing here downloads the archive: three range requests find the member
(the tail for the end-of-central-directory record, the central directory for
the member's offset and size, the member's own compressed bytes), inflate runs
over the compressed bytes in a stream, and only the rows whose PWSID begins
"TX" are written -- the prefix rule build_pws_connections verified against the
whole Texas inventory. The national row count is recorded so the Texas share
is a measured number, and the header is recorded so a column that moves is a
failure in the caller rather than a silently empty field.

build_pws_facilities reads the reference codes this way, build_pws_site_visits
reads the site visits this way, and build_pws_lcr reads the lead-and-copper
history this way; this module is the one place the technique lives.
"""
from __future__ import annotations
import csv, datetime as dt, json, os, struct, subprocess, zlib

ARCHIVE = "https://echo.epa.gov/files/echodownloads/SDWA_latest_downloads.zip"
CURL_TIMEOUT = 1800


class MemberNotAsDeclared(Exception):
    """The archive or the member did not arrive in the shape this reader requires."""


def _curl(url: str, rng: str) -> bytes:
    return subprocess.run(["curl", "-sS", "--max-time", "600", "--retry", "3", "-r", rng, url],
                          capture_output=True, check=True).stdout


def member_location(name: str, archive: str = ARCHIVE) -> tuple[int, int, int]:
    """(compression method, compressed size, local header offset) from the central directory."""
    info = subprocess.run(["curl", "-sSI", "--max-time", "120", archive],
                          capture_output=True, check=True).stdout.decode("latin-1")
    size = next((int(l.split(":")[1]) for l in info.splitlines()
                 if l.lower().startswith("content-length:")), None)
    if not size:
        raise MemberNotAsDeclared("the archive did not report its length")
    tail = _curl(archive, f"{size - 65536}-{size - 1}")
    i = tail.rfind(b"PK\x05\x06")
    if i < 0:
        raise MemberNotAsDeclared("no end-of-central-directory record in the archive tail")
    cd_size, cd_off = struct.unpack("<II", tail[i + 12:i + 20])
    cd = _curl(archive, f"{cd_off}-{cd_off + cd_size - 1}")
    p = 0
    while p < len(cd) and cd[p:p + 4] == b"PK\x01\x02":
        meth = struct.unpack("<H", cd[p + 10:p + 12])[0]
        csz, _usz = struct.unpack("<II", cd[p + 20:p + 28])
        nlen, elen, clen = struct.unpack("<HHH", cd[p + 28:p + 34])
        lho = struct.unpack("<I", cd[p + 42:p + 46])[0]
        member = cd[p + 46:p + 46 + nlen].decode("latin-1")
        if member.lower() == name.lower():
            return meth, csz, lho
        p += 46 + nlen + elen + clen
    raise MemberNotAsDeclared(f"{name} is not in the archive")


def members(archive: str = ARCHIVE) -> list[dict]:
    """Every member's name and sizes, for the record of what the archive offers."""
    info = subprocess.run(["curl", "-sSI", "--max-time", "120", archive],
                          capture_output=True, check=True).stdout.decode("latin-1")
    size = next(int(l.split(":")[1]) for l in info.splitlines() if l.lower().startswith("content-length:"))
    tail = _curl(archive, f"{size - 65536}-{size - 1}")
    i = tail.rfind(b"PK\x05\x06")
    cd_size, cd_off = struct.unpack("<II", tail[i + 12:i + 20])
    cd = _curl(archive, f"{cd_off}-{cd_off + cd_size - 1}")
    out, p = [], 0
    while p < len(cd) and cd[p:p + 4] == b"PK\x01\x02":
        csz, usz = struct.unpack("<II", cd[p + 20:p + 28])
        nlen, elen, clen = struct.unpack("<HHH", cd[p + 28:p + 34])
        out.append({"name": cd[p + 46:p + 46 + nlen].decode("latin-1"), "compressed": csz, "raw": usz})
        p += 46 + nlen + elen + clen
    return out


def fetch_texas_rows(member: str, dest: str, dropped: tuple[str, ...] = (), force: bool = False,
                     archive: str = ARCHIVE, key: str = "PWSID", prefix: str = "TX") -> dict:
    """Stream one member and write its Texas rows to dest as CSV; return the acquisition record.

    `dropped` names columns removed at the row before anything is written --
    free text that could name a person is never read, let alone kept.
    """
    meta_path = dest + ".meta.json"
    if os.path.exists(dest) and os.path.exists(meta_path) and not force:
        with open(meta_path, encoding="utf-8") as fh:
            return json.load(fh)
    meth, csz, lho = member_location(member, archive)
    lh = _curl(archive, f"{lho}-{lho + 29}")
    nlen, elen = struct.unpack("<HH", lh[26:30])
    start = lho + 30 + nlen + elen
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    blob = dest + ".deflate"
    subprocess.run(["curl", "-sS", "--max-time", str(CURL_TIMEOUT), "--retry", "3",
                    "-r", f"{start}-{start + csz - 1}", "-o", blob, archive], check=True)
    if os.path.getsize(blob) != csz:
        raise MemberNotAsDeclared(f"{member}: asked for {csz:,} compressed bytes, got {os.path.getsize(blob):,}")
    d = zlib.decompressobj(-15) if meth == 8 else None

    def lines():
        buf = b""
        with open(blob, "rb") as fh:
            while True:
                chunk = fh.read(1 << 20)
                if not chunk:
                    break
                buf += d.decompress(chunk) if d else chunk
                *whole, buf = buf.split(b"\n")
                for l in whole:
                    yield l.decode("utf-8-sig", "replace") + "\n"
            if d:
                buf += d.flush()
            if buf:
                yield buf.decode("utf-8-sig", "replace")

    rows_nat = rows_kept = 0
    header: list[str] | None = None
    keep: list[int] = []
    tmp = dest + ".part"
    with open(tmp, "w", newline="", encoding="utf-8") as out:
        w = csv.writer(out)
        for row in csv.reader(lines()):
            if header is None:
                header = [c.strip().upper() for c in row]
                if key not in header:
                    raise MemberNotAsDeclared(f"{member}: no {key} column in {header}")
                ki = header.index(key)
                keep = [i for i, c in enumerate(header) if c not in dropped]
                w.writerow([header[i] for i in keep])
                continue
            rows_nat += 1
            if len(row) > ki and row[ki].upper().startswith(prefix):
                rows_kept += 1
                w.writerow([row[i] if i < len(row) else "" for i in keep])
    if header is None:
        raise MemberNotAsDeclared(f"{member}: no header row")
    os.replace(tmp, dest)
    os.remove(blob)
    meta = {"member": member, "archive": archive, "retrieved": dt.date.today().isoformat(),
            "compressed_bytes": csz, "rows_national": rows_nat, "rows_texas": rows_kept,
            "columns_kept": [header[i] for i in keep], "columns_dropped_unread": list(dropped)}
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    return meta


def mdy(s: str | None) -> str | None:
    """The archive writes dates MM/DD/YYYY; Envirofacts writes them ISO. One shape out."""
    s = (s or "").strip()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s[:19] if fmt != "%m/%d/%Y" else s, fmt).date().isoformat()
        except ValueError:
            continue
    return None
