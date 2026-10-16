#!/usr/bin/env python3
"""
lgs_claims — several machines reading one county's archive at once, without reading a file twice.

At the start of each round a machine claims the files it expects to read in that round and writes the claim to
data/records/<county>/claims/<machine>.json, which it commits and pushes before reading; every other machine
skips the files another holds an unexpired claim on. A claim lasts the round and the time to commit after it, so
a machine that goes away (a session ended, a computer turned off) holds nothing for long: its files come free and
the next machine to claim takes them, from their first page. A faster machine claims more, by its own measured
rate.
    python3 platform/etl/lgs_claims.py --county Martin --machine acre-archive --hours 1 --pages 6000 --ids cad_local/claims_ids.txt
    python3 platform/etl/lgs_claims.py --county Martin --machine acre-archive --release
Prints a JSON line: files and pages claimed, files left in the queue, files held by other machines.
"""
from __future__ import annotations
import argparse, datetime, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lgs_ocr as O  # noqa: E402

UNKNOWN_PAGES = {"pdf": 300, "tiff": 1, "jpeg": 1, "png": 1}       # a file not counted yet, for sizing a claim only
MARGIN_HOURS = 0.75                                                  # the round's commit and push, after the reading


def claims_dir(county: str) -> str:
    return os.path.join(os.path.dirname(O.out_dir(county)), "claims")


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def held_by_others(county: str, me: str) -> dict:
    """source_id -> machine, for every unexpired claim of another machine."""
    out: dict = {}
    d = claims_dir(county)
    if not os.path.isdir(d):
        return out
    for f in os.listdir(d):
        if not f.endswith(".json") or f[:-5] == me:
            continue
        try:
            c = json.load(open(os.path.join(d, f)))
            if datetime.datetime.fromisoformat(c["until"]) > _now():
                out.update({x["source_id"]: c["machine"] for x in c.get("files", [])})
        except (ValueError, KeyError, OSError):
            continue                                                   # a torn or foreign file holds nothing
    return out


def claim(county: str, me: str, hours: float, pages: int) -> dict:
    """Claim files in queue order (files this machine began first) until their pages reach `pages`."""
    q = O.queue(county)
    others = held_by_others(county, me)
    free = [r for r in q if r["source_id"] not in others]
    took, n = [], 0
    for r in free:
        if n >= pages and took:
            break
        took.append({"source_id": r["source_id"], "path": r["path"], "pages": r.get("pages")})
        n += r.get("pages") or UNKNOWN_PAGES.get(r.get("format") or "", 1)
    until = _now() + datetime.timedelta(hours=hours + MARGIN_HOURS)
    os.makedirs(claims_dir(county), exist_ok=True)
    json.dump({"machine": me, "at": _now().isoformat(timespec="seconds"), "until": until.isoformat(timespec="seconds"),
               "files": took}, open(os.path.join(claims_dir(county), me + ".json"), "w"), indent=0)
    return {"claimed_files": len(took), "claimed_pages": n, "queue_files": len(q), "held_by_others": len(set(others) & {r["source_id"] for r in q})}


def settle(county: str, me: str) -> int:
    """After this machine's claim is pushed and the branch pulled: a file another machine claimed first (two
    machines claiming in the same minute) is left to that one. Returns the files given up."""
    p = os.path.join(claims_dir(county), me + ".json")
    if not os.path.exists(p):
        return 0
    mine = json.load(open(p)); ahead: set = set()
    for f in os.listdir(claims_dir(county)):
        if not f.endswith(".json") or f[:-5] == me:
            continue
        try:
            c = json.load(open(os.path.join(claims_dir(county), f)))
            if datetime.datetime.fromisoformat(c["until"]) > _now() and (c["at"], c["machine"]) < (mine["at"], me):
                ahead |= {x["source_id"] for x in c.get("files", [])}
        except (ValueError, KeyError, OSError):
            continue
    keep = [x for x in mine["files"] if x["source_id"] not in ahead]
    given_up = len(mine["files"]) - len(keep)
    if given_up:
        mine["files"] = keep
        json.dump(mine, open(p, "w"), indent=0)
    return given_up


def split(files: list[dict], readers: int) -> list[list[dict]]:
    """The claimed files dealt to readers so each has about the same pages, keeping the claim's order within each."""
    parts: list[list[dict]] = [[] for _ in range(max(1, readers))]; load = [0] * len(parts)
    for x in files:
        k = load.index(min(load))
        parts[k].append(x); load[k] += x.get("pages") or 1
    return parts


def release(county: str, me: str) -> None:
    p = os.path.join(claims_dir(county), me + ".json")
    if os.path.exists(p):
        c = json.load(open(p)); c.update({"files": [], "until": _now().isoformat(timespec="seconds")})
        json.dump(c, open(p, "w"), indent=0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--machine", required=True)
    ap.add_argument("--hours", type=float, default=1.0); ap.add_argument("--pages", type=int, default=4000)
    ap.add_argument("--ids", help="write the claimed source ids here, one a line (lgs_ocr.py --ids)")
    ap.add_argument("--readers", type=int, default=1, help="split the claim among this many readers, by pages: <ids>.0, <ids>.1, ...")
    ap.add_argument("--release", action="store_true", help="give up this machine's claims")
    ap.add_argument("--settle", action="store_true", help="give up files another machine claimed first, and rewrite --ids")
    a = ap.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", a.machine):
        sys.exit("--machine: letters, digits, dot, dash or underscore")
    if a.release:
        release(a.county, a.machine); print(json.dumps({"released": a.machine})); return
    r = {"given_up": settle(a.county, a.machine)} if a.settle else claim(a.county, a.machine, a.hours, a.pages)
    if a.ids:
        c = json.load(open(os.path.join(claims_dir(a.county), a.machine + ".json")))
        for k, part in enumerate(split(c["files"], a.readers)):
            with open(f"{a.ids}.{k}" if a.readers > 1 else a.ids, "w") as fh:
                fh.write("".join(x["source_id"] + "\n" for x in part))
    print(json.dumps(r))


if __name__ == "__main__":
    main()
