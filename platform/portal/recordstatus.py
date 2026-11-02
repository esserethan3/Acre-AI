"""
recordstatus — where each county's clerk real-property records stand, with the stages kept apart.

    requested -> replied -> quoted -> ordered or purchased -> delivered -> indexed -> page images held
              -> machine-read -> linked to tracts -> checked by a person

The request stages come from the request tracker the records campaign keeps
(records_requests/deeds/clerk_replies_tracker.csv): its county and status
columns only. Its contacts, prices and notes are never read here. The delivered
stages come from a county's own archive summaries, committed under
data/records/<county>/ (Martin today): the manifest, the page readings, the
index and the tract links. Nothing is inferred between stages. A county that has
quoted has not delivered, and a county whose pages are partly read is not
"complete".

The tracker's last change is its own date (the newest commit that touched it,
recorded at build time in AS_OF when git is not at hand). A reply that came in
after that date is not counted until the tracker records it.
"""
from __future__ import annotations
import csv, glob, gzip, json, os, re, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRACKER = os.path.join(ROOT, "records_requests", "deeds", "clerk_replies_tracker.csv")
RECORDS = os.path.join(ROOT, "data", "records")

# The stages in order. A county sits at the furthest request stage its tracker status supports; the archive stages
# are reported separately, with their own counts, for a county whose delivery is in the archive.
STAGES = ["requested, no reply recorded", "replied, a question or form open", "acknowledged", "quote pending", "quoted",
          "no bulk copy offered", "ordered", "purchased"]


def stage_of(status: str) -> str:
    """The request stage a tracker status supports, read conservatively."""
    s = (status or "").strip().lower()
    if not s:
        return "requested, no reply recorded"
    if s.startswith("purchased"):
        return "purchased"
    if s.startswith("ordered"):
        return "ordered"
    if s.startswith("no bulk") or s.startswith("declined"):
        return "no bulk copy offered"
    if re.search(r"pending|awaiting|requested 1|requesting price|estimate requested|quote this week", s):
        return "quote pending"
    if s.startswith(("quoted", "partly quoted", "phone quote")):
        return "quoted"
    if s.startswith(("acknowledged", "under review", "forms received")):
        return "acknowledged"
    if s.startswith(("resent", "no reply", "bounced", "wrong state")) or "no reply" in s:
        return "requested, no reply recorded"
    return "replied, a question or form open"


def _tracker_date() -> str | None:
    try:
        out = subprocess.run(["git", "-C", ROOT, "log", "-1", "--format=%ad", "--date=short", "--", TRACKER],
                             capture_output=True, text=True, timeout=10).stdout.strip()
        return out or None
    except Exception:                                                   # noqa: BLE001 — no git: the date is unknown, said so
        return None


def tracker() -> dict:
    """{county: {"status": as recorded, "stage": the stage it supports}} and the tracker's date."""
    rows = {}
    if os.path.exists(TRACKER):
        with open(TRACKER, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                c = (r.get("county") or "").strip()
                if c:
                    rows[c] = {"status": (r.get("status") or "").strip(), "stage": stage_of(r.get("status") or "")}
    return {"as_of": _tracker_date(), "counties": rows}


def _json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def index_meta(county: str) -> dict | None:
    """The county's loaded index (cad_local/<County>.instruments.json): its own metadata, which the file writes first, so
    only its head is read rather than the whole index."""
    p = os.path.join(ROOT, "cad_local", f"{county}.instruments.json")
    try:
        with open(p, encoding="utf-8") as fh:
            head = fh.read(1 << 16)
    except OSError:
        return None
    i = head.find('"_meta"')
    if i < 0:
        return None
    try:
        m, _ = json.JSONDecoder().raw_decode(head[head.index("{", i):])
    except ValueError:
        return None
    years = m.get("years") or {}
    return {"instruments": m.get("instruments"), "built": m.get("built"), "index_books_rows": years.get("index books"),
            "first_numbered_year": min((y for y in years if y.isdigit()), default=None),
            "last_numbered_year": max((y for y in years if y.isdigit()), default=None)}


_PAGE_STATES: dict = {}


def _page_states(base: str) -> tuple[dict, int]:
    """The page readings by state, counted once per set of reading files (a county's are hundreds of thousands of lines):
    recounted only when a file is added, removed or rewritten."""
    files = sorted(glob.glob(os.path.join(base, "pages", "*", "*.jsonl.gz")))
    stamp = tuple((f, os.path.getmtime(f), os.path.getsize(f)) for f in files)
    hit = _PAGE_STATES.get(base)
    if hit and hit[0] == stamp:
        return hit[1], len(files)
    states: dict = {}
    for f in files:
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                st = rec.get("state") or rec.get("status") or "unknown"
                states[st] = states.get(st, 0) + 1
    _PAGE_STATES[base] = (stamp, states)
    return states, len(files)


def archive(county: str) -> dict | None:
    """A delivered county's archive, stage by stage, from its committed summaries. None where nothing is delivered."""
    base = os.path.join(RECORDS, county.lower())
    man = _json(os.path.join(base, "manifest", "summary.json"))
    if not man:
        return None
    tot = man.get("total") or {}
    states, files_read = _page_states(base)
    read = sum(states.values())
    links = _json(os.path.join(base, "links", "summary.json")) or {}
    tl = links.get("tract_links") or {}
    idx = index_meta(county)
    return {
        "delivered": {"files": tot.get("files"), "bytes": tot.get("bytes"), "page_occurrences_counted": tot.get("page_occurrences"),
                      "files_not_yet_counted": tot.get("paged_files_unknown_count"), "manifest_built": man.get("built")},
        "page_images_held": "on the delivery's share, fetched a page at a time; a few volumes are held on this machine",
        "machine_read": {"pages": read, "files": files_read, "by_state": states,
                         "share_of_counted": round(read / tot["page_occurrences"], 3) if tot.get("page_occurrences") else None},
        "linked": {"corroborated": tl.get("corroborated"), "candidate": tl.get("candidate"), "conflict": tl.get("conflict"),
                   "names_only": tl.get("names_only"), "tracts_considered": links.get("tracts_considered"), "built": links.get("built")},
        "index": idx or None,
        "checked_by_a_person": 0,
        "note": ("Machine readings are not human review: no value in this archive has been checked by a person yet. A tract link "
                 "is a lead with its evidence, not a title finding."),
    }


def county(county_name: str) -> dict:
    """One county's records status, as the tract pages and the records desk say it."""
    t = tracker()
    row = t["counties"].get(county_name) or {}
    a = archive(county_name)
    return {"county": county_name, "request_stage": row.get("stage") or "not in the tracker", "tracker_status": row.get("status"),
            "tracker_as_of": t["as_of"], "archive": a,
            "documents_held": bool(a), "line": line(county_name, row.get("stage"), a, t["as_of"])}


def line(county_name: str, stage: str | None, a: dict | None, as_of: str | None) -> str:
    when = f" (request tracker, {as_of})" if as_of else " (request tracker)"
    if a:
        m = a["machine_read"]
        return (f"{county_name} County's clerk records are delivered and in the archive: {m['pages']:,} pages machine-read so far "
                f"of the {a['delivered']['page_occurrences_counted']:,} counted (some image files are not counted yet), none checked by a "
                f"person yet{when}.")
    if not stage:
        return f"{county_name} County's clerk records: no request on file{when}."
    meaning = {"purchased": "purchased, not yet delivered", "ordered": "ordered, not yet delivered",
               "quoted": "a price is quoted; nothing is purchased", "quote pending": "a quote is pending; nothing is purchased",
               "acknowledged": "the request is acknowledged; no quote yet", "no bulk copy offered": "the clerk offers no bulk copy",
               "replied, a question or form open": "the clerk has replied; a question or form is open",
               "requested, no reply recorded": "requested; no reply recorded"}.get(stage, stage)
    return (f"{county_name} County's clerk real-property records: {meaning}{when}. No recorded deed, easement, restriction or lien "
            f"from this county is in Acre AI yet.")


def statewide() -> dict:
    """The 254 counties by request stage, and the delivered counties by archive stage."""
    t = tracker()
    by = {}
    for c, r in t["counties"].items():
        by[r["stage"]] = by.get(r["stage"], 0) + 1
    delivered = [c for c in t["counties"] if archive(c)]
    return {"as_of": t["as_of"], "counties": len(t["counties"]), "by_stage": by, "delivered": delivered}


PLAN = ("Our plan is to build comprehensive coverage of publicly available county clerk real-property records across all 254 "
        "Texas counties, with a longer-term goal of expanding throughout the United States. As records are acquired and linked, "
        "developers will be able to trace more property findings back to the recorded documents behind them. Coverage varies "
        "today, and Acre AI shows what is available for each property.")
# what the plan is not, said beside it every time it is shown
PLAN_NOTE = ("A plan, not a coverage claim, a purchase commitment or a completion date, and not an assurance that every historic "
             "document can be had. Outside Texas the offices that keep land records go by different names, so the longer-term goal "
             "is county and local land-record coverage. Access to a county's online search portal is not possession of its document "
             "images or permission to redistribute them.")


if __name__ == "__main__":
    import sys
    print(json.dumps(county(sys.argv[1]) if len(sys.argv) > 1 else statewide(), indent=1))
