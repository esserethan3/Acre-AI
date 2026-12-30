#!/usr/bin/env python3
"""
smoke_present — the two presentations (present.py) in a real browser: the portal as a land developer is shown it
(ACRE_PRESENTATION=developer) and as an oilfield owner is (oilfield), each over a workspace of its own whose texts hold
what the mode leaves out. smoke_portal.py runs it after its own pass; alone, for both modes or one:

    python3 platform/portal/smoke_present.py [developer | oilfield]

It was written on 2026-12-26, when the Projects page, Settings and the runsheet were found not to open in a mode that
no test had opened, and a letter, an answer or a note that the mode shows short was found to be saved short over the
one on file. What it holds, in each mode:

  * every page the rail lists opens, and so do the pages behind them that Room.pages names; none says undefined, null
    or None, a word of the scoring model, or in the developer mode one of oil, gas or minerals, but those named here
    (SAID). A tract's lines on the public records are told in their sources' own words, whatever those are: a line is
    left out for what it is about, which is held apart (Room.lines);
  * nothing that a page reads or a file holds gives away what was bid for a tract, but the letter itself;
  * a letter, a response and an answer opened in their forms and saved with nothing typed stay as they were on file,
    and so do the other texts a person typed, sent back as the API showed them; a new text replaces the old one;
  * what is left out is counted where it is left out, and the page says how much it is: the plan, the requests, a
    tract's lines, the data room, the memos, the records desk's lists and its runsheet; what is told of one tract and
    what is counted make up what the ordinary portal tells of it; a memo that is nothing without the scores is
    refused, and says why;
  * the records desk lists an instrument by what it is about, in the clerks' short forms too, and opens no page on
    which only papers that it leaves out stand, nor its picture;
  * a saved search tells of a tract that came or went, and of nothing else, whichever portal ran it last; its run, its
    page and its export keep to the map area that it was saved with, and so does the monitor.

Every tract, party and paper in it is made up. The server asks no outside host (smoke_portal.NO_OUTSIDE).
"""
from __future__ import annotations
import base64, contextlib, csv, html, io, json, os, re, runpy, shutil, sqlite3, subprocess, sys, tempfile, threading
import time, urllib.error, urllib.parse, urllib.request
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__))

MODES = ("developer", "oilfield")
COUNTY, APN = "Bell", "DEMO-1"
SITE = f"/api/site/{COUNTY}/{APN}"
ASK = "200 acres or more in Bell county"
# a search that two of the tracts meet, and a map area that holds one of them (_index)
ASK_NEAR, AREA, FAR = "50 acres or more in Bell county", {"circle": [-97.45, 31.05, 3]}, "FAR-1"
HIDDEN_ASK = "tier 1 parcels with readiness above 60 in Bell county for a 10 MW load"
ASK_LINE = ASK_NEAR + " within 5 miles of a gas pipeline with mineral rights"
NOT_SHOWN = "not shown in this presentation"                 # (present.NOT_SHOWN)

# texts a person typed that a presentation shows short, or not at all
ANSWER = ("We can serve the tract from the 12-inch line on the county road; the 10 MW load needs a study, and a gas "
          "pipeline crosses the route.")
OFFER_NOTE = "The seller keeps the minerals; the oil and gas lease ends in May. Tier 1 on our own list."
REASON = "Tier 1 on our own list, and the oil and gas lease fell through"
CONTACT_NOTE = "asks about the oil and gas lease and about our Tier 1 list"
COMMITMENT = ("TITLE COMMITMENT\nSchedule B: a 50 foot pipeline easement in favor of a gas company crosses the tract. "
              "Mineral estate reserved by a prior owner. No recorded access to a public road.")
SURVEY = "ALTA/NSPS LAND TITLE SURVEY of 423.0 acres. A gravel drive crosses the south line."

# What was offered for the tract, asked for it and agreed, what a draft offers and what is put down: amounts that stand
# nowhere else in the workspace. BID finds each in a page, a file or an answer, with the gaps between them and what
# they come to for one of the tract's 423 acres.
LOI, COUNTER, REPLY, DRAFT, EARNEST, OPTION = 1234567, 2345678, 1530003, 1765432, 12346, 4567
SCORED = 200                           # memos written with the scores: as many as the Reports page lists (app.reports)


def _bid(acres: float = 423.0) -> str:
    end = r"(?![\d,]*\d)"
    out = [rf"\$12,?346{end}|earnest\W{{1,4}}12346{end}", rf"\$4,?567{end}|option_fee\W{{1,4}}4567{end}",
           r"gap_pct\W{1,4}-?\d"]
    for n in (LOI, COUNTER, REPLY, DRAFT, COUNTER - LOI, COUNTER - REPLY):
        out.append(rf"(?<![\d.,])(?:{n}|{n:,}){end}|\${n / 1e6:.2f}M\b")
    for each in (n / acres for n in (LOI, COUNTER, REPLY, DRAFT)):
        whole = "|".join(f"{n}|{n:,}" for n in sorted({int(each), round(each)}))
        tenths = "|".join(sorted({f"{int(each * 10) / 10:.1f}", f"{each:.1f}"}))
        out.append(rf"(?:\$|per.acre\W{{1,4}})(?:{whole}){end}|(?<![\d.,])(?:{tenths})\d*")
    return "|".join(out)


BID = re.compile(_bid())
BLANK = re.compile(r"\b(?:undefined|null|NaN)\b|\[object |\bNone(?= \(|$)|[=:] None\b")
SCORING = re.compile(r"(?i:\b(?:scores?|scored|re-?scored|scoring|readiness|verdicts?|tier [123]|ranks|ranked|weighted|"
                     r"weights|qualified|price card|residual|likely (?:no-)?go)\b)|\bINVESTIGATE\b|\bNO-GO\b")
OIL = re.compile(r"\b(?:oil|gas|petroleum|minerals?|royalt(?:y|ies)|rrc|railroad commission|oilfield|leases?|leased|"
                 r"pooling|pooled units?|frac|w-1|hydrocarbons?|disposal wells?|injection wells?|horizontal laterals?|"
                 r"drilling permits?|produced water|wellbores?)\b", re.I)
# what may be said in such words, taken out of a line before it is read: a memo's own word of what it is not; and in
# the developer mode what it leaves out, as the runsheet does, a water right's question, and whose map a survey is
# drawn on
SAID = re.compile(r"\bno score, rank or recommendation\b|^Statuses, not a score\b", re.I)
SAID_OIL = re.compile(r"\bleaves oil, gas and mineral (?:subjects|instruments) out\b|\bsale or lease\b|\bGLO·RRC\b|"
                      r"\boil, gas and mineral subjects are outside this memo\b", re.I)

# The survey that the made-up tract of the records desk lies in, which the Commission's map gives.
ITS_SURVEY = """
county, apn = instruments.sample_tract(); legal = instruments.sample_rows(county, apn)[0]["legal"]
unit = instruments._unit(legal); cached = instruments.surveys_cached
here = {"abstract_no": unit["abstract"], "abstract": "A-" + unit["abstract"], "survey": legal["Survey"],
        "section": unit["section"], "block": legal.get("Block")}
instruments.surveys_cached = lambda c, a: {"surveys": [dict(here)]} if (c, str(a)) == (county, apn) else cached(c, a)
"""
# The portal, started with three things stood in for that this machine may not have: that survey, the reader of the page
# images, by the made-up papers' own words, and the map itself, which does not answer; and with an archive of its own,
# so that nothing here reads a delivered one, or writes beside it.
SERVE = """
import os, runpy, sys
sys.path.insert(0, os.getcwd())
import docarchive, instruments, landrecords, records_sample
docarchive.DB_DIR = os.path.join(os.path.dirname(os.environ["ACRE_REPORTS"]), "archive")
def silent(*a, **k):
    raise RuntimeError("RRC map service did not answer: timed out")
landrecords._gis = silent
""" + ITS_SURVEY + """
def words(path):
    name, page = os.path.basename(path)[:-4].rsplit("-p", 1)
    said = next((d["body"] for d in records_sample.SET if d["id"] == name), []) if page == "1" else []
    box = {"conf": 96.0, "w": 38, "h": 22, "block": 1, "line": 1}
    return [dict(box, t=w, x=130 + 40 * i % 900, y=200 + 30 * n, par=n + 1)
            for n, line in enumerate(said) for i, w in enumerate(line.split())]
instruments.ocr = words; instruments._tess_version = lambda: "stand-in"
sys.argv[0] = "app.py"; runpy.run_path("app.py", run_name="__main__")
"""

# Thirty tracts that do not change, a search over their county and one inside a map area that holds a single one of
# them, run by the page's route and by the monitor's pass, with a presentation off and on in turn, as a restart turns
# it, and once more with the tracts filed in another order (alike as they are, a list cut at 25 is of the same 25);
# then one tract that did come and one that went, a run that began before another had told of the same tract, an index
# renewed within the quarter hour that the page's searches are kept, a pass of the monitor as a process of its own, a
# list that is cut at its limit, and a store from before a presentation's runs had a place of their own. Two customers'
# searches that read the same, and what is said of a monitor that was started for the other portal. And what
# needs something this machine may not have: a delivered archive, for which one of three instruments is made up (a
# deed that ends on the page where a lease begins that is headed an agreement, an instrument without a name, and two
# pages in none) beside 450
# leases that every list puts before thirty deeds, more than a search looks through at first, and a survey search when
# the Commission's map does not answer. A page that was opened in one mode saves, reads and signs out in another. And
# a host that holds neither a page reader nor a PDF writer. And the page's scripts, which a browser keeps: each is
# asked for at an address that changes with it. It runs in a process of its own, over throwaway stores (test_portal's).
WATCH = """
import asyncio, contextlib, io, json, os, re, subprocess, sys, types
sys.path.insert(0, os.getcwd())
import test_portal as T
import pyarrow, pyarrow.parquet as pq
T.make_index(); path = os.path.join(os.environ["ACRE_INDEX"], "Bell.parquet"); one = pq.read_table(path).slice(0, 1)
def tract(apn, lon):
    t = one
    for k, v in (("apn", apn), ("location.lon", lon)):
        t = t.set_column(t.schema.get_field_index(k), t.schema.field(k), pyarrow.array([v], t.schema.field(k).type))
    return t
tracts = [one] + [tract("T%02d" % i, -97.6 - i / 1000) for i in range(29)]
def file(rows):
    pq.write_table(pyarrow.concat_tables(rows), path)
file(tracts)
from fastapi.testclient import TestClient
import app as A, db, monitor, present
A.bootstrap(); A.x("delete from saved_searches"); c = TestClient(A.app)
c.post("/api/login", json={"email": A.DEMO_EMAIL, "password": os.environ["ACRE_DEMO_PASSWORD"]})
ask = {"text": "50 acres or more in Bell county", "monitor": 1}; circle = {"circle": [-97.45, 31.05, 3]}
whole, inside = [c.post("/api/searches", json=dict(ask, name=n, area=a)).json()["id"]
                 for n, a in (("county", None), ("area", circle))]
def said(f):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        f()
    return [x.split(" ", 1)[1].strip() for x in out.getvalue().splitlines() if "live sites" not in x]
def turn(on, how):
    present.MODE, present.ON, present.OILFIELD = "developer" if on else "", on, False; A._search_cache.clear()
    was = (A.q1("select max(id) as n from alerts") or {}).get("n") or 0; runs = []; lines = []
    if how == "monitor":
        sys.argv = ["monitor.py", "--status"]; lines = said(monitor.run_searches) + said(monitor.main)
    else:
        runs = [c.post("/api/searches/%d/run" % i, json={}).json() for i in (whole, inside)]
    told = [a["kind"] + ": " + a["text"] for a in A.q("select kind, text from alerts where id > ? order by id", (was,))]
    rows = c.get("/api/searches").json()["searches"]
    return {"on": on, "how": how, "told": told, "first": [r["since"]["first"] for r in runs], "lines": lines,
            "listed": [len(r["qualified_rows"]) for r in runs], "shown": [sorted(s["last_counts"] or []) for s in rows],
            "own": sorted({k for s in rows for k in s if k.startswith("list_")})}
turns = [turn(on, how) for on in (False, True, False) for how in ("page", "monitor")] + [turn(True, "monitor")]
file(tracts[::-1]); turned = [turn(on, "page")["told"] for on in (False, True)]
keys = json.loads(A.q1("select list_keys_json as k from saved_searches where id=?", (whole,))["k"])
keys = ["Bell|GONE" if k == "Bell|T03" else k for k in keys]
A.x("update saved_searches set list_keys_json=? where id=?", (json.dumps(keys), whole))
moved = turn(True, "monitor")["told"]
stale = A.q1("select * from saved_searches where id=?", (inside,))
new = [{"county": "Bell", "apn": "NEW", "acres": 5.0}]
once = [A.record_run(dict(stale), {"rows": list(new), "matched": 1}, 1) for _ in "ab"]
c.post("/api/search", json={"text": ask["text"]}); file([t for t in tracts if t["apn"][0].as_py() != "T05"])
renewed = c.post("/api/searches/%d/run" % whole, json={}).json()["since"]
renewed = [[x["apn"] for x in renewed[k]] for k in ("entered", "left")]
c.post("/api/search", json={"text": ask["text"]}); file(tracts); last = A.q1("select max(id) as n from alerts")["n"]
said(monitor.run_searches); back = [a["text"] for a in A.q("select text from alerts where id>?", (last,))]
never = [c.get("/api/searches").json().get("monitor_note"), c.get("/api/data").json()["monitor"]["note"]]
passed = subprocess.run([sys.executable, "-B", "monitor.py", "--once"], capture_output=True, text=True, timeout=240)
def noted():
    out = []
    for on in (True, False):
        present.MODE, present.ON, present.OILFIELD = "developer" if on else "", on, False
        told = c.get("/api/searches").json().get("monitor_note"); page = c.get("/api/data").json()["monitor"]
        out.append(told if page.get("note") == told else "one page says it, the other does not")
    return out
notes = [noted()]; present.MODE, present.ON = "developer", True; said(monitor.once); notes.append(noted())
for ago in (50000, 100000):
    A.x("update activity set at=at-? where workspace_id=0 and text like ?", (ago, '%"presentation": null%'))
    notes.append(noted())
asks = ["50 acres or more in Bell county with mineral rights", "at least 50 acres in Bell county"]
def shared(mode):
    present.MODE, present.ON, present.OILFIELD = mode, bool(mode), mode == "oilfield"; A._search_cache.clear()
    read = [A.run_search(t, {"id": n})["profile"] for n, t in enumerate(asks, 1)]
    return [len(A._search_cache), [p["text"] for p in read], [p["ignored"] for p in read]]
others = [shared(mode) for mode in ("", "developer", "oilfield")]
present.MODE, present.ON, present.OILFIELD = "developer", True, False
def cut(rows, matched):
    s = A.q1("select * from saved_searches where id=?", (inside,))
    f = {"rows": [{"county": county, "apn": apn} for county, apn in rows], "matched": matched}
    A._record_run_list(s, f); s = A.q1("select list_counts_json as n from saved_searches where id=?", (inside,))
    return [[x["apn"] for x in f["since"][k]] for k in ("entered", "left")] + [
        f["since"].get("cut_in"), json.loads(s["n"]).get("cut_in")]
cut([("Bell", "1"), ("Cooke", "2"), ("Dallas", "3")], 5)
pushed = [cut([("Bell", "1"), ("Bell", "4"), ("Cooke", "2")], 6)]
pushed.append(cut([("Bell", "1"), ("Cooke", "2"), ("Ellis", "9")], 3))
old = os.path.join(os.path.dirname(os.environ["ACRE_PORTAL_DB"]), "before.sqlite"); con = db.connect(old)
for k in ("list_run", "list_counts_json", "list_keys_json"):
    con.execute("alter table saved_searches drop column " + k)
for n, counts in ((1, {"matched": 2, "listed": 2}), (2, {"matched": 2, "qualified": 2, "tier1": 1}), (3, None)):
    con.execute("insert into saved_searches (workspace_id, name, text, last_run, last_counts_json) "
                "values (1, 'a', 'b', ?, ?)", (n, counts and json.dumps(counts)))
con.commit(); con.close(); con = db.connect(old)
columns = "last_run, last_counts_json, list_run, list_counts_json"
before = [[at, sorted(json.loads(counts or "{}")), own, sorted(json.loads(listed or "{}"))] for at, counts, own, listed
          in con.execute("select %s from saved_searches order by id" % columns)]
A.docarchive.DB_DIR = os.path.join(T.TMP, "archive"); A.docarchive.build = lambda county: None
con = A.docarchive.connect("Martin")
con.execute("insert into files (source_id, path, pages) values ('v1', 'v1.tif', 6)")
said = ["All of Section 1", "The deed ends. The lease begins", "of oil and gas", "a well of oil", "a gate", ""]
con.executemany("insert into pages (page_id, source_id, pos, status, text) values (?, 'v1', ?, 'read', ?)",
                [("v1#p%d" % n, n, t) for n, t in enumerate(said, 1)])
con.executemany("insert into docs (doc_id, source_id, title, index_types, kind, pages) values (?, 'v1', ?, ?, 'x', ?)",
                [("v1:d0001", "", "WD", json.dumps(["v1#p1", "v1#p2"])), ("v1:d0002", "AGREEMENT", "OGL",
                 json.dumps(["v1#p2", "v1#p3"])), ("v1:d0003", None, None, json.dumps(["v1#p4"]))])
con.executemany("insert into doc_tracts (doc_id, apn, status) values (?, '1', 'corroborated')",
                [("v1:d0001",), ("v1:d0002",)])
con.executemany("insert into fields (doc_id, key, value, page_id) values (?, ?, ?, 'v1#p1')",
                [("v1:d0001", "land", "all of Section 1"), ("v1:d0001", "note", "the oil and gas lease"),
                 ("v1:d0002", "land", "all of Section 1")])
con.execute("insert into files (source_id, path, pages) values ('v2', 'v2.tif', 480)")
for n in range(1, 481):
    doc, page, deed = "v2:d%04d" % n, "v2#p%d" % n, n > 450
    con.execute("insert into pages (page_id, source_id, pos, status, text) values (?, 'v2', ?, 'read', 'salt')",
                (page, n))
    con.execute("insert into docs (doc_id, source_id, title, index_types, kind, pages, text) "
                "values (?, 'v2', '', ?, 'x', ?, ?)", (doc, "WD" if deed else "OGL", json.dumps([page]),
                                                       "salt" + " and a road along the north line" * deed))
    con.execute("insert into review (kind, doc_id, page_id) values ('boundary', ?, ?)", (doc, page))
for name in ("pages_fts", "docs_fts"):
    con.execute("insert into %s (%s) values ('rebuild')" % (name, name))
con.commit(); con.close()
def archive(mode):
    present.MODE, present.ON, present.OILFIELD = mode, bool(mode), mode == "oilfield"; at = "/api/archive/Martin/"
    ask = lambda path: c.get(at + path)
    r = [ask("doc/v1:d000%d.csv" % n) for n in (1, 2)]; found = ask("search?q=oil").json()
    first, second, queue, placed = [present.scrub_response(ask(x).json(), at + x.partition("?")[0]) for x in (
        "search?q=salt&limit=20", "search?q=salt&limit=1&offset=1", "review?limit=20",
        "tract/1/history")]                                  # (as the middleware does)
    past = [[[x[k] for x in f[name]], f.get("not_shown")] for f, name, k in (
        (first, "docs", "doc_id"), (first, "other_pages", "page_id"), (second, "docs", "doc_id"),
        (queue, "items", "doc_id"))]
    return {"files": [[f.status_code, [x.split(",")[4:6] for x in f.text.splitlines()[1:]]] for f in r],
            "pages": [ask("page/v1%%23p%d" % n).json().get("text") for n in range(1, 7)],
            "found": [[p["page_id"] for p in found["other_pages"]], found.get("not_shown")], "past": past,
            "history": [sorted(x["doc_id"] for rows in placed["lanes"].values() for x in rows),
                        placed.get("not_shown")],
            "refused": [[r.status_code, r.text] for r in (ask("page/v1%23p3.png"), ask("reviews.jsonl"))]}
archives = [archive(mode) for mode in ("oilfield", "developer")]
project = c.post("/api/projects", json={"name": "P", "description": "Tier 1 land"}).json()["id"]
def saved(mode, drawn):
    present.MODE, present.ON, present.OILFIELD = mode, bool(mode), mode == "oilfield"
    r = c.patch("/api/projects/%d" % project, json={"description": ""},
                headers={"x-acre-presentation": drawn} if drawn else {})
    kept = A.q1("select description as d from projects where id=?", (project,))["d"]
    return [r.status_code, "another mode" in r.text, kept]
drawn = [saved(*x) for x in (("", "developer"), ("oilfield", "developer"), ("developer", "none"),
                             ("developer", "developer"), ("developer", ""), ("", "none"))]
present.MODE, present.ON, present.OILFIELD = "developer", True, False; other = TestClient(A.app)
other.post("/api/login", json={"email": A.DEMO_EMAIL, "password": os.environ["ACRE_DEMO_PASSWORD"]})
reads = []
for drawn_in in ("oilfield", "none", "developer"):
    headers = {"x-acre-presentation": drawn_in}
    for r in (other.get("/api/projects", headers=headers), other.get("/api/knowledge/export?drawn=" + drawn_in)):
        reads.append([r.status_code, r.text[:200] if r.status_code != 200 else ""])
reads.append(other.post("/api/logout", headers={"x-acre-presentation": "none"}).status_code)
instruments = A.instruments; instruments.READS = os.path.join(T.TMP, "reads")
import lgs_pageimg; lgs_pageimg.CACHE = os.path.join(T.TMP, "pages")
""" + ITS_SURVEY + """
A.index_row_loose = A._rec_tract = lambda *a: {"parcel.county": county, "apn": apn}
def none(program, *a, **k):
    raise FileNotFoundError(program[0])
instruments.subprocess = types.SimpleNamespace(run=none, TimeoutExpired=subprocess.TimeoutExpired)
sys.modules["pymupdf"] = None
bare = [c.post("/api/records/search", json={"county": county, "apn": apn, "sample": 1, "search_in": ["documents"], **d})
        for d in ({"term": "warranty deed"}, {"text": "acre"})]
bare = [[sorted(x["id"] for x in r.json()["documents"]), r.json()["notes"]] for r in bare]
sheet = c.get("/api/records/tract/%s/%s/runsheet.pdf?sample=1" % (county, apn))
bare.append([sheet.status_code, sheet.text, len(A.q("select 1 from activity where text like '%runsheet%'"))])
loops = []
def away(*a, **k):
    try:
        asyncio.get_running_loop(); loops.append("on the loop")
    except RuntimeError:
        loops.append("beside it")
    raise RuntimeError("the Commission's map service did not answer")
A.landrecords.survey_search = away
def asked():
    r = TestClient(A.app, raise_server_exceptions=False, cookies=c.cookies).post(
        "/api/records/search", json={"county": "Bell", "abstract": "1", "search_in": ["abstracts", "parcels"]})
    return [r.status_code, r.text]
silent = asked(); A.landrecords.parcels_in = away
A.landrecords.survey_search = lambda *a, **k: {"surveys": [{"abstract": "A-1", "rings": []}]}
def scripts(page):
    return re.findall(r'(?:src|href)="(/[^"]+[.](?:js|css)[^"]*)"', page)
kept = [[at, r.status_code, r.headers.get("cache-control"),
         c.get(at, headers={"if-none-match": r.headers.get("etag", "")}).status_code]
        for at in scripts(c.get("/").text) for r in [c.get(at)]]
own = os.path.join(T.TMP, "own"); os.makedirs(own); stands, A.OWN_FILES["static"] = A.OWN_FILES["static"], own
named = []
for when, text in ((1, "a"), (2, "b"), (3, "b"), (4, "a")):
    with open(os.path.join(own, "x.js"), "w") as fh:
        fh.write(text)
    os.utime(os.path.join(own, "x.js"), (when, when))
    named.append(scripts(A._versioned('<script src="/static/x.js"></script><link href="/static/none.css">')))
A.OWN_FILES["static"] = stands
print(json.dumps({"kept": kept, "named": named, "turns": turns, "moved": moved, "pushed": pushed, "before": before,
                  "away": [silent, asked()],
                  "turned": turned, "once": once, "renewed": renewed, "archives": archives, "drawn": drawn,
                  "reads": reads,
                  "notes": notes, "others": others, "back": back, "never": never, "bare": bare, "loops": loops,
                  "passed": [passed.returncode, passed.stdout.count("monitor pass"), passed.stderr[-300:]]}))
"""

# One tract with a text that a person typed in each box that an answer, a page or a file tells again, read in the
# ordinary portal and in both presentations. Each such text holds a phrase that the platform's own sentences are told
# without, between words that no other text has (PARTS): it is told whole, or said to be not shown, and never told with
# its middle gone (the last stands in the box of a zoning district, which is told as it was typed); `late` holds its
# word past the eightieth character, where some lists cut a reason. Then what each mode leaves out, against the ordinary
# portal's own count; what the engine reads of the answers, and what a re-scoring stores; and answers that a page saves
# after somebody else has. It runs in a process of its own, over throwaway stores (test_portal's).
PARTS = {"heron bridge and pipeline cross the brook": ("heron bridge", "cross the brook"),
         "ferry landing; residual land value $2 an acre; mossy gate": ("ferry landing", "mossy gate"),
         "walnut fence beside the old orchard": ("walnut fence", "old orchard"),
         "a mill district, RRC pipelines, and housing": ("mill district", "and housing")}
TRACT = "PARTS = " + repr(PARTS) + """
import base64, json, os, sys
sys.path.insert(0, os.getcwd())
import test_portal as T
T.make_index()
from fastapi.testclient import TestClient
import app as A, present
A.bootstrap(); c = TestClient(A.app); at = "/api/site/Bell/DEMO-1"
heron, ferry, walnut, zone = PARTS
c.post("/api/login", json={"email": A.DEMO_EMAIL, "password": os.environ["ACRE_DEMO_PASSWORD"]})
def send(method, path, **d):
    r = c.request(method, path, json=d); return r.json() if r.status_code == 200 else [r.status_code, r.text]
def one(sql, *args):
    return next(iter(A.q1(sql, args).values()))
late = "the heath road is long and the price is far above ours for a tract of this size and age, "
late += "and the oil and gas lease stands"
pid = send("POST", "/api/projects", name="P", description=ferry, criteria_text=heron)["id"]
sid, away = send("POST", "/api/projects/%d/import" % pid, text="Bell,DEMO-1\\nBell,FLOOD-1\\n")["ids"]
send("PATCH", "/api/sites/%d" % away, stage="rejected", reason=late); send("PATCH", "/api/sites/%d" % sid, note=ferry)
for kind, who, said, result in (
        ("access", "The city", heron, {"permit": heron, "note": walnut}),
        ("water", "A district", ferry, {"afy": 12, "kind": heron, "note": walnut}),
        ("zoning", "The city", walnut, {"zoning": zone, "process": ferry, "note": walnut}),
        ("sewer", "The city", walnut, {"gpd": 9, "note": ferry}),
        ("power", "The utility", walnut, {"mw": 40, "station": "Mossy", "in_service": "2029", "note": heron}),
        ("title", "The clerk", heron, {})):
    asks = heron if kind == "sewer" else "on file?"
    n = send("POST", at + "/requests", kind=kind, authority=who, question=asks)["id"]
    for d in ({"status": "requested"}, {"status": "received", "response": said, "result": result},
              {"status": "verified"})[:2 if kind == "title" else 3]:
        send("PATCH", "/api/requests/%d" % n, **d)
clerk = "/api/requests/%d" % n; send("PATCH", "/api/workspace", share_knowledge=True)
for d in ({"kind": "asking", "price": 2400000, "source": heron, "licence": ferry},
          {"kind": "sale", "price": 2300000, "acres": 423, "date": "2024-05-01", "source": "a recorded deed; " + ferry},
          {"kind": "comp", "price": 1000000, "acres": 200, "date": "2025-01-01", "source": walnut},
          {"kind": "comp", "price": 1000001, "acres": 200, "date": "2025-01-01", "source": heron}):
    send("POST", at + "/market", **d)
send("POST", "/api/searches", text="50 acres or more; " + ferry, name=heron, monitor=1)
title = "Schedule B. 1. Restrictive covenants. 2. An oil and gas lease. 3. A mineral reservation. 4. A fence encroaches"
for kind, text in (("title", title), ("phase1", "The site is to be seen in May, and the report is to follow in June.")):
    text = base64.b64encode(text.encode()).decode()
    send("POST", at + "/documents", kind=kind, name=kind + ".txt", content_b64=text)
send("POST", at + "/investigate"); plan = send("GET", at + "/research")["plan"]
asked = {q["question"]: "/api/research/%d" % q["research_id"] for q in plan if q.get("research_id")}
phase, other = asked["a Phase I environmental site assessment"], asked["geotechnical borings for the building pads"]
send("PATCH", other, status="received", answer=heron, source=ferry)
send("POST", at + "/contacts", role="other", name="The office", org="Records", notes=heron)
send("POST", at + "/tasks", title=ferry, due_at="2030-01-01", kind="custom")
routes = [at + x for x in ("", "/text", "/research", "/requests", "/acquisition", "/market", "/documents")]
routes += ["/api/" + x for x in ("projects", "projects/%d" % pid, "sites", "sites/%d" % sid, "sites/%d" % away, "data",
                                 "searches", "tasks?scope=open", "digest", "digest.md", "knowledge", "activity",
                                 "knowledge/export", "knowledge/export?format=json", "activity?format=csv",
                                 "knowledge?pooled=1", "pipeline")]
ws = one("select workspace_id from sites where id=?", sid)
def texts(v, key):
    for k, x in v.items() if isinstance(v, dict) else ((key, x) for x in v) if isinstance(v, list) else ():
        yield from texts(x, k)
    if isinstance(v, str):
        yield key, v
def told(mode):
    present.MODE, present.ON, present.OILFIELD = mode or None, bool(mode), mode == "oilfield"; A._search_cache.clear()
    a = {}; out = {"cut": [], "late": [], "whole": {t: [] for t in PARTS}, "marked": 0}
    memo = send("POST", "/api/reports", county="Bell", apn="DEMO-1")["token"]
    for path in [*routes, "/r/%s.md" % memo]:
        r = c.get(path); d = r.json() if "json" in r.headers["content-type"] else r.text.splitlines()
        a[path] = d = present.scrub_response(d, path.partition("?")[0]) if mode and isinstance(d, dict) else d
        for key, x in texts(d, "a line"):
            for t, ps in PARTS.items():
                # (a search names one by one the parts of its sentence that it did not read, each in the asker's words)
                if any(p in x for p in ps) and not (key == "ignored" and x != t and x in t):
                    (out["whole"][t] if t in x else out["cut"]).append(path.replace(at, "") + " " + key)
            out["marked"] += present.NOT_SHOWN in x; out["late"] += [path + " " + key] * ("the heath road" in x)
    s, r = a[at], a[at + "/research"]; A.x("update sites set readiness=1, snapshot_json=null where id=?", (sid,))
    A.rescore_live(workspace_id=ws); read = dict(A.index_row("Bell", "DEMO-1")); A.overlay(read, ws, "Bell", "DEMO-1")
    file = a["/api/knowledge/export?format=json"]["entries"]
    lists, heard = a["/api/data"]["api"], a["/api/knowledge"]["own"]["by_authority"]
    return {**out, "listed": [len(s["evidence"]), len(r["plan"]), *(len(x["lines"]) for x in s["sections"].values())],
            "not_shown": [s["evidence_summary"].get("not_shown") or 0, r["progress"].get("not_shown") or 0,
                          *(x.get("not_shown") or 0 for x in s["sections"].values())], "to_do": len(s["diligence"]),
            "values": [[e[k] for k in ("kind", "source", "verified")] for e in s["values"]["entries"]
                       if e["kind"] != "modeled"],
            "sale": [e["limitation"] for e in s["evidence"] if "value.transaction" in e["key"]],
            "utility": [heard["The utility"][k] for k in ("n", "days_range", "mw", "stations", "in_service")],
            "heard": [heard["The city"]["processes"], heard["The city"]["permits"]],
            "engine": {k: x for k, x in read.items() if k.startswith("confirmed.")},
            "outcome": [e["source"] for e in file if e["kind"] == "outcome"],
            "routes": [x for x in lists["endpoints"] + lists["session"] if "compare" in x or "workspace/export" in x],
            "room": sorted({x for _, x in texts(s, "") if "data room" in x and "covenant" in x}),
            "scored": json.loads(one("select snapshot_json from sites where id=?", sid))}
modes = [told(mode) for mode in ("", "developer", "oilfield")]
def row():
    q = next(q for q in send("GET", at + "/research")["plan"] if "/%s" % q.get("research_id") in phase)
    return [q["status"], q["row_status"], q["updated"] is not None]
paper = [row(), type(send("PATCH", phase, status="received", answer="read")).__name__, row()]
paper += [type(send("PATCH", phase, status="verified", source="the paper itself")).__name__, row()]
n = send("POST", at + "/requests", kind="title")["id"]; path = "/api/requests/%d" % n
send("PATCH", path, status="requested"); was = send("PATCH", path, status="received", response="one")
kept = send("PATCH", path, status="received", response="one", result={}, result_left=["note"])
again = [kept["updated"] == was["updated"], len(A.q("select 1 from activity where text like '%corrected%'"))]
send("PATCH", path, status="received", response="two"); again += [x["text"] for x in A.q(
    "select text from activity where text like '%corrected%'")]
after = [send("PATCH", path, status="verified", seen=was["updated"], result={"note": "x"}),
         send("PATCH", other, status="verified", source="a letter", seen=1.0)]
line = send("PATCH", clerk, status="received", response=ferry)["summary"]
print(json.dumps({"modes": modes, "again": again, "after": after, "paper": paper, "line": line,
                  "on_file": A.q("select status, response from requests where id=?", (n,))}))
"""

# A page opened and read: once every request it made is answered, its text stands still for more than half a second (the
# desk's page asks its last search again after 0.4) and says no longer that it is loading; and again with its folded
# parts open, each of which asks at once for what it holds. What the page does not finish in 25 seconds is said to be
# unfinished.
LOOK = r"""if (!window.__asked) {
  const f = window.fetch; window.__asked = {n: 0}; window.__bids = [];
  const read = async (at, r) => {
    const t = await r.text(), m = __bid.exec(t);
    if (m) __bids.push(at + ': ' + t.slice(Math.max(0, m.index - 60), m.index + 30)); };
  window.fetch = (...a) => {
    const at = String(a[0]); __asked.n++;
    return f(...a).then(r => { if (at.includes('/api/')) read(at, r.clone()).catch(() => {}); return r; })
      .finally(() => { __asked.n--; }); };
}
window.__look = async hash => {
  const v = document.querySelector('#view'), wait = ms => new Promise(r => setTimeout(r, ms));
  const busy = /^\s*(?:Loading|Reading|Searching|Measuring|Screening|Asking|Opening|Writing|Drawing)\b[^\n]*…\s*$/m;
  const end = Date.now() + 25000; let last = '', same = 0;
  const still = async n => {
    same = 0;
    while (Date.now() < end && same < n) {
      await wait(50); const t = v.innerText;
      same = t === last && !__asked.n && t.trim().length > 20 && !busy.test(t) ? same + 1 : 0; last = t; }
    return same >= n; };
  __errs.length = 0; if (location.hash === hash) route(); else location.hash = hash;
  await wait(150); let done = await still(12);
  const folded = [...v.querySelectorAll('details:not([open])')]; folded.forEach(d => { d.open = true; });
  if (folded.length) done = await still(6);
  const bad = v.querySelector(':scope > .card.bad');
  return {still: done, bad: bad ? bad.innerText.slice(0, 200) : null, errs: __errs.slice(0, 4),
          lines: last.split('\n').map(x => x.trim()).filter(Boolean)};
}; true"""

# each letter's form opened, and saved as it stands
LETTERS = r"""(async () => {
  const q = s => document.querySelector(s), all = () => document.querySelectorAll('#verifyCard .vedit');
  const wait = async f => {
    for (let i = 0; i < 100; i++) { const x = f(); if (x) return x; await new Promise(r => setTimeout(r, 100)); }
    return null; };
  await wait(() => all().length); const n = all().length; let saved = 0, whole = 0;
  for (let i = 0; i < n; i++) {
    const list = q('#vList'); all()[i].click();
    if (!await wait(() => q('#vsave'))) break;
    if (q('#vb').value.length > 100) whole++;
    q('#vsave').click();
    if (await wait(() => q('#drawer').hidden && q('#vList') !== list && all().length === n)) saved++;
  }
  return [n, saved, whole];
})()"""
# a received response's form, an answer's, or a suggested letter's, saved as it stands
FORM = r"""(async () => {
  const q = s => document.querySelector(s);
  const wait = async f => {
    for (let i = 0; i < 120; i++) { const x = f(); if (x) return x; await new Promise(r => setTimeout(r, 100)); }
    return null; };
  const open = await wait(() => %(open)s); if (!open) return 'no button';
  open.click(); const go = await wait(() => q('%(save)s')); if (!go) return 'no form';
  const kept = document.querySelectorAll('#drawer .kept').length, box = q('#rver'); if (box) box.checked = false;
  go.click();
  return await wait(() => q('#drawer').hidden) ? 'saved, ' + kept + ' said to be kept' : q('#toast').textContent;
})()"""


# a tract whose lots are counted, which none of the made-up ones is (they have no measured outline)
COUNTED = r"""(() => {
  const real = api;
  api = async (at, o) => {
    const s = await real(at, o);
    if (s && s.overview) s.lot_scenarios = {walk: [], paths: [{
      path: 'wells beside the lake', min_lot_acres: 1.5, measured: 'net of floodplain', density_divisor: 2,
      says: ['The district asks more.'], computed: true,
      products: [{lot_acres: 2.5, lots: 7}, {lot_acres: 10, lots: 3}]}]};
    return s; };
  window.__real = () => { api = real; return true; };
  return true;
})()"""


def _wrong(x: str, dev: bool) -> str:
    own = SAID.sub("", x)
    for rx, t in ((BLANK, x), (BID, x), (SCORING, own), *([(OIL, SAID_OIL.sub("", own))] if dev else [])):
        if m := rx.search(t):
            return f"[{m[0].strip()}] {t[max(0, m.start() - 70):m.end() + 70]}"
    return ""

# the form opened, a colleague's newer texts filed (`newer`, at `path`), and then the form saved as it stands, an
# answer with its box for “Verified” as `tick` says
NEWER = r"""(async () => {
  const q = s => document.querySelector(s);
  const wait = async f => {
    for (let i = 0; i < 120; i++) { const x = f(); if (x) return x; await new Promise(r => setTimeout(r, 100)); }
    return null; };
  const open = await wait(() => %(open)s); if (!open) return 'no button';
  open.click(); const go = await wait(() => q('%(save)s')); if (!go) return 'no form';
  const box = q('#rver'); if (box) box.checked = %(tick)s;
  const filed = await fetch('%(path)s', {method: 'PATCH', headers: {'content-type': 'application/json'},
                                         body: JSON.stringify(%(newer)s)});
  q('#toast').textContent = ''; go.click();
  await wait(() => q('#drawer').hidden || q('#toast').textContent.includes('nothing was saved'));
  return q('#drawer').hidden ? filed.status : q('#toast').textContent;
})()"""
# an answer ticked as verified without its source, its form opened again, and saved once more with it
SOURCE = r"""(async () => {
  const q = s => document.querySelector(s), open = '#researchCard .rans[data-id="%s"]', out = [];
  const wait = async f => {
    for (let i = 0; i < 100; i++) { if (f()) return true; await new Promise(r => setTimeout(r, 100)); }
    return false; };
  await wait(() => q(open)); q(open).click(); q('#ra').value = 'The office has read it.'; q('#rver').checked = true;
  q('#toast').textContent = ''; q('#rsave').click(); await wait(() => q('#toast').textContent);
  out.push(q('#toast').textContent.includes('names its source'), q('#drawer').hidden);
  closeDrawer(); q(open).click(); out.push(q('#ra').value);
  q('#rsrc').value = 'their letter of June'; q('#rver').checked = true; q('#rsave').click();
  out.push(await wait(() => q('#drawer').hidden), q('#toast').textContent); return out;
})()"""
# "Save and verify" pressed with none of the answer's boxes filled, and again with all of them
TWICE = r"""(async () => {
  const q = s => document.querySelector(s);
  const wait = async f => {
    for (let i = 0; i < 100; i++) { if (f()) return true; await new Promise(r => setTimeout(r, 100)); }
    return false; };
  const open = '#verifyCard .vresp[data-id="%s"]'; await wait(() => q(open)); q(open).click();
  await wait(() => q('#vver')); const boxes = [...document.querySelectorAll('#drawer .vres')];
  boxes.forEach(i => { i.value = ''; }); q('#toast').textContent = ''; q('#vver').click();
  const first = await wait(() => q('#toast').textContent.includes('structured result'));
  boxes.forEach(i => { i.value = i.type === 'number' ? '5' : 'by letter'; }); q('#vver').click();
  return [first, await wait(() => q('#drawer').hidden), q('#toast').textContent];
})()"""
# the response's form once more, as a page of the other mode would send it
ANOTHER = r"""(async () => {
  const q = s => document.querySelector(s), was = ME.presentation;
  const wait = async f => {
    for (let i = 0; i < 100; i++) { if (f()) return true; await new Promise(r => setTimeout(r, 100)); }
    return false; };
  await wait(() => q('#verifyCard .vresp')); q('#verifyCard .vresp').click(); await wait(() => q('#vrec'));
  ME.presentation = '%s'; q('#toast').textContent = ''; q('#vrec').click();
  const said = await wait(() => q('#toast').textContent.includes('in another mode'));
  const out = [said, !q('#drawer').hidden]; ME.presentation = was; closeDrawer(); return out;
})()"""


# a read of a page that was opened in another mode, and what its links to files are answered with
READS = r"""(async () => {
  const was = ME.presentation, links = [...document.querySelectorAll('#view a[href^="/api/"]')], out = [];
  ME.presentation = 'another';
  try {
    out.push(await api('/api/projects', {quiet: true}).then(() => 'read', e => e.message));
    for (const a of links) {
      a.addEventListener('click', e => e.preventDefault(), {once: true}); a.click();
      out.push((await fetch(a.href)).status); }
  } finally { ME.presentation = was; }
  return out;
})()"""
# an archive's search kept to a series: asked twice, where the second is not answered and then the first is, and again
ARCHIVE = r"""(async () => {
  const q = s => document.querySelector(s), rest = () => new Promise(r => setTimeout(r, 60)), real = api, asked = [];
  const kept = store.get('arch.last', {}), out = []; store.set('arch.last', {series: 'Court'});
  const one = {doc_id: 'd', path: 'v', series: 'Court', title: 'An older one'};
  const found = {docs: [one], other_pages: [], coverage: {}};
  api = at => at.includes('/search') ? new Promise((ok, no) => asked.push([at, ok, no]))
    : Promise.resolve({by_series: [{series: 'Deeds'}, {series: 'Court'}]});
  try {
    await recArchive('Martin'); out.push(q('#arSeries').value); await rest(); out.push(q('#arSeries').value);
    q('#arForm').requestSubmit(); q('#arForm').requestSubmit(); asked[1][2](new Error('no answer')); await rest();
    out.push(q('#arOut').innerText.trim()); asked[0][1](found); await rest(); out.push(q('#arOut').innerText.trim());
    q('#arForm').requestSubmit(); asked[2][1](found); await rest();
    out.push(q('#arOut').innerText.includes('An older one'));
    out.push(asked.every(x => x[0].includes('series=Court')), store.get('arch.last', {}).series); return out;
  } finally { api = real; store.set('arch.last', kept); }
})()"""
# a tract's documents opened, left and opened again before the first list of its scans is in; a row ticked meanwhile
SCANS = r"""(async () => {
  const q = s => document.querySelector(s), at = location.hash, f = fetch; let n = 0, late = false;
  const wait = async x => {
    for (let i = 0; i < 150; i++) { if (x()) return true; await new Promise(r => setTimeout(r, 40)); }
    return false; };
  const scans = first => new Promise(r => setTimeout(() => {
    late = late || first; r(new Response('{}')); }, first ? 2500 : 0));
  window.fetch = (u, o) => String(u).endsWith('/by_index') ? scans(!n++) : f(u, o); const row = '#rdTable .rdSel';
  try {
    location.hash = '%s'; await wait(() => n && q(row)); location.hash = '#/reports'; await wait(() => !q(row));
    location.hash = '%s'; await wait(() => n > 1 && q(row)); await new Promise(r => setTimeout(r, 200));
    const soon = !late; q(row).click(); await wait(() => late); await new Promise(r => setTimeout(r, 200));
    return [soon, q(row).checked];
  } finally { window.fetch = f; }
})()"""
# instruments of two kinds ticked for a copy, each while its own kind alone is listed, and one of them taken off again
TICKS = r"""(() => {
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const chips = all('#rdChips .chip'), kinds = chips.slice(1, 3), on = () => all('#rdTable .rdSel:checked');
  chips[0].click(); on().forEach(i => i.click());
  for (const k of kinds) { k.click(); q('#rdTable .rdSel').click(); }
  const last = on().length; chips[0].click();
  const both = [on().length, q('#rdSelN').innerText.split(' · ')[0]];
  on()[0].click(); chips[1].click(); chips[0].click();
  return [kinds.length, last, ...both, on().length];
})()"""
# a note typed into the runsheet's page, and what the page says of it
NOTE = r"""(async () => {
  const q = s => document.querySelector(s), box = q('.rec-note[data-id="S01"]'); q('#toast').textContent = '';
  box.value = %s; box.dispatchEvent(new Event('change'));
  for (let i = 0; i < 50 && !q('#toast').textContent; i++) await new Promise(r => setTimeout(r, 100));
  return [q('#toast').textContent, !!box.placeholder];
})()"""


# the runsheet as it is drawn for a viewer, who writes no note: of the box of one that is not shown, what it says
VIEWED = r"""(async () => {
  const role = ME.user.role, box = () => document.querySelector('.rec-note[data-id="S05"]'); ME.user.role = 'viewer';
  document.querySelector('#view').innerHTML = ''; route();
  for (let i = 0; i < 100 && !box(); i++) await new Promise(r => setTimeout(r, 100));
  const all = [...document.querySelectorAll('.rec-note')], b = box(); ME.user.role = role;
  return [all.length > 1 && all.every(x => x.readOnly), b.value, b.placeholder,
    document.querySelector('#view').innerText.includes('type here') || all.some(x => /type here/.test(x.title + x.placeholder))];
})()"""

# two notes, the first of them corrected while it is saved: each is filed, the second words of the first last
NOTES = r"""(async () => {
  const box = i => document.querySelector(`.rec-note[data-id="${i}"]`), real = api, sent = [], free = [];
  const leave = (i, t) => { box(i).value = t; box(i).dispatchEvent(new Event('change')); };
  const rest = () => new Promise(r => setTimeout(r, 40)), let_go = () => { free.splice(0).forEach(f => f()); };
  api = (at, o) => at.includes('/notes') ? new Promise(ok => { sent.push(o.body.id + ' ' + o.body.note);
    free.push(() => ok({})); }) : real(at, o);
  try {
    leave('S01', 'one'); leave('S05', 'two'); leave('S01', 'three'); await rest(); const first = [...sent];
    let_go(); await rest(); let_go(); await rest();
    return [first, sent, box('S01').value];
  } finally { api = real; }
})()"""

# a tract's page at the desk whose papers could not be told apart, the map of the surveys being silent: `documents` null
UNMATCHED = r"""(async () => {
  const real = api, tab = () => [...document.querySelectorAll('.rec-tabs a')].map(a => a.textContent.trim());
  api = async (at, o) => { const a = await real(at, o);
    return /^\/api\/records\/tract\/[^/]+\/[^/?]+(\?|$)/.test(at) ? {...a, documents: null, clerk_loaded: true} : a; };
  try {
    route();
    for (let i = 0; i < 200 && !document.querySelector('#rcUnmatched'); i++) await new Promise(r => setTimeout(r, 40));
    const said = document.querySelector('#rcUnmatched');
    return [!!said && said.innerText.includes('Clerk records are loaded for'), tab().filter(x => /^Documents/.test(x)),
            /null|undefined|NaN/.test(document.querySelector('#view').innerText)];
  } finally { api = real; }
})()"""

# the desk's searches that were saved: the lines and the count, one saved from the form, and run again from its line
KEPT = r"""(async p => {
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const said = () => all('#raList .row > span:first-child').map(x => x.innerText);
  const wait = async x => { for (let i = 0; i < 200 && !x(); i++) await new Promise(r => setTimeout(r, 40)); };
  const fill = p => all('input[id^=ra_]').forEach(i => { const x = p[i.id.slice(3)];
    if (i.type === 'checkbox') i.checked = !!x; else i.value = x || ''; });
  const out = [said(), (q('#raList .recHid') || {innerText: ''}).innerText], n = said().length;
  fill(p); all('.raIn').forEach(i => { i.checked = i.value === 'documents'; });
  q('#raSave').click(); await wait(() => said().length > n); out.push(said()[0]);
  fill({county: 'Nowhere'}); q('.raRun').click(); await wait(() => / match$/.test(q('#raCount').innerText));
  return [...out, q('#ra_county').value + ' ' + q('#ra_party').value, q('#raCount').innerText];
})(%s)"""

# the view for recordings (?privacy=1): what of a person's name can still be read in a part of the page
BARE = r"""window.__bare = (at, name = /\b(?:pat|example)\b/i) => {
  const w = document.createTreeWalker(at, NodeFilter.SHOW_TEXT), bare = []; let n, hid = 0;
  const note = (t, blurred) => { if (name.test(t || '')) blurred ? hid++ : bare.push(t.trim().slice(0, 60)); };
  while ((n = w.nextNode())) note(n.data, n.parentElement.closest('.pv'));
  at.querySelectorAll('*').forEach(e => ['title', 'alt', 'aria-label', 'placeholder'].forEach(k =>
    note(e.getAttribute(k), false)));
  at.querySelectorAll('input').forEach(e => note(e.value, getComputedStyle(e).color === 'rgba(0, 0, 0, 0)'));
  return [hid, bare]; };
// (the made-up papers name nobody among an instrument's lines to look at, nor in what the analysis flags)
(real => { api = async (...x) => { const a = await real(...x), said = 'sold by PAT EXAMPLE';
  if (a && a.read && a.read.needs_look) a.read.needs_look.push({what: 'SAMPLE', text: said});
  if (a && a.flags) a.flags.push({title: 'SAMPLE', severity: 'note', detail: said});
  return a; }; })(api); true"""
# the desk's own search for a person, saved: what is said of it, its line in the list, and the boxes
ASKED = r"""(async () => {
  const el = x => document.querySelector(x), idle = () => new Promise(r => setTimeout(r, 60)), real = api;
  const p = {county: 'Midland', grantor: 'PAT EXAMPLE', term: 'LEE SPECIMEN', text: 'right of way Lee Specimen'};
  const put = () => Object.entries(p).forEach(([k, v]) => { el('#ra_' + k).value = v; }), kept = [];
  api = async (at, o) => { if (o && o.body) kept.push(o.body);
    return at !== '/api/records/searches' ? {} : o && o.body ? o.body
      : {searches: kept.map(b => ({...b, created: 1}))}; };
  try {
    put(); el('#raList').innerHTML = el('#toast').textContent = ''; el('#raSave').click();
    for (let i = 0; i < 50 && !el('#raList .row'); i++) await idle(); document.activeElement.blur();
    const clear = k => getComputedStyle(el('#ra_' + k)).color === 'rgba(0, 0, 0, 0)';
    return [kept[0].name, el('#toast').textContent, __bare(el('#raList'), /pat|example|lee|specimen/i),
      ['grantor', 'grantee', 'party', 'term', 'text', 'county'].map(clear),
      [...el('#raList').querySelectorAll('.pv')].some(x => /right|way/i.test(x.textContent))];
  } finally { api = real; }
})()"""
# answers of the desk and of a delivered archive that name a person wherever a page prints a text, and the pages drawn
# from them: what can still be read on each, and how its scans are covered, whole or by the line
NAMED = r"""(async () => {
  const view = document.querySelector('#view'), real = api, C = 'Martin';
  const who = 'PAT EXAMPLE', say = `sold by ${who} on that day`, lease = 'EXAMPLE, PAT', at = 'v#p1';
  const people = {index_id: 'IB-1', grantors: [who], grantees: ['DEMO BANK']}, line = t => [10, 10, 60, 8, 90, t];
  const pg = {page_id: at, path: 'v.pdf', pos: 1, series: 'Deeds', status: 'transcribed', ocr_w: 100, ocr_h: 100,
    lines: [line('WARRANTY DEED'), line(say)], text: say};
  const check = {by: 'a reader', at: '2026-01-02', note: say,
    items: [{what: 'Grantor', as_on_scan: who, note: say, status: 'read again', machine: who, page_id: at,
      lines: [1]}]};
  const found = {title: `A deed of ${who}`, quote: say, why: say, page_id: at, lines: [1]};
  const cite = {as_written: 'Volume 1, Page 2', status: 'resolved'};
  const alone = {doc_id: 'd', kind: 'instrument', series: 'Deeds', path: 'v.pdf', title: 'DEED', first_page: at,
    last_page: at, page_info: [pg], text: say, clauses: [{type: 'habendum', text: say, lines: []}]};
  // (a title is cut behind its last word for an instrument: the name stands ahead of it)
  const doc = {...alone, title: `${who} WARRANTY DEED`, index: [people], snip: `by [${who}] on`, link: 'candidate',
    fields: [{key: 'party_grantor', value: who, lines: [], ocr_conf: 90}],
    neighbours: [{doc_id: 'e', title: `RELEASE OF ${who}`}], possible_unindexed_starts: [{text: say, page_id: at}],
    cites: [{...cite, to_doc: 'e', to_title: `${who} TO DEMO BANK, DEED`}],
    cited_by: [{...cite, from_doc: 'e', from_title: `${who} DEED`}],
    states: [{type: 'royalty', text: say, page_id: at}],
    research: [{apn: '1', title: 'Section 1', check, findings: [found]}]};
  const well = {api10: '4200000001', on_tract: true, operator: 'DEMO PETROLEUM CORP.', lease, well_no: '1',
    fields: [], p16: {wells_carried: [{api: '1', lease, well_no: '2'}]}, status: 'active'};
  const pack = {id: 's', summary: {}, gaps: [{kind: 'page', detail: say}], findings: [found],
    scope: {title: 'Section 1', research_start: say, apns: [], collections: [], survey: {}},
    rows: [{lane: 'Deeds', portion: 'all', ...people, title: `${who} DEED`, type: 'Deed', located: {}}],
    rrc: {retrieved: '2026-01-02', wells_on_tract: 1, laterals_under: 0, note: '', wells: [well]}};
  const answers = [[/\/search/, {docs: [doc], other_pages: [{...pg, status: 'partial', snip: say}], coverage: {}}],
    [/\/coverage/, {}], [/\/doc\/alone/, alone],
    [/\/reviews/, {reviews: [{target: 'field:0', verdict: 'wrong', corrected: who, by_email: 'a@b'}]}],
    [/\/doc\/turned/, {...doc, page_info: [{...pg, rotated: 90}]}],
    [/\/doc\/dark/, {...doc, page_info: [{...pg, lines: [], text: ''}]}], [/\/doc\//, doc],
    [/\/review/, {counts: {k: 1}, items: [{kind: 'k', doc_id: 'd', title: `DEED OF ${who}`, detail: say}]}],
    [/\/page\/index/, {...pg, index_entries: [{line: 1, ...people, legal_raw: 'Section 1', type: 'Deed', check}]}],
    [/\/page\/unread/, {...pg, lines: [], text: '', status: 'handwriting_unreadable'}], [/\/page\//, pg],
    [/\/dossier\//, pack], [/\/wells/, {wells: [well], zones: [], counts: {}, radius_mi: 2, basis: '', source: ''}],
    [/records\/well/, {api10: '1', well}]];
  const put = html => { view.innerHTML = html; }, h = {dossier: {id: 's'}, county: C};
  const pages = {
    'an archive’s search': () => recArchive(C), 'its review list': () => recArchive(C, 'review'),
    'an instrument': () => recArchive(C, 'doc', 'd'), 'one read turned': () => recArchive(C, 'doc', 'turned'),
    'one not read': () => recArchive(C, 'doc', 'dark'), 'one that names nobody': () => recArchive(C, 'doc', 'alone'),
    'a page': () => recArchive(C, 'page', 'p'), 'an index page': () => recArchive(C, 'page', 'index'),
    'a page not read': () => recArchive(C, 'page', 'unread'),
    'a tract’s papers': () => put(archTractCard(C, {docs: [doc], note: ''})),
    'a tract’s history': () => put(archHistory(C, {note: '', lanes: {Deeds: [doc]}})),
    'probate and court': () => put(recSideRecords({probate: [{name: who, match_why: say}],
      court: [{plaintiff: who, defendant: 'DEMO BANK', match_why: say}]})),
    'the desk’s own form': () => { REC.last = {party: who}; return recHome('party'); },
    'a research package': () => recResearch(h, C, '1', view), 'the wells': () => recZones(h, C, '1', view),
    'a well': () => recApiLookup('1', view)};
  const kept = store.get('arch.last', {}), last = REC.last, out = {}, ask = window.prompt, offered = [];
  store.set('arch.last', {series: 'Deeds', kind: 'deed', q: who, field: `party_grantor:${who}`});
  window.prompt = (m, v) => { offered.push(v); return null; };         // (a reader's correction, begun on each value)
  api = async at => (answers.find(([x]) => x.test(at)) || [0, {}])[1];
  try {
    for (const [name, draw] of Object.entries(pages)) {
      view.innerHTML = '<div id="arCov"></div>'; await draw();
      const scans = [...view.querySelectorAll('.rec-page')].map(x => [...x.querySelectorAll('.pvbox')]
        .map(b => b.style.width === '100%' ? 'whole' : 'a line').join());
      await new Promise(r => setTimeout(r, 60));                     // (a scan that will not load gives way to a note)
      view.querySelectorAll('.arChk [data-k="wrong"]').forEach(x => x.click());
      const [hid, bare] = __bare(view);
      out[name] = [hid, bare.concat(offered.splice(0).filter(x => /example/i.test(x))), scans]; }
  } finally { api = real; window.prompt = ask; REC.last = last; store.set('arch.last', kept); }
  return out;
})()"""


# a delivered archive's search and its review list, each as long as the page asks for, with some left out between
CUT = r"""(async () => {
  const q = s => document.querySelector(s), said = s => [...document.querySelectorAll(s)].map(x => x.innerText);
  const page = {doc_id: 'd', path: 'v', series: 's', page_id: 'v#p1', kind: 'k'}, full = n => Array(n).fill(page);
  const real = api; let docs = 50;
  api = async at => at.includes('/review') ? {counts: {k: 300}, items: full(200), not_shown: {items: 7}}
    : at.includes('/search') ? {docs: full(docs), other_pages: full(25), coverage: {},
                                not_shown: {docs: 9, other_pages: 2}} : {};
  try {
    await recArchiveReview('Martin'); const out = [said('#view .recHid').concat(said('#view p.small'))];
    await recArchive('Martin');
    for (docs of [50, 3]) {
      q('#arOut').innerHTML = ''; q('#arForm').requestSubmit();
      for (let i = 0; i < 50 && !q('#arOut .up'); i++) await new Promise(r => setTimeout(r, 100));
      out.push(said('#arOut .recHid')); }
    return out;
  } finally { api = real; }
})()"""


def wrong(lines: list[str], dev: bool, told: list[str] = []) -> list[str]:
    """The lines a page or a file of the mode should not hold, each after the word that is wrong in it. What a tract's
    own lines say (`told`, as Room.lines reads them) is taken out before a line is called wrong."""
    out = []
    for x in lines:
        if _wrong(x, dev):
            x = " ".join(x.split())
            for t in told:
                x = x.replace(t, " ")
            out += [bad] if (bad := _wrong(x, dev)) else []
    return out


def _index() -> str:
    """The suite's two tracts, a smaller one nine miles west of them, and the records desk's made-up tract."""
    import instruments, pyarrow, pyarrow.parquet as pq
    old = os.environ["ACRE_INDEX"]; new = old + "-present"
    if os.path.exists(new):
        return new
    shutil.copytree(old, new); path = os.path.join(new, f"{COUNTY}.parquet"); held = pq.read_table(path)
    def like(values: dict):
        t = held.slice(0, 1)
        for name, value in values.items():
            n = t.schema.get_field_index(name)
            t = t.set_column(n, name, pyarrow.array([value], t.schema.field(n).type))
        return t
    far = like({"apn": FAR, "location.lon": -97.60, "parcel.gross_acres": 60.0})
    pq.write_table(pyarrow.concat_tables([held, far]), path)
    county, apn = instruments.sample_tract()
    pq.write_table(like({"county": county, "parcel.county": county, "apn": apn}),
                   os.path.join(new, f"{county}.parquet"))
    with open(os.path.join(new, ".meta.json"), encoding="utf-8") as fh:
        meta = json.load(fh)
    meta["counties"][COUNTY]["rows"] += 1; meta["counties"][county] = {"rows": 1, "bytes": 1, "indexed": "test"}
    with open(os.path.join(new, ".meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh)
    return new


def _scans() -> str:
    """The records desk's sample pages, drawn once for every room: a portal takes six seconds of a processor for them,
    and longer beside another one, while the page that asked for them waits."""
    import instruments, records_sample
    folder = os.environ["ACRE_INDEX"] + "-scans"
    if not os.path.exists(folder):
        with mock.patch.object(instruments, "PAGES", folder):
            for one in records_sample.SET:
                instruments.render_sample(one["id"])
    return folder


class Broken(RuntimeError):
    """The pages come to no end: it is the app that is broken, and the room is left."""


class Room:
    """One mode's portal, its store read beside it, and a browser signed in to it."""
    def __init__(self, mode: str, stage, check):
        self.mode, self.check, self.dev = mode, check, mode == "developer"
        own = os.path.join(os.path.dirname(os.environ["ACRE_INDEX"]), mode); os.makedirs(own, exist_ok=True)
        stores = {"PORTAL_DB": "portal.sqlite", "REPORTS": "reports", "AERIALS": "aerials", "OUTLINES": "outlines",
                  "REQUEST_FILES": "requests", "GEOMETRY": "geometry", "CHANGES": "changes", "DOCS": "docs",
                  "RECORDS": "records"}
        env = {"ACRE_PRESENTATION": mode, "ACRE_INDEX": _index(),
               **{"ACRE_" + key: os.path.join(own, name) for key, name in stores.items()}}
        shutil.copytree(_scans(), os.path.join(env["ACRE_RECORDS"], "pages"))
        self.db = env["ACRE_PORTAL_DB"]; self.st = stage(env, ["-c", SERVE]); self.api = self.st.api.call
        self.ids: dict = {}; self.told: list[str] = []; self.stuck = 0

    def held(self, cond, msg: str) -> None:
        self.check(cond, f"{self.mode}: {msg}")

    def rows(self, sql: str, *args) -> list[dict]:
        con = sqlite3.connect(self.db, timeout=30); con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(sql, args).fetchall()]
        finally:
            con.close()

    def put(self, table: str, **row) -> None:
        """A row as another part of the platform writes it (the monitor, a memo of another day)."""
        con = sqlite3.connect(self.db, timeout=30)
        con.execute(f"insert into {table} ({', '.join(row)}) values ({', '.join('?' * len(row))})", tuple(row.values()))
        con.commit(); con.close()

    def typed(self) -> dict:
        """Every text a person typed, as it stands on file."""
        cols = {"requests": "authority recipient question body response responded_by result_json",
                "research": "answer source authority", "offers": "note contingencies_json",
                "contacts": "org phone address notes", "projects": "description criteria_text", "tasks": "title",
                "sites": "stage_reason", "site_events": "text", "records_notes": "note"}
        # (an emptied box and an absent text are one: what stood on file as nothing may stand there as an empty text)
        return {(t, r["row_no"], k): r[k] or "" for t, ks in cols.items()
                for r in self.rows(f"select rowid as row_no, * from {t}") for k in ks.split() if k in r}

    def lost(self, before: dict) -> str:
        """The texts that no longer stand as they did, by table, row and column, with their lengths ("" when none)."""
        now = self.typed()
        return "; ".join(f"{t} {n} {k}: {len(v)} → {len(now.get((t, n, k), ''))} characters"
                         for (t, n, k), v in before.items() if now.get((t, n, k)) != v)

    def refused(self, method: str, path: str, body: dict | None = None) -> tuple[int, str]:
        """How the portal answers a call it does not serve: the status, and the reason given."""
        try:
            self.api(method, path, body); return 200, ""
        except urllib.error.HTTPError as e:
            try:
                return e.code, str(json.loads(e.read() or b"{}").get("detail"))
            except ValueError:
                return e.code, "no reason given"

    def text(self, path: str, body: dict | None = None) -> str:
        """A file as it is downloaded, a POST where it is asked for with a body."""
        ask = urllib.request.Request(self.st.base + path, headers={"content-type": "application/json"},
                                     data=json.dumps(body).encode() if body is not None else None)
        with self.st.api.opener.open(ask, timeout=120) as r:
            return r.read().decode("utf-8")

    def picture(self, path: str) -> tuple[int, str]:
        """How a picture is answered: the status, and what was sent."""
        try:
            with self.st.api.opener.open(self.st.base + path, timeout=60) as r:
                return r.status, r.headers.get_content_type()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get_content_type()

    def look(self, page: str) -> dict:
        """A page opened and read: its lines, and what went wrong in it. After three in a row that came to no end no
        more are opened, since each would take its 25 seconds to say so."""
        if self.stuck > 2:
            raise Broken("the last three pages came to no end, so no more are opened")
        r = self.st.ev(f"__look({json.dumps(page)})")
        r = r if isinstance(r, dict) and "lines" in r else {"lines": [], "still": 1, "bad": f"not read ({r})"}
        self.stuck = 0 if r["still"] and r["lines"] else self.stuck + 1
        return r

    # ------------------------------------------------------------------------------------------------ the workspace --

    def seed(self) -> None:
        """A workspace with something in every place that a page reads, some of it what the mode leaves out."""
        import verify
        api, ids = self.api, self.ids
        api("POST", "/api/login", {"email": "demo@acreai.com", "password": "portal-test-pw"})
        ids["pid"] = api("POST", "/api/projects", {"name": "Smoke tracts", "description": "Tracts near the river",
                                                   "criteria_text": ASK})["id"]
        ids["p2"] = api("POST", "/api/projects", {"name": "Second list", "description": "Tier 1 land for a 10 MW load",
                                                  "criteria_text": "readiness above 70, likely go"})["id"]
        rows = {"text": f"{COUNTY},{APN}\n{COUNTY},FLOOD-1\n"}
        ids["sid"], ids["away"] = api("POST", f"/api/projects/{ids['pid']}/import", rows)["ids"]
        for d in ({"stage": "contacted", "reason": "spoke with the office"}, {"note": "the road is paved"},
                  {"note": "Tier 1 on our own list"}):
            api("PATCH", f"/api/sites/{ids['sid']}", d)
        api("PATCH", f"/api/sites/{ids['away']}", {"stage": "rejected", "reason": REASON})
        for name, text, more in (("Big tracts", ASK, {}), ("Best of the county", HIDDEN_ASK, {}),
                                 ("Near the road", ASK_NEAR, {"area": AREA})):
            ids["near"] = api("POST", "/api/searches", {"name": name, "text": text, "monitor": 1,
                                                        "project_id": ids["pid"], **more})["id"]
            api("POST", f"/api/searches/{ids['near']}/run", {})
        api("GET", "/api/present/region")                    # draws the region's counties, before the map is opened
        api("POST", SITE + "/investigate", {})
        have = {r["kind"] for r in self.rows("select kind from requests")}
        for kind in verify.KINDS:
            if kind not in have:
                api("POST", SITE + "/requests", {"kind": kind})
        ids["rid"] = self.rows("select id from requests where kind='sewer'")[0]["id"]
        api("PATCH", f"/api/requests/{ids['rid']}", {"status": "requested"})
        api("PATCH", f"/api/requests/{ids['rid']}", {"status": "received", "response": ANSWER,
                                                     "responded_by": "the office",
                                                     "result": {"note": "a gas pipeline crosses the route"}})
        ids["qid"] = next(q["research_id"] for q in api("GET", SITE + "/research")["plan"] if q.get("research_id")
                          and not q.get("request_kind") and q["status"] == "unknown")
        api("PATCH", f"/api/research/{ids['qid']}", {"status": "received", "answer": ANSWER,
                                                     "source": "the office, about the gas pipeline"})
        ids["oid"] = api("POST", SITE + "/offers", {"kind": "loi", "price": DRAFT, "note": OFFER_NOTE})["id"]
        # a letter that went out, the counter to it, and our reply, which was accepted
        def offer(**d) -> int:
            return api("POST", SITE + "/offers", d)["id"]
        first = offer(kind="loi", price=LOI, earnest=EARNEST, option_fee=OPTION)
        api("PATCH", f"/api/offers/{first}", {"status": "sent"})
        theirs = offer(kind="counter", price=COUNTER, parent_id=first)
        reply = offer(kind="counter", direction="out", price=REPLY, parent_id=theirs)
        for state in ("sent", "accepted"):
            api("PATCH", f"/api/offers/{reply}", {"status": state})
        for d in ({"kind": "asking", "price": 2400000, "source": "our own list, Tier 1", "licence": "Tier 1 list only"},
                  {"kind": "comp", "price": 2000000, "acres": 400, "date": "2026-05-01", "source": "a broker's sheet"}):
            api("POST", SITE + "/market", d)
        ids["cid"] = api("POST", SITE + "/contacts", {"role": "other", "name": "The office", "org": "Records office",
                                                      "notes": CONTACT_NOTE})["id"]
        api("POST", SITE + "/tasks", {"title": "Order the survey", "due_at": "2020-01-01", "kind": "survey"})
        ids["tid"] = api("POST", SITE + "/tasks", {"title": "Ask why the readiness score fell below Tier 1",
                                                   "due_at": "2030-01-01", "kind": "custom"})["id"]
        ids["memo"] = api("POST", "/api/reports", {"county": COUNTY, "apn": APN, "site_id": ids["sid"],
                                                   "project_id": ids["pid"]})["token"]
        at = time.time() - 60; place = json.dumps({"county": COUNTY, "apn": APN})
        for kind, text in (("list_entered", f"{COUNTY} {APN} now meets “Big tracts”: 423 acres"),
                           ("new_tier1", f"{COUNTY} {APN} entered Tier 1 of Big tracts"),
                           ("left_tier1", f"{COUNTY} FLOOD-1 left Tier 1 of Big tracts"),
                           ("site_changed", f"{COUNTY} {APN} moved 61 → 72 (INVESTIGATE → LIKELY GO)"),
                           ("deadline", f"{COUNTY} {APN}: title commitment due 2030-01-01"),
                           ("diligence", f"{COUNTY} {APN}: the survey carries a blocking finding"),
                           ("rules", f"{COUNTY} County: the subdivision rules were read"),
                           ("watched", f"{COUNTY} {APN}: a note from the office: Tier 1 on our own list")):
            self.put("alerts", workspace_id=1, site_id=ids["sid"], at=at, kind=kind, text=text, data_json=place, read=0)
        # a re-scoring in a site's history, a webhook that takes a scoring event, and memos that nobody opens here: one
        # of the oilfield's presentation, and more written with the scores than the page lists, each newer than any
        # that this walk writes
        self.put("site_events", site_id=ids["sid"], user_id=1, at=at, kind="rescored",
                 text="readiness 61 → 72, INVESTIGATE → LIKELY GO after the survey")
        self.put("webhooks", workspace_id=1, url="http://127.0.0.1:9/hook", secret="made-up",
                 kinds_json=json.dumps(["new_tier1", "list_entered"]), active=0)
        # a search whose list was cut at its limit, last run a month ago, and a pass of a monitor that was started
        # without the presentation
        self.put("saved_searches", workspace_id=1, name="All of the state", text="50 acres or more", monitor=1,
                 created=at, list_run=at - 40 * 86400, list_keys_json="[]", project_id=ids["pid"],
                 list_counts_json=json.dumps({"analysed": 20000, "matched": 12000, "listed": 10000,
                                              "cut_in": "Dallas"}))
        self.put("activity", workspace_id=0, at=at, text='monitor: {"presentation": null, "seconds": 1}')
        for n in range(SCORED + 1):
            self.put("reports", workspace_id=1, site_id=ids["sid"], project_id=ids["pid"], county=COUNTY, apn=APN,
                     token=f"memo-{n}", created_by=1, created=at + (86400 if n else 0), path="/nowhere.html",
                     kind="site", title=f"{COUNTY} {APN} — {'LIKELY GO 71/100' if n else 'oilfield fact memo'}")

    # ---------------------------------------------------------------------------------------------------- the pages --

    def lines(self) -> None:
        """The tracts' lines on the public records, the records desk's sample among them: none on a subject that the
        mode leaves out. The rest are told in their sources' own words, and so are the rows of the evidence register and
        of the water desk that restate them."""
        import instruments, present, sitelines, waterdesk
        out = present._LINES_OUT | (present.OILGAS_KEYS if self.dev else set()); keys, own = set(), set()
        for county, apn in ((COUNTY, APN), (COUNTY, "FLOOD-1"), instruments.sample_tract()):
            s = self.api("GET", f"/api/site/{county}/{urllib.parse.quote(apn)}")
            for told in (s["lines"], *(x["lines"] for x in s["sections"].values())):
                keys |= set(told); own |= set(told.values())
            rows = [f for f in s["evidence"] if f["key"] in sitelines.LINES]; keys |= {f["key"] for f in rows}
            own |= {t for f in rows for t in f.values() if isinstance(t, str) and len(t) > 12}
            own |= {f["claim"][:170] + "…" for f in rows}    # as the register heads the row on the page
            own |= {i["head"] for g in waterdesk.availability(s["lines"], {})["groups"] for i in g["items"]}
        self.told = sorted({" ".join(x.split()) for x in own}, key=len, reverse=True)
        self.held(len(keys) > 40 and not keys & out,
                  f"a tract tells {len(keys)} lines, none on a subject that is left out ({sorted(keys & out)})")

    def pages(self) -> None:
        import instruments
        st, quote = self.st, urllib.parse.quote; self.lines()
        county, apn = instruments.sample_tract(); tract = f"{county}/{quote(apn)}"
        st.ev(f"window.__bid = new RegExp({json.dumps(BID.pattern)}); true"); st.ev(LOOK)
        rail = st.ev("[...document.querySelectorAll('#rail a[data-nav]')].filter(a => !a.hidden)"
                     ".map(a => a.getAttribute('href'))")
        self.held(isinstance(rail, list) and len(rail) >= 15, f"the rail lists its pages ({rail})")
        two = json.dumps([{"county": COUNTY, "apn": APN}, {"county": COUNTY, "apn": "FLOOD-1"}])
        st.ev(f"store.set('compare', {two}); REC.sample[{json.dumps(county + '|' + apn)}] = true; "
              "store.set('rec.sample', REC.sample); true")
        first, second, site, asked = (f"#/project/{self.ids['pid']}", f"#/project/{self.ids['p2']}",
                                      f"#/site/{COUNTY}/{APN}", "#/search/" + quote(ASK))
        desk, paper = f"#/records/tract/{tract}", f"#/records/doc/{tract}"
        more = [first, second, asked, site, f"#/site/{COUNTY}/FLOOD-1", "#/compare", "#/nowhere",
                "#/locate/" + quote("31.05, -97.45"), "#/digest/30", "#/alerts/all/unread",
                *("#/records/" + p for p in ("abstract", "parcel", "party", "instrument", "advanced")),
                desk, desk + "/water", desk + "/documents", desk + "/runsheet",
                *([] if self.dev else [desk + "/analysis"]), *(f"{paper}/{i}" for i in ("S01", "S02", "S13"))]
        made = time.localtime(self.rows(f"select added from sites where project_id={self.ids['pid']}")[0]["added"])
        wants = {"#/nowhere": "What land are you looking for?",
                 "#/projects": "Smoke tracts", "#/settings": "API keys", "#/sites": APN,
                 "#/searches": ("Big tracts", "cut in Dallas County", "ran without the presentation"),
                 "#/tasks": "Order the survey", "#/alerts": "now meets", "#/reports": "property fact memo",
                 "#/digest": APN, "#/data": ("Monitoring", "ran without the presentation"), "#/team": "Signed in",
                 first: (APN, f"{time.strftime('%b', made)} {made.tm_mday}, {made.tm_year}"), second: "Second list",
                 "#/compare": "no ranking", site: "Verification" if self.dev else "Oilfield lens", asked: APN,
                 f"#/site/{COUNTY}/FLOOD-1": "Verification", desk + "/runsheet": "Warranty deed",
                 desk + "/documents": "Release of lien", paper + "/S01": "Warranty deed",
                 paper + "/S02": "not part of this presentation" if self.dev else "Oil and gas lease"}
        for page in [*rail, *more]:
            r = self.look(page); lines, want, what = r["lines"], wants.get(page, ""), ""
            want = (want,) if isinstance(want, str) else want
            if r["bad"]:
                what = "the page fails: " + r["bad"]
            elif r["errs"]:
                what = "script errors: " + "; ".join(r["errs"])
            elif not r["still"]:
                what = "it does not finish"
            elif bad := wrong(lines, self.dev, self.told):
                what = "it says " + " | ".join(bad[:4])
            elif lost := [w for w in want if not any(w.lower() in x.lower() for x in lines)]:
                what = f"it does not say “{'”, “'.join(lost)}”"
            self.held(not what, f"{page} opens and says only what the mode shows ({len(lines)} lines"
                                f"{what and '; ' + what})")
        if self.dev:                                      # (the oilfield mode shows no lot arithmetic)
            st.ev(COUNTED); told = ["\n".join(self.look(p)["lines"]) for p in (site, "#/compare")]; st.ev("__real()")
            here = [x for t in told for x in t.split("\n") if "beside the lake" in x or "asks more" in x]
            self.held("wells beside the lake — minimum lot 1.5 ac net of floodplain; lots no more than the acreage "
                      "÷ 2" in told[0] and "The district asks more." in told[0]
                      and "wells beside the lake, 1.5 ac minimum: 2.5 ac 7 · 10 ac 3" in told[1],
                      f"a lot rule is told with its half acres, its measure and what it says besides ({here})")
        # what is wider than the window can be reached inside its own table; the page itself does not slide
        wide = []
        for width, seen in ((1024, ["#/searches", site]), (390, ["#/searches", "#/reports", "#/settings", "#/team",
                                                                 "#/data", site, desk + "/runsheet"])):
            narrow = st.size(width)
            for page in seen:
                self.look(page); got = st.ev("[document.documentElement.scrollWidth, innerWidth]")
                if not narrow or not isinstance(got, list) or got[0] > got[1]:
                    wide.append([page, width, got])
        self.look("#/searches"); st.size(1024); got = st.ev("(t => t.scrollWidth - t.clientWidth)(document."
                                                            "querySelector('#view .tbl'))")
        self.held(not wide and st.size(1280), f"no page slides sideways on a small screen or a telephone ({wide})")
        self.held(got == 0, f"and the buttons of a saved search are in sight on a small one ({got} pixels past it)")
        bids = st.ev("__bids")
        self.held(bids == [], f"nothing that a page reads tells what was bid for the tract ({bids})")
        st.ev("document.querySelector('#topQ').placeholder = ''; document.body.className = ''; true")
        self.look("#/tasks"); got = st.ev("[document.querySelector('#topQ').placeholder, document.body.className]")
        self.held(str(got[0]).startswith("Describe the land: e.g. ") and got[1] == "present",
                  f"a page that the mode does not draw anew has its search box's hint all the same ({got})")

    def outlined(self) -> None:
        """The rows that measure from the tract's own line, drawn again once its outline has come, and no row that the
        mode leaves out with them (2026-12-30)."""
        from smoke_portal import OUTLINED, ROWS
        site = f"#/site/{COUNTY}/{APN}"; self.look(site); was = self.st.ev(ROWS); self.st.ev(OUTLINED)
        self.look("#/home"); self.look(site); now = self.st.ev(ROWS); self.st.ev("__real()")
        want = {"property_line": "measured from the outline", "property_line_wells": "the wells likewise"}
        if self.dev:
            want.pop("property_line_wells")
        self.held([set(x) for x in now] == [set(x) for x in was] and min(map(len, was)) > 40
                  and [{k: v for k, v in b.items() if v != a[k]} for a, b in zip(was, now)] == [want, want],
                  f"the row at the property line is drawn again once the tract's outline has come, in the evidence "
                  f"register too, and nothing that the mode leaves out ({sorted(want)}, of {[len(x) for x in was]})")

    def area(self) -> None:
        """A search saved with a map area: Run, Open and the export keep to it, until the page's chip is pressed."""
        st, i = self.st, self.ids["near"]; press = "document.querySelector({}).click(); true".format
        rows = "[...document.querySelectorAll('#factRows tr.click')].map(r => r.dataset.a)"
        chip = "!!document.querySelector('#areaClear')"; at = "location.hash.startsWith('#/search/')"
        named = "document.querySelector('#view').innerText.includes('within 3 miles of the point on the map')"
        for what, button in (("Run", ".run"), ("Open", ".ssOpen")):
            self.look("#/searches"); st.ev(press(json.dumps(f"{button}[data-id='{i}']")))
            ok = st.until(f"{at} && {chip} && {named} && {rows}.join() === '{APN}'", 30)
            self.held(ok, f"{what} of a search saved with a map area lists the tract inside it and names the area "
                          f"({st.ev(rows)})")
        sent = st.ev("(() => { const d = download; let b; download = (p, x) => { b = x; };"
                     " document.querySelector('#exp').click(); download = d; return b; })()")
        file = self.text("/api/export", sent); got = {a for a in (APN, FAR) if a in file}
        self.held(sent.get("area") == AREA and got == {APN}, f"so does the list's export ({sent.get('area')}, {got})")
        st.ev(press("'#areaClear'")); ok = st.until(f"!{chip} && {rows}.join() === '{APN},{FAR}'", 30)
        self.held(ok and st.ev(f"!{named}"), f"and without the area both tracts are listed ({st.ev(rows)})")
        # the counts of the page before come after those of the page drawn again; the list, after the reader went on
        counted = "(document.querySelector('#whereOut td.n') || {}).textContent"
        self.look("#/searches"); st.slow("/api/search/counties"); st.ev(press(json.dumps(f".run[data-id='{i}']")))
        ok = st.until(f"{at} && {chip}", 30); st.ev(press("'#areaClear'"))
        ok = ok and st.until(f"!{chip} && {counted} === '2'", 30); got = st.late(counted)
        self.held(ok and got == "2", f"where they are is told of the list shown, not of the one before ({got})")
        # a page that its own button draws again and that is not answered; and an address that sends the reader on
        self.look("#/searches"); st.ev(press(json.dumps(f".run[data-id='{i}']"))); ok = st.until(f"{at} && {chip}", 30)
        st.ev("(() => { const ask = api; api = async (p, o) => { if (p !== '/api/search') return ask(p, o); api = ask; "
              "throw new Error('no answer'); }; document.querySelector('#areaClear').click(); })(); true")
        ok = ok and st.until("(document.querySelector('#view > .card.bad') || {}).innerText === 'no answer'", 20)
        said = st.ev("document.querySelector('#view').innerText.slice(0, 90)")
        self.held(ok, f"the page drawn again without its area says why it was not ({said})")
        self.look("#/reports"); st.ev("location.hash = '#/search/' + encodeURIComponent('31.05, -97.45'); true")
        ok = st.until("location.hash.startsWith('#/locate/')", 20); st.ev("history.back(); true")
        ok = ok and st.until("location.hash === '#/reports'", 20)
        self.held(ok, "a place typed as a search is looked for as one, and Back leads past the address that sent the "
                      f"reader on ({st.ev('location.hash')})")
        # a run whose list was cut at its limit, for which the made-up index is too small
        self.look("#/searches"); said = st.ev(
            "(async () => { const was = api; api = async () => { api = was; return {matched: 12000, rows: [], "
            "profile: {}, since: {first: false, entered: [], left: [], cut_in: 'Dallas'}}; }; "
            "document.querySelector('.run').click(); await new Promise(r => setTimeout(r, 100)); "
            "return document.querySelector('#toast').textContent; })()")
        self.held("12,000 meet it" in str(said) and "in the counties before Dallas" in str(said),
                  f"a run whose list was cut says how far it was compared ({said})")
        said = self.look("#/search/" + urllib.parse.quote(ASK_LINE))["lines"]; said = said[:said.index("The tracts")]
        want = ([f"1 condition {NOT_SHOWN}", f"not read: 2 parts {NOT_SHOWN}"] if self.dev
                else ["pipeline within 5 mi", "not read: mineral rights, gas"])
        self.held(all(any(w in x for x in said) for w in want),
                  f"a search says of each of its conditions that it was applied, shown or not ({said[:12]})")
        st.slow("/api/search"); st.ev(f"location.hash = '#/search/' + encodeURIComponent({json.dumps(ASK)}); true")
        st.ev("new Promise(r => setTimeout(r, 300)).then(() => { location.hash = '#/reports'; return true; })")
        got = st.late("document.querySelector('#view h1').textContent")
        self.held(got == "Reports", f"nor does a list that comes late take the page opened since ({got})")

    # ------------------------------------------------------------------------------- what a person typed is kept --

    def forms(self) -> None:
        st = self.st; before = self.typed(); site = f"__look('#/site/{COUNTY}/{APN}')"; st.ev(site)
        n = st.ev(LETTERS); drafts = len(self.rows("select id from requests where status='draft'"))
        self.held(isinstance(n, list) and n[0] == n[1] == n[2] and n[0] >= drafts - 1,
                  f"each letter's form opens with its letter whole and saves ({n} of {drafts} drafts)")
        gone = self.lost(before)
        self.held(not gone, f"a letter saved with nothing typed is on file as it was{gone and ': ' + gone}")
        said = st.ev(FORM % {"open": "q('#verifyCard .vresp')", "save": "#vrec"}); gone = self.lost(before)
        self.held(re.match(r"saved, [1-9]", str(said)) and not gone,
                  f"so is a response, whose form says that it is kept whole ({said}{gone and '; ' + gone})")
        said = [st.ev(ANOTHER % mode) for mode in ("oilfield" if self.dev else "developer", "")]
        gone = self.lost(before)
        self.held(said == [[True, True]] * 2 and not gone,
                  "a page that was opened in another mode, or in none, saves nothing, says so and keeps the form open "
                  f"({said}{gone and '; ' + gone})")
        st.ev("__look('#/home')"); st.ev(site)
        said = st.ev(FORM % {"open": f"q('#researchCard .rans[data-id=\"{self.ids['qid']}\"]')", "save": "#rsave"})
        gone = self.lost(before)
        self.held(re.match(r"saved, [1-9]", str(said)) and not gone,
                  f"so are an answer and its source ({said}{gone and '; ' + gone})")
        # a colleague files something else while the form stands open
        newer = {"answer": "the city's, by their letter of May", "source": "the city's clerk"}
        path = f"/api/research/{self.ids['qid']}"; st.ev("__look('#/home')"); st.ev(site)
        def meanwhile(button: str, save: str, **d) -> object:
            """What the page says where a colleague's `d` is filed between the opening of a form and its saving."""
            return st.ev(NEWER % {"open": f"q('{button}')", "save": save.rstrip("+"), "path": path,
                                  "newer": json.dumps(d), "tick": "true" if save.endswith("+") else "false"})
        answer = f"#researchCard .rans[data-id=\"{self.ids['qid']}\"]"; said = meanwhile(answer, "#rsave", **newer)
        got = self.rows("select answer, source from research where id=?", self.ids["qid"])[0]
        self.held(said == 200 and got == newer, f"what a colleague filed meanwhile is not taken back by it ({got})")
        st.ev("__look('#/home')"); st.ev(site); newer["answer"] = "no, by their letter of June"
        said = meanwhile(answer, "#rsave+", **newer)
        got = self.rows("select answer, source, status from research where id=?", self.ids["qid"])[0]
        self.held("nothing was saved" in str(said) and got == {**newer, "status": "received"},
                  f"nor is it verified by who has not read it ({said}; {got})")
        st.ev("closeDrawer(); true")
        self.api("PATCH", path, {"answer": ANSWER, "source": "the office, about the gas pipeline"})
        newer = {"response": "They will serve it from May.", "responded_by": "the manager",
                 "result": {"note": "by the north road"}}
        path = f"/api/requests/{self.ids['rid']}"; st.ev("__look('#/home')"); st.ev(site)
        reply = f"#verifyCard .vresp[data-id=\"{self.ids['rid']}\"]"; said = meanwhile(reply, "#vrec", **newer)
        got = self.rows("select response, responded_by, result_json from requests where id=?", self.ids["rid"])[0]
        got["result"] = json.loads(got.pop("result_json"))
        self.held(said == 200 and got == newer, f"nor is a response with its answer ({got})")
        st.ev("__look('#/home')"); st.ev(site); said = meanwhile(reply, "#vver", response="They will not serve it.")
        got = self.rows("select response, status from requests where id=?", self.ids["rid"])[0]
        want = {"response": "They will not serve it.", "status": "received"}
        self.held("nothing was saved" in str(said) and got == want,
                  f"nor is that verified by who has not read it ({said}; {got})")
        st.ev("closeDrawer(); true")
        # or has asked again by then, or has the answer verified; or has sent the letter that is still being written
        letter = self.rows("select id from requests where kind='zoning' and status='draft'")[0]["id"]
        st.ev("__look('#/home')"); st.ev(site); path = f"/api/requests/{letter}"
        said = meanwhile(f"#verifyCard .vedit[data-id=\"{letter}\"]", "#vsend", status="requested")
        self.held("was draft" in str(said) and "is requested now" in str(said),
                  f"a letter that a colleague has sent meanwhile is not sent again ({said})")
        self.api("PATCH", path, {"status": "draft"}); path = f"/api/requests/{self.ids['rid']}"
        st.ev("closeDrawer(); __look('#/home')"); st.ev(site); said = meanwhile(reply, "#vrec", status="requested")
        state = self.rows("select status from requests where id=?", self.ids["rid"])
        self.held("is requested now" in str(said) and state == [{"status": "requested"}],
                  f"nor is the state that a colleague has brought a request to ({said}; {state})")
        st.ev("closeDrawer(); __look('#/home')"); st.ev(site); said = st.ev(TWICE % self.ids["rid"])
        state = self.rows("select status from requests where id=?", self.ids["rid"])
        self.held(said[:2] == [True, True] and state == [{"status": "verified"}],
                  f"an answer that was refused for want of its figures can be sent again with them ({said}; {state})")
        self.api("PATCH", path, {"status": "received", "response": ANSWER, "responded_by": "the office",
                                 "result": {"note": "a gas pipeline crosses the route"}})
        gone = self.lost(before); self.held(not gone, f"both stand again as they did{gone and ': ' + gone}")
        other = f"/api/site/{COUNTY}/FLOOD-1/requests"; sugg = self.api("GET", other)["suggested"]
        i = next(n for n, s in enumerate(sugg) if s["kind"] == "water"); self.look(f"#/site/{COUNTY}/FLOOD-1")
        said = st.ev(FORM % {"open": f"q('#verifyCard .vdraft[data-i=\"{i}\"]')", "save": "#vsave"})
        made = self.rows("select id, question, body from requests where apn='FLOOD-1'")
        self.held(re.match(r"saved, [1-9]", str(said)) and len(made) == 1 and "acre-feet" in made[0]["question"]
                  and "acre-feet" not in str(sugg[i]["question"]) and made[0]["question"] in made[0]["body"],
                  f"a suggested letter's form says that its question is filed whole, and files it so ({said})")
        for r in made:
            self.api("PATCH", f"/api/requests/{r['id']}", {"status": "withdrawn"})
        errs = st.ev("__errs"); self.held(errs == [], f"no script error in a form ({errs})")

    def kept(self) -> None:
        """The same through the API, for every text that a page or a program can send back; and a new text is taken."""
        api, ids = self.api, self.ids; before = self.typed()
        def file(sql: str, i: int) -> dict:
            return self.rows(sql + " where id=?", i)[0]
        p = next(p for p in api("GET", "/api/projects")["projects"] if p["id"] == ids["p2"])
        self.held(set(p.get("left_out") or []) == {"description", "criteria_text"},
                  "a project names its texts that are not shown whole")
        api("PATCH", f"/api/projects/{ids['p2']}", {"name": p["name"], "description": p.get("description") or "",
                                                    "criteria_text": p.get("criteria_text") or ""})
        a = api("GET", SITE + "/acquisition"); offer = next(o for o in a["offers"] if o["id"] == ids["oid"])
        contact = next(c for c in a["contacts"] if c["id"] == ids["cid"])
        self.held("note" in (offer.get("left_out") or []) and "notes" in (contact.get("left_out") or []),
                  "and so do an offer and a contact")
        api("PATCH", f"/api/offers/{ids['oid']}", {"note": offer.get("note") or "",
                                                   "contingencies": offer.get("contingencies") or []})
        api("PATCH", f"/api/contacts/{ids['cid']}", {k: contact.get(k) or ""
                                                     for k in ("org", "phone", "address", "notes")})
        task = next(t for t in api("GET", "/api/tasks?scope=open")["tasks"] if t["id"] == ids["tid"])
        self.held(task["title"] == NOT_SHOWN,
                  "a task whose words are not shown keeps its day and says so")
        api("PATCH", f"/api/tasks/{ids['tid']}", {"title": task["title"]})
        away = next(s for s in api("GET", f"/api/projects/{ids['pid']}")["sites"] if s["apn"] == "FLOOD-1")
        told = [e["text"] for e in api("GET", f"/api/sites/{ids['away']}")["events"] if e["kind"] == "stage"]
        self.held(away["stage_reason"] == NOT_SHOWN and NOT_SHOWN in told and "Tier 1" not in str(told),
                  f"why a tract was turned down is not shown, and that is said ({away['stage_reason']}, {told})")
        api("PATCH", f"/api/sites/{ids['away']}", {"stage": "rejected", "reason": away["stage_reason"]})
        gone = self.lost(before)
        self.held(not gone, "a project's, an offer's, a contact's, a task's and a stage's text, sent back as shown, "
                            f"stay as they were on file{gone and ': ' + gone}")
        letters = api("GET", SITE + "/requests")["requests"]
        for r in letters:
            api("PATCH", f"/api/requests/{r['id']}", {k: r.get(k) for k in (
                "recipient", "authority", "question", "body", "response", "responded_by", "result") if r.get(k)
                or k in (r.get("left_out") or [])})
        plan = [q for q in api("GET", SITE + "/research")["plan"] if q.get("research_id")]
        for q in plan:
            api("PATCH", f"/api/research/{q['research_id']}", {k: q.get(k) for k in ("answer", "source")})
        gone = self.lost(before); short = sum(bool(r.get("left_out")) for r in letters)
        self.held(short > 1 and len(plan) > 1 and not gone,
                  f"so do the texts of {len(letters)} requests, {short} of them shown short, and of {len(plan)} "
                  f"questions{gone and ': ' + gone}")
        self.held(not (m := BID.search(json.dumps(a))) and len(a["offers"]) == 4,
                  f"what the tract's offers are answered with tells no amount of them ({m and m[0]})")
        api("PATCH", f"/api/contacts/{ids['cid']}", {"notes": "called back on Monday"})
        api("PATCH", f"/api/tasks/{ids['tid']}", {"title": "Call the office"})
        self.held(file("select notes from contacts", ids["cid"]) == {"notes": "called back on Monday"}
                  and file("select title from tasks", ids["tid"]) == {"title": "Call the office"},
                  "and a new text replaces the old one")
        def conditions(i: int) -> list[str]:
            return [c["key"] for c in json.loads(file("select contingencies_json as c from offers", i)["c"] or "[]")]
        shown = a["suggested"].get("contingencies") or []; carried = conditions(ids["oid"])
        new = api("POST", SITE + "/offers", {"kind": "loi", "price": 900000, "contingencies": shown})
        self.held(conditions(new["id"]) == carried
                  and len(carried) == len(shown) + (a["suggested"].get("not_shown") or 0),
                  "an offer drafted from the conditions listed carries all of them, "
                  f"{'with those not listed ' if self.dev else ''}({len(shown)} listed, {len(carried)} on the offer)")
        new = api("POST", SITE + "/offers", {"kind": "loi", "price": 900000, "contingencies": carried})
        got = [conditions(new["id"])]
        whole = json.loads(file("select contingencies_json as c from offers", new["id"])["c"])
        api("PATCH", f"/api/offers/{new['id']}", {"contingencies": whole}); got.append(conditions(new["id"]))
        self.held(got == [carried] * 2,
                  f"and one that a program sends by all their keys, or whole, has each once ({got})")
        other = f"/api/site/{COUNTY}/FLOOD-1/requests"
        s = next(s for s in api("GET", other)["suggested"] if s["kind"] == "water")
        made = api("POST", other, {k: s.get(k) for k in ("kind", "authority", "question")})
        asked = file("select question from requests", made["id"])["question"]
        self.held("acre-feet" in asked and "acre-feet" not in s["question"],
                  f"so does a program's, which sends no letter with the question ({asked[:60]})")
        api("PATCH", f"/api/requests/{ids['rid']}", {"status": "received", "response": "They will serve it."})
        self.held(file("select response, status from requests", ids["rid"])
                  == {"response": "They will serve it.", "status": "received"},
                  "an answer already received can be corrected")
        code, why = self.refused("PATCH", f"/api/requests/{ids['rid']}", {"status": "verified", "was": "requested",
                                                                         "result": {"gpd": 5}})
        self.held(code == 409 and "is received now" in why
                  and file("select status from requests", ids["rid"]) == {"status": "received"},
                  f"but not by a move that was made from another state ({code}: {why[:70]})")

    # --------------------------------------------------------------------- what is left out is counted, and said --

    def counted(self) -> None:
        import instruments
        api, ids = self.api, self.ids
        r = api("GET", SITE + "/research"); p = r["progress"]; hidden = p.get("not_shown") or 0
        self.held(p["n"] == len(r["plan"]) and hidden > 0
                  and p["n"] + hidden >= len(self.rows("select id from research")),
                  "the research plan's counts are of the questions listed, and it counts the rest "
                  f"({p['n']} listed, {hidden} not shown)")
        q = api("GET", SITE + "/requests"); n = len(self.rows("select id from requests where apn=?", APN))
        listed, hidden = len(q["requests"]), q.get("not_shown") or 0
        self.held(listed + hidden == n,
                  f"the letters listed and those not shown are all there are ({listed}, {hidden} of {n})")
        alerts = api("GET", "/api/alerts")["alerts"]; kinds = {a["kind"] for a in alerts}
        self.held(kinds == {"list_entered", "deadline", "diligence", "rules", "watched"},
                  f"the alerts are the mode's own, none of the scoring's ({sorted(kinds)})")
        self.held([a["text"] for a in alerts if a["kind"] == "watched"] == [NOT_SHOWN],
                  "an alert whose words are not shown keeps its place and says so")
        history = [*api("GET", f"/api/sites/{ids['sid']}")["events"],
                   *api("GET", f"/api/projects/{ids['pid']}")["activity"]]
        self.held(history and "rescored" not in {e["kind"] for e in history},
                  "a site's history holds none of the scoring's events either")
        events = api("GET", "/api/webhooks")["events"]; mine = ["list_entered", "list_left"]
        self.held(set(mine) <= set(events) and not {"new_tier1", "left_tier1", "site_changed"} & set(events)
                  and "blocking" not in events["diligence"], "the webhooks offer the mode's own events")
        hook = {"url": "http://127.0.0.1:9/hook", "kinds": mine}
        self.held(api("POST", "/api/webhooks", hook)["kinds"] == mine, "and one can be made for them")
        ran = api("GET", "/api/digest")["searches"]["run"]
        self.held(ran == 3, f"the digest counts the searches the mode ran ({ran})")
        filed = {f["kind"]: f for f in api("GET", SITE + "/market")["facts"]}
        ask, comp = filed["asking"], filed["comp"]
        self.held([ask["price"], ask["source"], ask["licence"]] == [2400000, NOT_SHOWN, NOT_SHOWN]
                  and [comp["price"], comp["source"]] == [2000000, "a broker's sheet"],
                  f"a price that a person filed stays, and says where its source is not shown ({ask['source']})")
        two = {"parcels": [{"county": COUNTY, "apn": APN}, {"county": COUNTY, "apn": "FLOOD-1"}]}
        for what, method, path, body in (
                ("a pipeline's memo", "POST", f"/api/projects/{ids['pid']}/report", {}),
                ("a comparison's memo", "POST", "/api/reports/compare", two),
                ("a shortlist's memo", "POST", "/api/reports/search", {"text": ASK}),
                ("a copy of the workspace", "GET", "/api/workspace/export", None)):
            code, why = self.refused(method, path, body)
            self.held(code == 409 and "presentation" in why,
                      f"{what} is refused with the reason ({code}: {why[:80]})")
        r = api("GET", "/api/reports"); titles = [x["title"].split(" — ")[-1] for x in r["reports"]]
        self.held((titles, r.get("not_shown")) == ((["property fact memo"], SCORED + 1) if self.dev
                                                   else (["oilfield fact memo"] * 2, SCORED)),
                  "the memos listed are those that this presentation may show, whatever is newer, and the rest counted "
                  f"({titles}, {r.get('not_shown')})")
        packet = api("POST", f"/api/projects/{ids['pid']}/packet", {})
        near = {"text": ASK_NEAR, "area": AREA, "overrides": {"slope_max_pct": 90}}
        two = [COUNTY, instruments.sample_tract()[0]]
        brief = api("POST", "/api/reports/county", {"county": COUNTY, **near})
        counties = api("POST", "/api/reports/counties", {"counties": two, **near})
        free = [api("POST", "/api/reports/" + kind, {**what, "text": ASK_NEAR})["matched"]
                for kind, what in (("county", {"county": COUNTY}), ("counties", {"counties": two}))]
        heads = [self.text(f"/r/{x['token']}.md") for x in (brief, counties)]
        other = {two[1]: 1}                                 # (the desk's made-up tract stands where the first one does)
        asked = ASK_NEAR + "; within 3 miles of the point on the map; what-if: "
        self.held(free == [2, {COUNTY: 2, **other}] and brief["matched"] == 1
                  and counties["matched"] == {COUNTY: 1, **other} and all(asked in x for x in heads),
                  "a county's brief and two counties' facts count inside the map area that they were asked for, and "
                  f"say so ({free}, {brief['matched']}, {counties['matched']})")
        for what, path in (("the tract's text", SITE + "/text"), ("its memo", f"/r/{ids['memo']}"),
                           ("its memo's text", f"/r/{ids['memo']}.md"), ("the packet", f"/r/{packet['token']}"),
                           ("the packet's text", f"/r/{packet['token']}.md"),
                           ("the county's brief", f"/r/{brief['token']}"),
                           ("the county's brief's text", f"/r/{brief['token']}.md"),
                           ("two counties' facts compared", f"/r/{counties['token']}"),
                           ("their text", f"/r/{counties['token']}.md"),
                           ("the digest's text", "/api/digest.md"),
                           ("the knowledge file", "/api/knowledge/export"),
                           ("the activity log's file", "/api/activity?format=csv")):
            t = self.text(path)
            if t.lstrip()[:9].lower() == "<!doctype":
                t = html.unescape(re.sub(r"(?is)<(style|script)\b.*?</\1>|<[^>]+>", "\n", t))
            lines = [x.strip() for x in t.splitlines() if x.strip()]; bad = wrong(lines, self.dev, self.told)
            self.held(len(lines) > 1 and not bad, f"{what} says what the pages say ({len(lines)} lines"
                                                  f"{'; it says ' + ' | '.join(bad[:4]) if bad else ''})")
        heads = self.text("/api/knowledge/export").splitlines()[0]
        self.held("f_reason" in heads and not re.search(r"readiness|verdict|tier|score|coverage", heads),
                  f"no column of the knowledge file is named for the scoring ({heads})")
        said = [x for x in self.text("/api/digest.md").splitlines() if x.strip()]
        self.held(any("letter of intent, " in x for x in said) and "licensed field" in said[-1],
                  f"the digest tells an offer by its kind and state, and what it leaves out ({said[-1][-90:]})")

    def papers(self) -> None:
        """The checklist's title commitment and survey, and the data room's findings."""
        api = self.api
        def line() -> str:
            return json.dumps(next(i for i in api("GET", SITE)["checklist"] if i["item"] == "Title and survey"))
        def add(kind: str, name: str, text: str) -> dict:
            content = base64.b64encode(text.encode()).decode()
            return api("POST", SITE + "/documents", {"kind": kind, "name": name, "content_b64": content})
        none = line(); put = add("title", "Commitment.txt", COMMITMENT); one = line()
        add("survey", "Survey.txt", SURVEY); both = line()
        self.held(len({none, one, both}) == 3, "the checklist tells no commitment and survey, one of them, and both "
                                               f"apart ({none[:160]} | {one[:160]} | {both[:160]})")
        said = api("GET", SITE)["dataroom"]["lines"]; memo = self.text(SITE + "/text")
        self.held(len(said) == 2 and "pipeline" in " ".join(said) and all(x in memo for x in said),
                  "the tract's page and its memo tell both papers, the line across the tract among their findings "
                  f"({said})")
        paper = next(d for d in api("GET", SITE + "/documents")["documents"] if d["kind"] == "title")
        labels = [f["label"] for f in paper["findings"]]; hidden = paper.get("not_shown") or 0
        on_file = json.loads(self.rows("select findings_json as f from documents where kind='title'")[0]["f"])
        self.held(any("pipeline" in x for x in labels) and len(labels) + hidden == len(on_file)
                  and (hidden > 0) == self.dev and (put.get("not_shown") or 0) == hidden,
                  f"a paper keeps its line across the tract and counts the findings not shown ({labels}, {hidden})")

    def printed(self) -> None:
        """A page says how much it leaves out, in the numbers of the answers it is drawn from."""
        import instruments
        api, ids = self.api, self.ids; county, apn = instruments.sample_tract(); s = api("GET", SITE)
        counted = re.compile(r"(\d+) (?:more )?((?:[a-z]+ ){0,3}?)(?:(?:is|are) )?(?:on file,? )?(?:and )?" + NOT_SHOWN)
        seen: dict[str, str] = {}
        def n(a: dict | None) -> int:
            return (a or {}).get("not_shown") or 0
        drawn = [n(s["sections"][k]) for k in ("water", "development")]
        papers = [n(d) for d in api("GET", SITE + "/documents")["documents"]]
        more = [s["evidence_summary"], api("GET", SITE + "/research")["progress"]]
        asked, struck = n(api("GET", SITE + "/requests")), n(s["encumbrances"])
        memos = n(api("GET", "/api/reports"))
        project = api("GET", f"/api/projects/{ids['pid']}")["not_shown"]["reports"]
        desk = f"{county}/{urllib.parse.quote(apn)}"
        head, listed, sheet = (api("GET", f"/api/records/tract/{desk}{part}?sample=1")
                               for part in ("", "/documents", "/runsheet"))
        left = [(x.get("not_shown") or {}).get("instruments") or 0 for x in (head, listed)]
        # (the line that tells a paper on the tract's page counts its findings once more, and so does the reading, in
        # what it says of the data room)
        said = " | ".join(x for k in ("water", "development") for of in ("facts", "penalties")
                          for x in s["sections"][k].get(of) or [])
        room = [int(x) for x in re.findall(r"(\d+) (?:more )?" + NOT_SHOWN, said)]
        self.held(len(room) == (2 if self.dev else 0),
                  f"what is told of the data room counts what it leaves out ({room})")
        for page, want in ((f"#/site/{COUNTY}/{APN}", {"source line": sum(drawn),
                                                      "": sum([*map(n, more), *papers, *room]),
                                                      "finding": sum(papers), "request": asked,
                                                      "exception of record": struck}),
                           ("#/reports", {"memo": memos}), (f"#/project/{ids['pid']}", {"memo": project}),
                           (f"#/records/tract/{desk}", {"instrument": left[0]}),
                           (f"#/records/tract/{desk}/documents", {"instrument": left[1]}),
                           (f"#/records/tract/{desk}/runsheet", {})):
            seen[page] = " ".join(self.look(page)["lines"]); got = {}
            for m in counted.finditer(seen[page]):
                what = re.sub(r"s\b", "", m[2]).strip(); got[what] = got.get(what, 0) + int(m[1])
            want = {k: v for k, v in want.items() if v}
            self.held(got == want, f"{page.split('/')[1]}: the page says how much it leaves out ({got}; it has {want})")
        said = sheet.get("not_whole") or ""; text = seen[f"#/records/tract/{desk}/runsheet"]
        self.held(bool(said) == self.dev and said in text and ("Not the whole record" in text) == self.dev,
                  f"the runsheet's page says that it is not the whole record ({said[:90]})")
        text = seen[f"#/site/{COUNTY}/{APN}"]
        self.held(f"source {NOT_SHOWN} · licence {NOT_SHOWN}" in text and "a broker's sheet" in text,
                  "and that a price's source and licence are not shown")

    def reported(self) -> None:
        """The property report. The developer mode writes it from the tract's page: no score and no price, and of oil
        and gas what stands on the ground, the pipelines and the old wells, in the one section named for it, since a
        developer lays the lots out round them. The oilfield mode, which leaves lots out, has no button (2026-12-30)."""
        ev, want = self.st.ev, {"county": COUNTY, "apn": APN}; self.look(f"#/site/{COUNTY}/{APN}")
        button, path = "document.querySelector('#btnProperty')", "/api/reports/property"
        if not self.dev:
            code, why = self.refused("POST", path, want)
            self.held(ev(f"{button} === null") is True and code == 409 and "presentation" in why,
                      f"the tract's page offers no property report, and none is written ({code}: {why})")
            return
        ev(f"window.open = () => null; {button}.click(); true")
        ok = self.st.until("!!document.querySelector('#propertyLink')", 110)
        at = ev("(document.querySelector('#propertyLink') || {getAttribute: () => ''}).getAttribute('href')")
        mine = [r for r in self.api("GET", "/api/reports")["reports"] if at == f"/r/{r['token']}"]
        parts = re.split(r"(?m)^(?=## )", self.text(at + ".md") if ok else "")
        pipes = [p for p in parts if p.split("\n")[0].endswith("Gas lines, oil lines and oil and gas")]
        title = "easements, "                                 # (both questions for the title company name the minerals)
        bad = [*wrong([x for p in parts if p not in pipes for x in p.splitlines() if title not in x], True, self.told),
               *wrong([x for p in pipes for x in p.splitlines()], False, self.told)]
        self.held(ok and [r["title"].split(" — ")[-1] for r in mine] == ["property fact report"] and len(parts) > 15
                  and len(pipes) == 1 and not bad,
                  f"the tract's page writes a property fact report ({len(parts)} parts), and it says what the pages say"
                  f"{'; it says ' + ' | '.join(bad[:4]) if bad else ''}")
        self.look("#/reports"); kinds = ev("[...document.querySelectorAll('#rpKind option')].map(x => x.textContent)")
        self.held("Property reports (1)" in kinds, f"and the Reports page counts it ({kinds})")
        self.api("DELETE", f"/api/reports/{mine[0]['id']}")

    def answered(self) -> None:
        """A paper in the data room raises its question to “received”. The answer is still to be typed in; it is not
        lost where it is refused for want of its source, and is verified with it."""
        st, api = self.st, self.api; paper = b"The site is to be seen in May, and the report is to follow in June."
        api("POST", SITE + "/documents", {"kind": "phase1", "name": "Site.txt",
                                          "content_b64": base64.b64encode(paper).decode()})
        q = next(q for q in api("GET", SITE + "/research")["plan"] if q.get("research_id")
                 and "phase1" in (q.get("basis") or ""))
        st.ev("__look('#/home')"); st.ev(f"__look('#/site/{COUNTY}/{APN}')"); said = st.ev(SOURCE % q["research_id"])
        got = self.rows("select status, answer, source from research where id=?", q["research_id"])
        self.held([q["status"], q["row_status"]] == ["received", "unknown"] and got == [
                      {"status": "verified", "answer": "The office has read it.", "source": "their letter of June"}]
                  and said == [True, False, "The office has read it.", True, "Verified"],
                  f"an answer refused for want of its source is kept, and is verified with it ({said}; {got})")

    # ------------------------------------------------------------------------------------------- the records desk --

    def desk(self) -> None:
        import instruments, records_sample
        api, dev = self.api, self.dev; county, apn = instruments.sample_tract()
        at = f"/api/records/tract/{county}/{urllib.parse.quote(apn)}"
        def ids(a: dict) -> list[str]:
            return sorted(r["id"] for r in a["instruments"])
        def hidden(a: dict, what: str = "instruments") -> int:
            return (a.get("not_shown") or {}).get(what) or 0
        leases = {"S02", "S04", "S08", "S09", "S10", "S11", "S12"} if dev else set()
        want = sorted(d["id"] for d in records_sample.SET if d["id"] not in leases)
        head, docs, sheet = (api("GET", at + part + "?sample=1") for part in ("", "/documents", "/runsheet"))
        self.held(head["documents"] == len(want) and ids(docs) == ids(sheet) == want,
                  f"the desk's header, list and runsheet hold the same {len(want)} instruments "
                  f"({head['documents']}, {len(ids(docs))}, {len(ids(sheet))})")
        said = [hidden(a) for a in (head, docs, sheet)]
        self.held(said == [len(leases)] * 3 and bool(sheet.get("not_whole")) == dev
                  and set(sheet["counts"]) == {"documents", "first_year", "last_year"},
                  f"each says how many more there are ({said}; {sheet.get('not_whole')})")
        filed = [d["id"] for d in sorted(records_sample.SET, key=lambda d: d["filed"])]
        by_no = {r["id"]: r["no"] for r in sheet["instruments"]}
        self.held(by_no == {i: filed.index(i) + 1 for i in want},
                  f"the first column numbers all that is on file, by the day each was filed ({sorted(by_no.values())})")
        rows = list(csv.reader(io.StringIO(self.text(at + "/runsheet.csv?sample=1"))))
        self.held(sum(1 for r in rows if r and r[0].isdigit()) == len(want)
                  and any("leaves oil, gas and mineral instruments out" in " ".join(r) for r in rows) == dev,
                  f"and so does its file ({len(rows)} rows)")
        deed, lease = api("GET", at + "/doc/S01?sample=1"), api("GET", at + "/doc/S02?sample=1")
        self.held(deed["instrument"]["grantors"] == records_sample.SET[0]["grantors"]
                  and (NOT_SHOWN in json.dumps(deed)) == dev,
                  "a deed is shown as recorded, its passage on minerals marked where it is not shown")
        self.held(lease == {"why": "not part of this presentation"} if dev else lease["instrument"]["id"] == "S02",
                  f"a lease opened by its address ({lease.get('why') or 'shown'})")
        page = deed["page_urls"][0]; got = [self.picture(p) for p in (page, page.replace("S01", "S02"))]
        self.held("S01" in page and got == [(200, "image/png"), (409, "application/json") if dev
                                            else (200, "image/png")], f"and the pictures of their pages ({got})")
        note = "ask the office; the oil and gas lease ended in May"
        for i, said in (("S01", note), ("S05", "paid off")):
            api("POST", at + "/notes", {"id": i, "note": said})
        n = api("GET", at + "/notes")
        self.held((n.get("left_out") or []) == (["S01"] if dev else []), "a note that is not shown whole is named")
        said = [api("POST", at + "/notes", {"id": "S01", "note": x}).get("kept")
                for x in ((n["notes"].get("S01") or "", NOT_SHOWN) if dev else (note,))]
        self.held([r["note"] for r in self.rows("select note from records_notes where inst_id='S01'")] == [note]
                  and said == ([True, True] if dev else [None]),
                  f"and stays on file when it is sent back as shown, which the answer says ({said})")
        cell = next(r[-1] for r in csv.reader(io.StringIO(self.text(at + "/runsheet.csv?sample=1"))) if r[:1] == ["1"])
        self.held(cell == (NOT_SHOWN if dev else note),
                  f"the runsheet's file prints the note as far as the mode shows it, and says so ({cell})")
        st = self.st; self.look(f"#/records/tract/{county}/{urllib.parse.quote(apn)}/runsheet"); got = []
        for x in ("", NOT_SHOWN, "the office has the release"):
            got.append([*st.ev(NOTE % json.dumps(x)),
                        self.rows("select note from records_notes where inst_id='S01'")[0]["note"]])
        kept, own = ["The note on file stays as it was", True, note], "the office has the release"
        self.held(got == ([kept] * 2 if dev else [["Note saved", False, ""], ["Note saved", False, NOT_SHOWN]])
                  + [["Note saved", False, own]],
                  f"the runsheet's page says of a note if it was saved, and that one is on file while it is ({got})")
        got = st.ev(NOTES)
        self.held(got == [["S01 one", "S05 two"], ["S01 one", "S05 two", "S01 three"], "three"],
                  f"a note corrected while it is saved is filed after it, and no other waits ({got})")
        api("POST", at + "/notes", {"id": "S05", "note": "Tier 1 on our own list"}); got = st.ev(VIEWED)
        self.held(got == [True, "", "A note on file is not shown in this presentation.", False],
                  f"for a viewer its boxes are read only, and none says that what they type replaces a note ({got})")
        papers = f"#/records/tract/{county}/{urllib.parse.quote(apn)}/documents"; got = st.ev(SCANS % (papers, papers))
        self.held(got == [True, True],
                  f"nor does the list of a tract's scans, come late, take the page that was opened since ({got})")
        got = st.ev(TICKS)
        self.held(got == [2, 1, 2, "Your copy request: 2 instruments selected", 1],
                  f"and what is ticked for a copy stays so while other kinds are listed, till it is taken off ({got})")
        got = st.ev(ARCHIVE); why = "Not searched: no answer"
        self.held(got == ["Court", "Court", why, why, True, True, "Court"],
                  f"an archive's search says that it failed, gives way to no older one and keeps its series ({got})")
        self.look(f"#/records/tract/{county}/{urllib.parse.quote(apn)}"); got = st.ev(UNMATCHED)
        self.held(got == [True, ["Documents"], False], "a tract whose papers could not be matched, as the map was "
                  f"silent, says so and counts none ({got})")
        why = "Not searched: the map of the original surveys did not answer: timed out"
        for page, form in (("abstract", "#rcForm"), ("advanced", "#raForm")):
            self.look("#/records/" + page)
            st.ev("for (const [k, x] of [['#rcCounty', 'Midland'], ['#rcAbs', '77']]) { const i = "
                  "document.querySelector(k); if (i) i.value = x; } "
                  f"document.querySelector('{form}').requestSubmit(); true")
            ok = st.until(f"document.querySelector('#view').innerText.includes({json.dumps(why)})", 20)
            tail = st.ev("document.querySelector('#rcOut, #raOut').innerText")
            self.held(ok, f"the desk's {page} search says that the map did not answer ({tail[-160:]})")
        silent = "the parcel layer did not answer: timed out"
        found = {"surveys": [{"abstract": "A-77", "label": "Section 1", "acres": 640,
                              "rings": [[[-102, 32], [-102, 32.01], [-101.99, 32], [-102, 32]]]}],
                 "parcels": [], "parcels_error": silent}
        self.look("#/records/abstract")
        st.ev(f"window.__api = api; api = async () => ({json.dumps(found)}); "
              "document.querySelector('#rcForm').requestSubmit(); true")
        ok = st.until("!!document.querySelector('#rcParcels')", 20)
        got = st.ev(r"api = __api; document.querySelector('#rcParcels').innerText.replace(/\s+/g, ' ')")
        self.held(ok and f"Not read: {silent}" in got and "0" not in got,
                  f"and parcels that were not read are not told as none ({got})")
        found = api("POST", "/api/records/search", {"county": county, "sample": 1, "party": "demo",
                                                    "search_in": ["documents"]})
        hit = {d["id"] for d in records_sample.SET if "DEMO" in " ".join(d["grantors"] + d["grantees"]).upper()}
        listed = sorted(r["id"] for r in found["documents"])
        self.held(listed == sorted(hit - leases) and hidden(found, "documents") == len(leases & hit)
                  and (len(leases & hit) > 2) == dev and hit - leases and found["counts"]["documents"] == len(listed),
                  f"a search by party lists what it may and counts the rest ({listed}, {found.get('not_shown')})")
        # the searches that were saved are listed by what each asks for, and run from there
        for p in ({"operator": "DEMO PETROLEUM CORP."}, {"party": "SAMPLE", "doc_types": ["Easement"]}):
            api("POST", "/api/records/searches", {"name": "one", "params": {"county": county, **p}})
        self.look("#/records/advanced")
        got = st.ev(KEPT % json.dumps({"county": county, "party": "demo", "sample": 1}))
        other = [f"{county} — party SAMPLE, Easement", *([] if dev else [f"{county} — DEMO PETROLEUM CORP."])]
        self.held(got[:2] == [other, "1 more search is on file and not shown in this presentation." if dev else ""]
                  and got[2:4] == [f"{county} — party demo", f"{county} demo"]
                  and f" {len(listed)} document" in got[4],
                  f"the searches of the desk that were saved are listed, and one is run from its line ({got})")
        code, why = self.refused("POST", "/api/archive/Martin/doc/none/reviews",
                                 {"target": "field:0", "verdict": "correct", "value_as_read": NOT_SHOWN})
        self.held(code == 400 and "not shown" in why,
                  f"a value that is not shown cannot be checked ({code}: {why[:80]})")
        if dev:
            queue, cut, whole = self.st.ev(CUT); end = "on file and not shown in this presentation"
            self.held(f"7 more items are {end}, counted to the last one listed." in queue
                      and any("count the whole queue" in x for x in queue),
                      f"an archive's review list says what its figures count ({queue[:3]})")
            self.held(cut == [f"9 more instruments are {end}, counted to the last one listed.",
                              f"2 more pages are {end}, counted to the last one listed."]
                      and whole[:1] == [f"9 more instruments are {end}."],
                      f"and a search that is cut, how far its count reaches ({cut}, {whole})")
        for part in ("register.csv", "package.zip") if dev else ():
            code, why = self.refused("GET", f"/api/records/dossier/Martin/sec70-blk-b/{part}")
            self.held(code == 409 and "presentation" in why,
                      f"a research package's {part} is refused with the reason ({code}: {why[:80]})")

    def again(self) -> None:
        """The portal was started in another mode since the page was opened: it reads nothing, and signs in again."""
        st = self.st; self.look("#/knowledge"); got = st.ev(READS)
        self.held(isinstance(got, list) and len(got) > 2 and got[0].endswith("was opened: open the page again")
                  and set(got[1:]) == {409},
                  f"a page that was opened in another mode reads nothing, and its links open no file ({got})")
        st.ev("ME.presentation = 'another'; showLogin(); true")
        st.sign_in("demo@acreai.com", "portal-test-pw")
        ok = st.until(f"!document.querySelector('#shell').hidden && !!ME && ME.presentation === '{self.mode}'", 30)
        self.held(ok, "a page that was opened in another mode signs in again without being loaded anew "
                      f"({st.ev('document.querySelector(`#loginErr`).textContent')})")

    def blurred(self) -> None:
        """The view for recordings: with it on, no name of a person that the desk prints can be read."""
        import instruments
        st = self.st; county, apn = instruments.sample_tract(); at = f"{county}/{urllib.parse.quote(apn)}"
        tabs, papers = ["documents", "runsheet"], ["S01", "S05"]
        if not self.dev:
            tabs.append("analysis"); papers.append("S02")
        pages = [*(f"#/records/tract/{at}/{x}" for x in tabs), *(f"#/records/doc/{at}/{x}" for x in papers)]
        for on in (True, False):
            st.ev(f"localStorage.{'setItem' if on else 'removeItem'}('acre.privacy', 'persons'); window.__old = 1; "
                  "location.reload(); true")
            ok = st.until(f"!window.__old && typeof PRIV === 'boolean' && PRIV === {str(on).lower()} && !!ME"
                          " && ROUTED > 0 && !document.querySelector('#shell').hidden", 60)
            st.listen(); st.ev(f"window.__bid = new RegExp({json.dumps(BID.pattern)}); true"); st.ev(LOOK); st.ev(BARE)
            for page in pages:
                self.look(page); hid, bare = st.ev(r"__bare(document.querySelector('#view'), /\bpat\b/i)")
                scan = st.ev("(e => !e || e.classList.contains('pv'))(document.querySelector('#rdImg'))")
                said = f"{hid} blurred, {bare[:3]}, its scan {'blurred' if scan else 'plain'}"
                if on:
                    self.held(ok and hid > 0 and not bare and scan, f"in the view for recordings {page} names nobody "
                                                                    f"that can be read ({said})")
                else:
                    self.held(ok and not hid and len(bare) > 0, f"and without it {page} is as it was ({said})")
            if on:
                got = st.ev(NAMED); bare = {k: v[1][:3] for k, v in got.items() if v[1]}
                none = [k for k, v in got.items() if not v[0]]; scans = {k: v[2] for k, v in got.items() if v[2]}
                self.held(len(got) == 16 and not bare and none == ["a page not read"] and len(scans) == 7 and all(
                    x == ["a line" if k == "an instrument" else "whole"] for k, x in scans.items()),
                          f"nor do {len(got)} pages of an archive, a package and wells, or the scans ({bare}, {none}, "
                          f"{scans})")
                self.look("#/records/advanced"); got = st.ev(ASKED)
                self.held("PAT EXAMPLE" in got[0] and "LEE SPECIMEN" in got[0]
                          and got[1:] == ["Saved", [6, []], [True] * 5 + [False], False], "a search for a person that "
                          f"is saved names them neither in the list, nor in what is said, nor in its boxes ({got[1:]})")

    def run(self) -> None:
        st = self.st
        try:
            if not st.up():
                return
            self.seed()
            if not st.open():
                return
            self.held(st.until("!!document.querySelector('#loginForm')", 60), "the sign-in page renders")
            st.sign_in("demo@acreai.com", "portal-test-pw")
            landed = st.until("!document.querySelector('#rail').hidden && !!ME && !!ME.presentation"
                              " && location.hash === '#/home'", 60)
            self.held(landed, "signing in lands on Home, with the presentation on")
            if not landed:                                   # (no page opens then, and each would wait its 25 seconds)
                return
            for part in (self.pages, self.outlined, self.area, self.forms, self.kept, self.counted, self.papers,
                         self.printed, self.reported, self.answered, self.desk, self.again, self.blurred):
                try:
                    part()
                except Broken:
                    raise
                except Exception as e:                       # one part's failure is said, and the next is still read
                    self.held(False, f"the part “{part.__name__}” broke off: {type(e).__name__}: {str(e)[:300]}")
        finally:
            st.close()


# ---------------------------------------------------------------------------------------- the rules on their own --

@contextlib.contextmanager
def _mode(mode: str):
    """present.py as it is with the mode on ("" for none), in this process."""
    import present
    was = present.MODE, present.ON, present.OILFIELD
    present.MODE, present.ON, present.OILFIELD = mode or None, bool(mode), mode == "oilfield"
    try:
        yield present
    finally:
        present.MODE, present.ON, present.OILFIELD = was


# What an instrument is about, by the types a county's index gives it and by its title: those the developer mode
# leaves out, and those it lists. The clerks' short forms are Martin County's.
_OUT = ("Oil and gas lease", "OGL", "REL OGL", "REL_OGL", "MIN & ROY CONV", "MD", "ORRI", "ABOSCON", "ASG & BOS",
        "Lease", "Assignment", "RATIF_POOL", "DESIGN POO", "Release of oil and gas lease", "Pooling designation",
        "MINERAL DEED", "Salt water disposal lease", "Farmout agreement", "Memorandum of operating agr",
        "MEMO OPER AGR & FS", "O+G L", "Royalty deed", "Division order", "DIV ORDER", "Oil and gas lease; ROW",
        "Rel. Leases", "O.G.L.", "O.G.M.L.", "M/D", "RD", "R.D.", "NPRI", "NPRI DEED", "O.R.R.I.",
        "DESIGNATION OF UNIT", "DECLARATION OF UNIT", "RATIFICATION OF UNIT", "UNIT DESIGNATION",
        "JOINT OPERATING AGMT", "JOA", "MEMO OF OPER AGMT", "TRANSFER ORDER", "STIPULATION OF INTEREST",
        "SALT WATER DISPOSAL AGREEMENT", "WATER DISPOSAL LEASE", "SEISMIC PERMIT", "SWD AGREEMENT", "O. & G. L.",
        "OGLS", "MNL DEED", "MINL DEED", "DELAY RENTAL", "PARTICIPATION AGREEMENT", "EXPLORATION AGREEMENT",
        "DRILLING AGREEMENT", "FARMIN AGREEMENT", "NET PROFITS INTEREST", "OPERATORS LIEN", "GATHERING AGREEMENT",
        "DRILL SITE", "BRINE DEED", "PORE SPACE AGREEMENT", "CARBON STORAGE AGREEMENT", "M. D.", "DESIGN_POO",
        "DIV. ORD.", "LEASE TERMINATION", "OIL GAS LINE LEASE", "UNITIZATION AGREEMENT", "WELLBORE ASSIGNMENT",
        "PRODUCTION PAYMENT")
_LISTED = ("Warranty deed", "WD", "ROW & EASE", "PL EASE", "Pipeline easement", "Gas pipeline easement",
           "Oil, gas and products pipeline right-of-way", "Release of lien", "REL_LIEN", "ASG DT",
           "Assignment of easement", "Assignment of rents", "Grazing lease", "SURF LSE", "Farm lease",
           "Solar energy lease", "Wind lease agreement", "Water lease", "Plat", "Probate", "Deed of trust",
           "Affidavit of heirship", "Surface use agreement", "MEMO LSE & EASE AGR", "Patent", "", "Partial release",
           "RESTRICTIONS SAMPLE OAKS UNIT 2", "PLANNED UNIT DEVELOPMENT", "PLANNED UNIT DEVELOPMENT DECLARATION",
           "CONDOMINIUM DECLARATION", "SWIMMING POOL AGREEMENT", "SURFACE LEASE", "SURF LEASE", "WIND LEASE",
           "HUNTING LEASE", "GROUNDWATER LEASE", "MEMO OF SOLAR LEASE", "BUILDING LEASE",
           "ASSIGNMENT OF LEASES AND RENTS", "ASSIGNMENT OF RENTS AND LEASES", "LEASEHOLD DEED OF TRUST",
           "SOLAR OPTION AND LEASE", "BATTERY STORAGE LEASE", "ENERGY STORAGE LEASE", "AG LEASE", "FARMING LEASE",
           "RANCH LEASE", "DEER LEASE", "RECREATIONAL LEASE", "LAND LEASE", "RETAIL LEASE", "STORE LEASE",
           "COMMUNICATIONS SITE LEASE", "ANTENNA SITE LEASE", "AIRPORT LEASE", "HANGAR LEASE", "LAKE LOT LEASE",
           "EQUIPMENT LEASE", "GRAVEL LEASE", "SAND & GRAVEL LEASE", "CALICHE LEASE", "QUARRY LEASE",
           "LEASE PURCHASE AGREEMENT", "GAS LINE EASEMENT", "EASEMENT (GAS)", "GAS UTILITY EASEMENT",
           "ELECTRIC & GAS EASEMENT", "SEWER LATERAL EASEMENT", "ASSIGNMENT OF DECLARANT'S RIGHTS",
           "ASSIGNMENT OF DEVELOPMENT AGREEMENT", "ASSIGNMENT OF PLANS", "ASSIGNMENT OF PERMITS",
           "ASSIGNMENT OF WARRANTIES", "ASSIGNMENT OF PURCHASE AGREEMENT", "ASSIGNMENT OF SPECIAL ASSESSMENT",
           "DIVORCE ORDER", "PROPERTY DIVISION ORDER", "WATER WELL DRILLING PERMIT", "MINERAL WELLS ISD DEED",
           "FARM PRODUCTION AGREEMENT", "PRODUCTION CREDIT ASSN LIEN", "WARRANTY DEED WITH RESERVATION OF MINERALS",
           "SWD", "GEN WD", "SPEC WD", "DT", "REL LIEN", "ASSIGNMENT OF LIEN", "SURFACE WAIVER")
_TITLES_OUT = ("OIL, GAS AND MINERAL LEASE", "MINERAL DEED", "ASSIGNMENT AND BILL OF SALE",
               "RATIFICATION OF POOLED UNIT", "PARTIAL RELEASE OF OIL AND GAS LEASES", "DESIGNATION OF UNIT",
               "DECLARATION OF POOLED UNIT, SAMPLE UNIT 2", "LEASE, SAMPLE RANCH", "SALT WATER DISPOSAL AGREEMENT",
               "SEISMIC OPTION AGREEMENT", "JOINT OPERATING AGREEMENT", "ROYALTY DEED",
               "ASSIGNMENT OF OVERRIDING ROYALTY", "MEMORANDUM OF FARMOUT AGREEMENT")
_TITLES_LISTED = ("WARRANTY DEED, ROY STREET ADDITION", "DEED TO EXAMPLE OIL COMPANY",
                  "WARRANTY DEED TO: SPECIMEN DRILLING COMPANY", "RIGHT OF WAY AGREEMENT, DEMO GAS PIPELINE CO",
                  "GENERAL WARRANTY DEED", "RESTRICTIONS SAMPLE OAKS UNIT 2",
                  "DECLARATION OF COVENANTS, CONDITIONS AND RESTRICTIONS FOR SAMPLE OAKS UNIT TWO",
                  "MASTER DECLARATION UNIT 1 SAMPLE RANCH", "CONDOMINIUM DECLARATION, SAMPLE TOWER UNIT OWNERS",
                  "SWIMMING POOL AGREEMENT", "EASEMENT FOR ELECTRIC, GAS AND WATER LINES",
                  "RIGHT OF WAY AGREEMENT (GAS LINE)", "WARRANTY DEED SAMPLE OIL & GAS, L.L.C. TO EXAMPLE ONE",
                  "WARRANTY DEED WITH RESERVATION OF MINERALS", "WARRANTY DEED ROY ROAD",
                  "DEED TO SAMPLE OIL COMPANY",
                  "DEED OF TRUST, SECURITY AGREEMENT, ASSIGNMENT OF LEASES AND RENTS AND FIXTURE FILING",
                  "GROUND LEASE AGREEMENT", "MEMORANDUM OF RETAIL LEASE", "ASSIGNMENT OF DEED OF TRUST",
                  "WARRANTY DEED SAMPLE POOL ROAD", "MINERAL WELLS ISD DEED")
_PASSAGES_OUT = ("reserving unto grantor one-half of the oil, gas and other minerals",
                 "subject to an oil and gas lease dated May 1, 1980", "a non-participating royalty of 1/16",
                 "the pooled unit of 640 acres", "all working interest in the well", "all coal, lignite and uranium",
                 "the executive right, bonus and delay rentals", "production in paying quantities",
                 "an 80% net revenue interest", "a seismic survey", "a salt water disposal facility",
                 "condensate and casinghead", "brine and lithium",
                 "subject to a lease dated May 1, 1980 to Sample Operator",
                 "the designated unit of the Sample gas well", "reserving one-half of the minerals",
                 "all bonuses, rents, royalties and other payments", "the minerals limited to a depth of 100 feet")
_PASSAGES_SHOWN = ("All of Section 13, Block 41", "a 50 foot gas pipeline easement to Demo Pipe Line Company",
                   "subject to the grazing lease of record", "deed to Example Oil Company, recorded in Volume 12",
                   "as well as all improvements thereon", "a surface and farm lease on the west half",
                   "No lot shall be leased for a term of less than six months.",
                   "easement for electric, gas, water and telephone lines", "sewer laterals",
                   "lateral support of the adjoining land", "a propane gas tank",
                   "Sample Oil & Gas, L.L.C. grants and conveys", "Sample Minerals, L.P. grants and conveys",
                   "City of Mineral Wells", "Mineral Springs Road", "Block W-1", "the grazing rights",
                   "all rents, leases and profits", "a 50 foot gas pipeline easement to Sample Pipe Line Company",
                   "deed to Sample Oil Company, recorded in Volume 12", "the owner may lease or rent the home",
                   "Unit 2 of Sample Oaks", "water, sewer, gas and electric service",
                   "deed from Sample Oil Company to Example One", "the rents, royalties and profits of the land")


def _cases(text: str) -> tuple[str, ...]:
    return tuple(" ".join(x.split()) for x in text.split("|"))


# The same, and their neighbours, as a second reading of the rules found them: the types, the titles, the remarks of a
# row of the clerk's index and the passages, first on the subject and then of the land; and sentences that either
# presentation, the developer's alone, or neither leaves out.
_OUT += _cases("""UNIT AGMT|UNIT DES|UNIT RATIF|UNIT RATIFICATION|UNIT DISSOLUTION|UNIT CORR|DES UNIT|DES OF UNIT|
    DSG UNIT|DESG UNIT|DESG OF UNIT|AMD UNIT|TERM UNIT|REL UNIT|DPU|REL SWD|STIP MI|MSWDA|MEMO SWD ETC|SWD AGR|
    RENTAL DIV ORDER|ORDER RENTAL DIV.|EASEMENT & ROYALTY DEED|ROW; OGL|EASE; MIN DEED|DRILLING MORATORIUM|
    OPERATING AGREEMENT|AFFT NON-PROD|SALT WATER DISPOSAL LEASE AND EASEMENT|O&G LEASE & EASE|POOLED UNIT EASEMENT|
    EASEMENT - OIL|DRILL SITE EASEMENT|SALT WATER DISPOSAL EASEMENT|SALT WATER LINE LEASE|OIL & GAS EASEMENT|
    OIL AND GAS EASEMENT|CORR SWD AGREEMENT|GIFT SWD LEASE|SWD PERMIT|SALT WATER DISPOSAL WELL EASEMENT|
    OIL AND GAS TRUST DEED|OIL AND GAS LEASE AND PIPELINE EASEMENT""")
_LISTED += _cases("""CORR SWD|CORRECTION SWD|CORRECTED SWD|CORR. S.W.D.|C/C SWD|RE-REC SWD|RERECORDED SWD|GIFT SWD|
    CASH SWD|SWD CORR|SWD RES MIN|SWD_RES_MIN|WD MIN RES|WD W/ MIN RES|WD LESS MIN|WARRANTY DEED - MINERALS RESERVED|
    WARRANTY DEED (MINERALS RESERVED)|UCC ASSIGNMENT|UCC ASG|RAILROAD LEASE|RESTAURANT LEASE|PARKING LEASE|
    SHOPPING CENTER LEASE|SALT WATER PIPELINE EASEMENT|SALT WATER LINE EASEMENT|SALTWATER PIPELINE ROW|
    SALT WATER DISPOSAL PIPELINE EASEMENT|PRODUCED WATER PIPELINE EASEMENT|CO2 PIPELINE EASEMENT|
    CONDENSATE LINE EASEMENT|OIL, GAS AND WATER PIPELINE EASEMENT|SWD LINE ROW|GAS EASEMENT|NATURAL GAS EASEMENT|
    GAS GATHERING EASEMENT|FLOWLINE EASEMENT|SALT WATER DISPOSAL LINE EASEMENT|OIL, GAS AND WATER LINE ROW|TRUST DEED|
    SWD & EASE|WATER WELL SITE EASEMENT|OG & WATER PL EASE|Easement Rental Div.|SURFACE EASE & ROW|UNIT DESCRIPTION|
    UNIT DEED|CONDO UNIT DEED|PLANNED UNIT DEV|AMEND UNIT 2 RESTRICTIONS|REL UNIT 3|Conveyance of Community Property|
    TRANSFER LIEN|WAIVER OF OPERATION LIEN""")
_TITLES_OUT += _cases("""AFFIDAVIT OF PRODUCTION|AFFIDAVIT OF NON-PRODUCTION|AFFIDAVIT OF NONPRODUCTION|
    OPERATING AGREEMENT|MEMORANDUM OF OPERATING AGREEMENT|MEMORANDUM OF OPERATING AGREEMENT AND FINANCING STATEMENT|
    DIVISION ORDER|MODEL FORM RECORDING SUPPLEMENT TO OPERATING AGREEMENT|TRANSFER ORDER|STIPULATION OF INTEREST|
    OPERATOR'S LIEN|STIPULATION OF INTEREST AND CROSS CONVEYANCE|STIPULATION AND CROSS CONVEYANCE OF INTERESTS|
    EXPLORATION AGREEMENT|PRODUCTION SHARING AGREEMENT|
    DEED OF TRUST, ASSIGNMENT OF PRODUCTION AND FINANCING STATEMENT|RATIFICATION OF UNIT|
    DEED OF TRUST, MORTGAGE, ASSIGNMENT OF AS-EXTRACTED COLLATERAL AND PRODUCTION|UNIT RATIFICATION|DRILLING CONTRACT|
    CONVEYANCE OF PRODUCTION PAYMENT|PARTICIPATION AGREEMENT|MEMORANDUM OF LEASE AND FINANCING STATEMENT|
    ASSIGNMENT, BILL OF SALE AND FINANCING STATEMENT|OIL AND GAS LEASE AND RIGHT OF WAY FOR A PIPELINE""")
_TITLES_LISTED += _cases("""WARRANTY DEED TO SAMPLE OIL & REFINING COMPANY|RIGHT OF WAY SAMPLE GAS TRANSMISSION CO|
    DEED TO SAMPLE ROYALTY TRUST|DEED OF TRUST TO SAMPLE PRODUCTION CREDIT ASSOCIATION|
    RECIPROCAL EASEMENT AND OPERATING AGREEMENT|CORRECTION SPECIAL WARRANTY DEED|SALT WATER PIPELINE EASEMENT|
    WARRANTY DEED - MINERALS RESERVED|DEED, SAMPLE EXPLORATION ROAD|WARRANTY DEED UNIT 5 SAMPLE CONDOMINIUM|
    UCC FINANCING STATEMENT ASSIGNMENT|ASSIGNMENT OF FINANCING STATEMENT|PROPERTY DIVISION ORDER""")
_PASSAGES_OUT += _cases("""Grantor reserves all rights to explore for, drill and produce|a royalty of one-eighth|
    shut-in payments and one-eighth of that produced and saved|limited to depths below 8,000 feet|1/8 of 8/8ths|
    the rents, royalties and bonuses under any oil and gas lease|the minerals, leases and royalties|
    to explore for, drill for, and mine the same|the lease of May 1, 1980 to Sample Operator|
    the stratigraphic equivalent of|leases, royalties and minerals|
    to explore for, drill for and produce the same, with the use of water|minerals limited to a depth of 500 feet|
    to drill and produce from the tract, using water from the tank|the oil and gas under Sample Road|
    OIL AND GAS UNDER THE ROAD""")
_PASSAGES_SHOWN += _cases("""free and clear of all liens, leases and encumbrances|subject to all leases of record|
    free and clear of all liens, encumbrances and leases|
    subject to easements, restrictions, reservations, covenants and leases of record|water and gas lines|
    together with the gas, water and sewer service lines|the south line of Oil Mill Road|
    gas and water service to the house|the rents, royalties and profits arising from the property|
    easements, leases and rights-of-way|a lot with a depth of 150 feet|drill a water well for the house|
    the east line of Gas Plant Road|THE SOUTH LINE OF OIL MILL ROAD|Sample Coal Company|
    the unit described in Exhibit A|the right to explore for, drill and produce groundwater|
    to drill for and take water from the tract|
    reserves the groundwater, and the right to explore for and produce such water|
    together with all rents, issues, profits and royalties therefrom""")
_REMARKS_OUT = _cases("""SAVE & EXCEPT MIN|LESS MIN|LESS MINS|1/2 MIN INT|ALL MIN|MIN ONLY|SAVE & EXCEPT O&G|
    LESS O, G & M|LESS OGM|EXCEPT OG&M|1/16 ROY|1/16 ROY INT|NPRI|ORRI|1/2 NPRI|LESS ROY|OGML|OGL|O/G LEASE|
    MINERALS ONLY|LESS 1/2 MIN|SURF ONLY LESS MIN|UND 1/2 INT MIN & ROY|RES 1/2 MIN|EXCEPT 1/2 OF MIN|MIN RTS|
    NO MIN""")
_REMARKS_SHOWN = _cases("""N 45 DEG 30 MIN E|SURF ONLY|ALL|SW/4|LESS 5 AC|SAVE & EXCEPT 2 AC|ROY CREEK TRACT|LESS ROW|
    1/4 MI E OF SEC 7|MIN 50 FT SETBACK|45 DEG 10 MIN 20 SEC|MIN. LOT SIZE 1 AC|LESS HWY ROW|UND 1/2 INT|
    30 MIN 15 SEC W|S 30 DEG 1/2 MIN E""")
_TEXTS_SHOWN = _cases("""the well water is mineralized|highly mineralized groundwater|mineral content 1,200 mg/L|
    the water has a high mineral content|the soils are mineral soils|an old mineral spring on the north side|
    natural gas service is at the road|a gas station on the corner|the city's water, sewer and gas are at the road|
    90% of the acreage in the 1% floodplain (area-weighted centroid reads)|the pass has not run here|
    a Natural Gas pipeline (SAMPLE PIPELINE CO) crosses within 60 m — an easement on the plat (RRC)|
    a Natural Gas pipeline (SAMPLE (TX) PIPELINE CO) crosses within 60 m — an easement on the plat (RRC)|
    a pipeline (operator unknown) crosses within 60 m — an easement on the plat (RRC)|not measured on this look:
    flood (FEMA's NFHL service did not answer); pipelines (the Railroad Commission's service did not answer) —
    nothing subtracted for it|pipelines (the Railroad Commission's service did not answer)|
    a CRUDE OIL line (SAMPLE PIPELINE LLC, 36.0 in) crosses for 13,717 ft; about 15.8 acres at a 50 ft easement|
    a CRUDE OIL line (SAMPLE MINERALS LEASE LLC, 36.0 in) crosses for 13,717 ft; about 15.8 acres at a 50 ft easement|
    a — kV line crosses the tract for 2,000 ft (HIFLD); about 4.1 acres at a 100 ft easement|
    a 345 kV line crosses the tract for 900 ft (TIER 1 TRANSMISSION); about 2.1 acres at a 100 ft easement|
    the road and the 12 inch water line cross for the electric easement|
    GET /api/site/{county}/{apn}/pipeline: the stage of its deal""")
_TEXTS_OUT = _cases("""the 12 inch line crosses for the electric easement, and it is ranked first|
    weighted 40/60 by the model|a gas line crosses the tract for half a mile on a 50 ft easement; the oil and gas
    lease ended in 2019; Tier 1 on our list|
    The water line crosses for 200 ft inside the easement and our readiness is 72, LIKELY GO|
    flood: not measured — the pass has not run here|the response says: one feeder|
    GET /api/site/{county}/{apn}: its score""")
_TEXTS_OUT_OIL = _cases("""the mineral rights are severed|mineral_lease_active|the mineral owner has not signed|
    nearest pipeline 3.8 km (crude oil)|3 RRC wells within 2 mi|the royalty owner|gas wells on the north side|
    a gas line crosses for 300 ft under an easement held by the lease|the electric, gas pipeline and rail|
    a gas lease on the south half|a line crosses for 300 ft by easement (SAMPLE CO); the lease ended|
    a CRUDE OIL line (SAMPLE PIPE LP, 36.0 in) crosses for 13,717 ft under a lease; about 3 acres at a 50 ft easement|
    the oil and gas rights go with it; a line crosses for 90 ft by easement""")


def rules(check) -> None:
    import instruments
    with _mode("developer") as p:
        def misread(field: str, out: tuple, listed: tuple) -> list[str]:
            return [t for t in out + listed if bool(p._oilgas_instrument({field: t})) != (t in out)]
        bad = misread("type", _OUT, _LISTED) + misread("title", _TITLES_OUT, _TITLES_LISTED)
        check(not bad, "an instrument's subject is read from its type and its title, short forms and firms' names "
                       f"included ({bad})")
        bad = [t for t in _PASSAGES_OUT + _PASSAGES_SHOWN if (p._recorded(t) != t) != (t in _PASSAGES_OUT)]
        check(not bad, f"and a passage's from its words ({bad})")
        rows = [{"id": 1, "type": "Grazing lease", "class": "lease", "chip": "Leases"},
                {"id": 2, "type": "MIN & ROY CONV", "class": "conveyance", "chip": "Deeds"},
                {"id": 3, "type": "Pipeline easement", "class": "easement", "chip": "Easements",
                 "text": "a gas pipeline; oil may be carried"}]
        a = p.scrub_response({"instruments": rows}, "/api/records/tract/Bell/1/documents")
        check([r["id"] for r in a["instruments"]] == [1, 3] and a["not_shown"] == {"instruments": 1}
              and a["instruments"][0] == {**rows[0], "chip": "Other leases and assignments"}
              and a["instruments"][1]["text"] == rows[2]["text"],
              f"a grazing lease is listed as another lease, a pipeline's easement with its text whole ({a})")
        reasons = p._own_reasons([{"reason": "too far from the road", "n": 2}, {"reason": "readiness too low", "n": 1},
                                  {"reason": "score under 50", "n": 3}])
        check(reasons == [{"reason": "too far from the road", "n": 2}, {"reason": p.NOT_SHOWN, "n": 4}],
              f"the reasons for turning sites down still add up ({reasons})")
        moved = p.scrub({"county": "Bell", "apn": "1", "acres": 5, "moved": {"readiness": [61, 72]}, "tier": 1})
        check(moved == {"county": "Bell", "apn": "1", "acres": 5},
              f"a site's readiness before and after, and its tier, are left out ({moved})")
        said = p.clean_text("letter of intent sent at $1,200,000: contacted → loi")
        check(said == "letter of intent sent: contacted → loi",
              f"an offer's amount is left out of the stage move it makes ({said})")
        part = p.told("letter of intent sent at $1,200,000: contacted → loi")
        check(part == f"letter of intent sent: contacted → loi (a part {NOT_SHOWN})",
              f"a file that prints a line of the history without a part of it says so ({part})")
        mine = ("ask the office; residual land value $2,000 an acre", ANSWER, "call back on Monday")
        said = [[p.typed(t), p.told(t)] for t in mine]
        check(said == [[None, NOT_SHOWN]] * 2 + [[mine[2]] * 2],
              f"a text that a person typed is shown whole, or not at all ({said})")
        package = {"rows": [{"key": "a", "type": "WD"}, {"key": "b", "type": "OGL"}], "note": "of the lease's record",
                   "gaps": [{"row": "a", "gap": "no page"}, {"row": "b", "gap": "no page"}]}
        a = p.scrub_response(package, "/api/records/dossier/Bell/1")
        check([r["key"] for r in a["rows"]] == ["a"] and [g["row"] for g in a["gaps"]] == ["a"]
              and a["note"] == package["note"],
              f"a research package tells no gap of a row that it does not list, and keeps its own note ({a})")
        check(p.scrub_response({"detail": "no lease of that number"}, "/api/records/dossier/Bell/1")
              == {"detail": "no lease of that number"}, "why the desk refused something is said as it is")
        none = {"documents": 1, "first_year": None, "last_year": None}
        head = instruments.runsheet_head("Bell", "1", {"counts": none, "surveys": [], "source": "clerk",
                                                       "not_whole": "Not whole."})
        check("None" not in " ".join(head) and head[-1] == "Not whole.",
              f"a runsheet's file heads with what it leaves out, and with no year where none is filed ({head})")
        for own, what in (("They want a counter at $1,200,000 by Friday", "and not out of a person's own note"),
                          ("whether any surface-water right is for sale or lease in this basin",
                           "a water right's sale or lease is no oil and gas lease")):
            check(p.clean_text(own) == own, what)
        rows = [{"findings": ["no access of record", "minerals reserved"], "severities": ["blocking", "note"]}]
        a = p.learned([{"kind": "finding", "fields": dict(f)} for f in rows])
        check([(e["fields"]["findings"], e["fields"]["severities"]) for e in a]
              == [(["no access of record"], ["blocking"])],
              f"a document's findings and how grave each is stay side by side in the workspace's file ({a})")
    with _mode("oilfield") as p:
        rows = [{"id": 1, "type": "Oil and gas lease", "verdict": "correct"}]
        check(p.scrub_response({"instruments": rows}, "/api/records/tract/Bell/1/documents") == {"instruments": rows},
              "the oilfield mode shows the records desk as it is, a person's check of a reading included")
        with open(os.path.join(HERE, "static", "app.js"), encoding="utf-8") as fh:
            m = re.search(r"const NOT_SHOWN = '([^']+)'", fh.read())
        check(bool(m) and m[1] == p.NOT_SHOWN, "the pages and the server say “not shown” in the same words")
    for part in (in_both_modes, of_a_text, as_it_reads, in_a_moment, of_a_paper, of_a_rule, of_the_switch,
                 of_an_instrument, of_a_list, of_the_files):
        part(check)


def as_it_reads(check) -> None:
    """White space of any kind, a hyphen of any kind and the end of a line hide no phrase, and a text that is shown
    stands as it was typed."""
    between = ("\n", "\r\n", " \n\t", "  ", "\u00a0", "\u202f", " \u2009", "\u200b ", "\u00ad ")
    held = ("the readiness score is 72", "Tier 1 on our own list", "a LIKELY NO\u2011GO")
    kept = ("call the office on Monday, the well-kept road is theirs", "nearest pipeline 3 km away")
    pages = {  # a recorded text, and the lines of it that are not shown
        "reserving the working\ninterest in the well\nand the gate": [0, 1],
        "one half of the roy-\nalty, and the non-\nparticipating part\nof the west gate": [0, 1],
        "the oil,\n\ngas and other\nland of the ranch": [0, 2], "with mining, drilling\nand exploring there": [0, 1],
        "deed to Sample Oil\nCompany, in Volume 12\nof the records": [], "subject to the surface\nleases on file": [],
        "deed to Sample Mineral\nand Royalty Partners\nof the oil and gas\nand the gate": [2],
        "every oil-\nbearing sand\nof the west": [0], "with lateral\nsupport of the land": [],
        "a gas\npipeline easement": [], "on its north\nand south line": []}
    for mode in MODES:
        with _mode(mode) as p:
            out = held + (() if p.OILFIELD else ("the mineral rights are severed", "an oil\u2011and\u2010gas lease"))
            bad = [t for x in out for b in between if p.clean_text(t := x.replace(" ", b)) is not None]
            bad += [t for x in kept[:1 + p.OILFIELD] for b in between if p.clean_text(t := x.replace(" ", b)) != t]
            part = "a road\n\nand a gate; residual land value $2 an acre"
            both = {part: part.split(";")[0], part + "; a plant (10\nMW)": "a road and a gate; a plant"}
            bad += [t for t, want in both.items() if p.clean_text(t) != want]
            check(not bad, f"{mode}: a phrase is read whatever stands between its words, and a text that is shown is "
                           f"shown as it was typed ({[ascii(t) for t in bad[:4]]})")
    with _mode("developer") as p:
        bad = []
        for text, gone in pages.items():
            lines = [NOT_SHOWN if i in gone else x for i, x in enumerate(text.split("\n"))]
            want = [x for i, x in enumerate(lines) if x != NOT_SHOWN or lines[i - 1:i] != [NOT_SHOWN]]
            if (got := p._recorded(text).split("\n")) != want:
                bad.append(got)
        check(not bad, f"a phrase of a recorded page is read over the end of its line, a firm's name too ({bad[:3]})")


def in_a_moment(check) -> None:
    """No text takes the filter long, however it is made: it runs where the portal answers everybody. The texts are the
    filter's own words, each before a run of what may stand between two words of a phrase, and long texts of phrases
    that begin like one and do not end."""
    import signal
    def late(*_):
        raise TimeoutError
    was = signal.signal(signal.SIGALRM, late); bad: list[str] = []
    def read(p, what: str, text: str, seconds: float) -> None:
        # (what a recorded text says of a lease is asked only where a word of the subject stands in it)
        for f, t in ((p.clean_text, text), (p.typed, text), (p._recorded, text + " oil"), (p._remarked, text)):
            signal.setitimer(signal.ITIMER_REAL, seconds)
            try:
                f(t)
            except TimeoutError:
                bad.append(f"{f.__name__}: {what}")
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
    try:
        for mode in MODES:
            with _mode(mode) as p:
                said = " ".join(x.pattern for x in vars(p).values() if isinstance(x, re.Pattern))
                words = sorted(set(re.findall(r"[a-z]{4,}", re.sub(r"\\.", " ", said))))
                for w in words:
                    for gap in (" and", ", ", " or the", "s, "):
                        read(p, f"{w!r} and {gap!r} 30 times", w + gap * 30 + "x", 1)
                for part in ("a line crosses the tract for 5 ft (", "a gas pipeline (", "rents, ", "oil and gas and ",
                             "the 345 kV need; ", "data room: ", "all leases, ", "$1,200,000 at ", "- ", "oil, "):
                    read(p, f"{part!r} up to 20,000 characters", part * (20000 // len(part)), 1)
                check(len(words) > 300 and not bad, f"{mode}: no text of its {len(words)} own words takes it a second "
                                                    f"({bad[:4]})")
    finally:
        signal.signal(signal.SIGALRM, was)


def of_an_instrument(check) -> None:
    """A row of the clerk's index by its remarks, a tract's history by its lanes, and the runsheet's files."""
    def row(i: int, day: str, title: str, types: str) -> dict:
        return {"doc_id": i, "date_filed": day, "title": title, "index_types": types}
    lanes = {"Leases, assignments, pooling": [row(1, "1980", "", "OGL"), row(2, "1990", "Grazing lease", "SURF LSE")],
             "Minerals and royalty": [row(3, "1970", "MINERAL DEED", "MD"),
                                      row(4, "1975", "WARRANTY DEED WITH RESERVATION OF MINERALS", "WD")],
             "Conveyances of the land": [row(5, "1960", "WD", "WD"), row(6, "1985", "WD", "WD")]}
    with _mode("developer") as p:
        bad = [t for t in _REMARKS_OUT + _REMARKS_SHOWN if (p._remarked(p._recorded(t)) == t) == (t in _REMARKS_OUT)]
        check(not bad, f"the remarks of a clerk's row are read by their short forms ({bad})")
        rows = [{"type": t, "legal": {"Sec": "7", "Remarks": "LESS MIN"}, "legal_raw": "Sec 7 LESS MIN"}
                for t in ("WD", "PL EASE")]
        got = p.scrub_response({"instruments": rows}, "/api/records/tract/Bell/1/documents")["instruments"]
        check(got == [{"type": "WD", "legal": {"Sec": "7", "Remarks": NOT_SHOWN}, "legal_raw": NOT_SHOWN}, rows[1]],
              f"a deed's are said to be not shown, an easement's stay ({got})")
        got = p.scrub_response({"lanes": lanes}, "/api/archive/Martin/tract/1/history")
        check({k: [r["doc_id"] for r in v] for k, v in got["lanes"].items()}
              == {"Other leases and assignments": [2], "Conveyances of the land": [5, 4, 6]}
              and got["not_shown"] == {"lanes": 2} and "MINERALS" not in str(got),
              f"a tract's history names no instrument that its list leaves out, nor a lane for one ({got})")
        deed = ("WD WITH RESERVATION OF MINERALS", "WD", "conveys the land; reserves the minerals")
        rows = [{"id": i, "no": i, "type": t, "index_types": x, "filed": f"19{70 + i}-01-01", "effect": e}
                for i, (t, x, e) in enumerate((deed, ("", "OGL", "leases the minerals")), 1)]
        got = p.runsheet({"instruments": rows, "counts": {"documents": 2, "first_year": "1971", "last_year": "1972"}})
        one = got["instruments"][0]
        check(len(got["instruments"]) == 1 and one["type"] == f"WD (a part {NOT_SHOWN})" == one["type"]
              and one["effect"] == f"conveys the land; a part {NOT_SHOWN}" and got["not_shown"] == {"instruments": 1}
              and got["counts"] == {"documents": 1, "first_year": "1971", "last_year": "1971"},
              f"a runsheet prints of a type, and of what it does to the title, what the page prints ({got})")


def of_a_list(check) -> None:
    """Sentences by what they are about, and lists that are cut to their length: after what is left out, not before."""
    room = ("data room: 3 documents read (survey, title) — blocking: a lien (Title commitment) — material: {} — "
            "in the buyer's favour: {} — noted: a flood zone shown (Survey); a pipeline or power line crossing shown "
            "(Survey)")
    clean = "no recognised environmental conditions (Phase I environmental site assessment)"
    whole = room.format("an oil and gas lease of record (Title commitment)",
                        "a surface-use waiver on the minerals (Title commitment); " + clean)
    short = room.format("1 " + NOT_SHOWN, f"{clean}; 1 more {NOT_SHOWN}")
    why = [["Tier 1 on our list", 9], ["readiness too low", 8], ["the oil and gas lease", 7], ["score under 50", 6],
           ["residual land value too low", 5], ["too far from the road", 4], ["no water", 3]]
    todo = ["the 10 MW load at the fence", "why the readiness fell", "title (easements, access, minerals, liens)",
            "a plat"]
    with _mode("") as p:
        check(p.commonest(why, 5) == why[:5] and p.outstanding(todo, 2) == todo[:2],
              "the ordinary portal cuts its lists as they stand")
    for mode in MODES:
        with _mode(mode) as p:
            out = _TEXTS_OUT + (() if p.OILFIELD else _TEXTS_OUT_OIL)
            bad = [t for t in _TEXTS_SHOWN if p.clean_text(t) != t] + [t for t in out if p.clean_text(t) is not None]
            check(not bad, f"{mode}: a sentence is told or not by what it is about ({bad})")
            got = p.clean_text(whole)
            check(got == (whole if p.OILFIELD else short),
                  f"{mode}: the engine's sentence on the data room is read finding by finding ({got})")
            got = p.commonest(why, 1 + p.OILFIELD); told = [why[2]] * p.OILFIELD + [why[5]]
            rest = sum(n for _, n in why) - sum(n for _, n in told + ([why[6]]))
            check(got[:-1] == told and got[-1][0] == NOT_SHOWN and got[-1][1] == rest and p.named(got) == told,
                  f"{mode}: the commonest reasons are cut after those that are not shown, which are counted ({got})")
            got = p.outstanding(todo, 2)
            check(got == [todo[2] if p.OILFIELD else "title (easements, access, liens)", todo[3]],
                  f"{mode}: and so is what is still to do ({got})")
            files = [f"site/Bell/1/{name}.json" for name in ("power", "incentives", "aerial")]
            got = [p.scrub_response({"mw": 150}, "/api/" + x) for x in (*files[:2], "incentives/compare", files[2])]
            check(got == [{"why": p.NOT_PART}] * 3 + [{"mw": 150}],
                  f"{mode}: what a load that nobody asked for would cost is no part of it ({got})")
            asked = "50 acres; residual land value $2,000 an acre; near a road"
            line = {"authority": "Oil and Gas Division", "question": "a permit?", "summary":
                    "Access and permits — Oil and Gas Division: requested"}
            check(p.scrub(line) == line, f"{mode}: a request's line names the office that was asked ({p.scrub(line)})")
            got = p.scrub({"text": asked, "understood": ["50+ acres"], "power_facts": ["what 150 MW would cost"]})
            check(got == {"text": None, "understood": ["50+ acres"]},
                  f"{mode}: a search's sentence is given back whole or not at all ({got})")


# The head of records.js, run where app.js is this page's, then where it is an older one: at first, again in the same
# window, and where the browser keeps nothing for the page.
OLD_SCRIPT = """
const vm = require('vm'), kept = {}, out = [];
for (const [names, keeps] of [['const failed = 1;', 1], ['', 1], ['', 1], ['', 0]]) {
  const did = []; out.push(did);
  vm.runInNewContext(names + process.argv[1], {
    sessionStorage: keeps && {getItem: k => kept[k] || null, setItem: (k, v) => { kept[k] = v; }},
    fetch: (at, o) => ({then: next => { did.push(at, o.cache); next(); }}),
    location: {reload: () => did.push('opened again')}}); }
console.log(JSON.stringify(out));
"""


def of_the_files(check) -> None:
    """What stands in files that no page shows: the settings' example, a memo's own text, and the pages' scripts."""
    root = os.path.dirname(os.path.dirname(HERE))
    with open(os.path.join(root, "deploy", ".env.example"), encoding="utf-8") as fh:
        said = [x.rstrip("\n") for x in fh if re.match(r"\w+=\s*#", x)]
    check(not said, f"no setting left empty in deploy/.env.example takes the note beside it for its value ({said})")
    with tempfile.TemporaryDirectory() as own:
        rows = []
        for name, text in (("plain", "Water"), ("lens", "Water. The oilfield lens"), ("gone", "")):
            rows.append({"title": "Bell County 1 — property fact memo", "path": os.path.join(own, name + ".html")})
            if text:
                with open(rows[-1]["path"], "w", encoding="utf-8") as fh:
                    fh.write(text)
        for mode in MODES:
            with _mode(mode) as p:
                got = [os.path.basename(r["path"])[:-5] for r in p.told_memos(rows)]
                check(got == (["plain", "lens", "gone"] if p.OILFIELD else ["plain", "gone"]),
                      f"{mode}: a memo that holds the oilfield lens is the oilfield's, whatever its title ({got})")
    asks = []
    for name in ("app.js", "present.js", "records.js"):
        with open(os.path.join(HERE, "static", name), encoding="utf-8") as fh:
            asks += [f"{name}: {m}" for m in re.findall(r"(?<!\w)fetch\([^)]{0,40}", fh.read())]
    check(len(asks) == 3 and "fetch(path, o" in asks[0] and "/tx/counties.geojson" in asks[1]
          and "/static/app.js" in asks[2],
          f"every request of the pages but the county lines goes through the one that says its mode ({asks})")
    with open(os.path.join(HERE, "static", "records.js"), encoding="utf-8") as fh:
        head = fh.read().split("\nconst REC = ", 1)[0]
    out = subprocess.run([shutil.which("node") or "nodejs", "-e", OLD_SCRIPT, head], capture_output=True, text=True,
                         timeout=60)
    did = json.loads(out.stdout or "null")
    check(did == [[], ["/static/app.js", "reload", "opened again"], [], []],
          "an app.js that a browser kept from before it was told to ask is fetched anew, once "
          f"({did}{out.stderr[-300:]})")


# What the platform itself says of an offer, with its amount, and how much of it a presentation says.
_OFFERED = (
    ("Offer accepted at $1,500,003 on 2026-12-26: execute the purchase agreement, deposit the earnest money and start "
     "the feasibility period's clock", "Offer accepted on 2026-12-26: execute the purchase agreement"),
    ("Answer the counter at $2,345,678 of 2026-12-26 (the gap is +90% on our last figure)",
     "Answer the counter of 2026-12-26"),
    ("Letter of intent out at $1,234,567 since 2026-12-26: follow up before it expires",
     "Letter of intent out since 2026-12-26: follow up before it expires"),
    ("Due 2027-01-02: Answer the counter at $2,345,678 — Bell DEMO-1",
     "Due 2027-01-02: Answer the counter — Bell DEMO-1"))
# An alert as it was written, and what the developer and the oilfield mode say of it (None: as it stands).
_PAPER = "Title commitment on Bell 1: 1 blocking, 2 material — "
_ALERTS = (
    ("list_entered", "Bell 1 now meets “Tier 1 ranch land for lease”: 423 acres", None, None),
    ("list_left", "Bell 1 no longer meets “Mineral rights” (the tract or the data under it changed)", None, None),
    ("list_entered", "Bell 1 now meets “Ranches”: readiness 71", NOT_SHOWN, NOT_SHOWN),
    ("diligence", _PAPER + "a pipeline easement; a mineral reservation or severed mineral estate; an encroachment",
     _PAPER + f"a pipeline easement; an encroachment; 1 more {NOT_SHOWN}", None),
    ("diligence", _PAPER + "an oil and gas lease of record", _PAPER + "1 " + NOT_SHOWN, None),
    ("diligence", "Title commitment on Bell 1: read", None, None),
    ("search_read", "“Tier 1 ranch land” is read differently now: asked now: 300+ acres", None, None),
    ("search_read", "“Ranches” is read differently now: no longer asked: pipeline within 5 mi", NOT_SHOWN, None),
    ("watched", "Bell 1: a note: Tier 1 on our own list", NOT_SHOWN, NOT_SHOWN), ("rules", "", None, None))
# A tract's lines (made up in the words of their sources), by key: what each mode says of it.
_LINES = {
    "utilities": ("electric service: Demo Electric · no gas pipeline within 25 km · water: none",
                  "electric service: Demo Electric · water: none", None),
    "hazard_index": ("composite risk Relatively Moderate (score 91.1 of 100); not used in ACRE's scores",
                     *["composite risk Relatively Moderate (score 91.1 of 100)"] * 2),
    "leaking_tanks": ("a petroleum storage tank 0.4 mi of the centroid, its case closed", None, None),
    "property_line": ("the registers held here place on the tract 1 cemetery; within half a mile of its line 1 "
                      "registered fuel tank facility (0.2 mi)", None, None),
    "property_line_wells": ("the Railroad Commission's records place on the tract 2 oil or gas wellbores", "", None),
    "rainfall": ("an area-weighted estimate for the county from station data", None, None),
    "power": ("138 kV 0.2 mi away; hosting capacity 40 MW", "", ""),
    "mineral_sites": ("an active mine 3 mi away", "", None),
    "water_lines": ("Demo reclaimed pipeline 3.2 km · Demo treated water main 0.4 km", None, None)}


def in_both_modes(check) -> None:
    """What neither mode, or each in its own way, says of an offer, a tract's line, a figure's source and a memo."""
    import guest, memo, sitelines
    memos = [{"title": f"Bell County 1 — {end}"}
             for end in ("property fact memo", "oilfield fact memo", "LIKELY GO 71/100")]
    for mode in MODES:
        with _mode(mode) as p:
            said = [p.clean_text(t) for t, _ in _OFFERED]
            check(all(str(s).startswith(want) and not re.search(r"\$|%", str(s))
                      for s, (_, want) in zip(said, _OFFERED)),
                  f"{mode}: an offer's state is said without its amount ({said})")
            told = {k: p.line(k, t[0]) for k, t in _LINES.items()}
            want = {k: t[0] if t[1 + p.OILFIELD] is None else t[1 + p.OILFIELD] or None for k, t in _LINES.items()}
            check(told == want and p.lines_left_out({k: t[0] for k, t in _LINES.items()})
                  == list(want.values()).count(None),
                  f"{mode}: a tract's line is left out for what it is about, not for a word of its source's ({told})")
            whole = p.scrub({"lines": {k: t[0] for k, t in _LINES.items()}, "modeled": 1})
            check(whole == {"lines": {k: t for k, t in told.items() if t}},
                  f"{mode}: a tract's page is told each by its key ({whole})")
            heads = {k: t[0].split(" · ")[0] for k, t in _LINES.items()}
            items = p.scrub([{"key": k, "head": heads[k], "text": t[0]} for k, t in _LINES.items()])
            check({i["key"]: i["text"] for i in items} == whole["lines"]
                  and all(i["head"] and i["head"] == p.line(i["key"], heads[i["key"]]) for i in items),
                  f"{mode}: and on the water desk, its heading too, which stands over no empty text ({items})")
            row = {"key": "rainfall", "locator": None, "limitation": "not a score of the tract", "scope": "county",
                   "claim": _LINES["rainfall"][0]}
            risk = {**row, "key": "hazard_index", "limitation": "a national rating; not used in any score"}
            got = p.scrub([row, risk])
            check(got == [row, {**risk, "limitation": "a national rating"}],
                  f"{mode}: and so is its row of the evidence register, its limitation with it ({got})")
            placed = {k for _, _, keys in memo.FACT_SECTIONS for k in keys}
            lost = set(sitelines.LINES) - placed - p.OILGAS_KEYS - p._LINES_OUT - {"terrain"}
            check(not lost, f"{mode}: every other line has its place in the fact memo ({sorted(lost)})")
            typed = "Tier 1 on our own list"
            feed = [{"price": n, "source": s} for n, s in ((1.0, "a feed"), (2.0, typed))]
            fact = {"asking": 5.0, "asking_source": typed, "comps": feed}; got = p.sourced(fact)
            check(got == {**fact, "asking_source": NOT_SHOWN, "comps": [feed[0], {**feed[1], "source": NOT_SHOWN}]}
                  and fact["asking_source"] == feed[1]["source"] == typed,
                  f"{mode}: a price whose source is not shown stays, and says so, the feed's own rows as they were "
                  f"({got})")
            price = {"kind": "price", "authority": typed, "fields": {"price": 5.0, "per_acre": 1.0}}
            stage = {"kind": "stage", "authority": None, "fields": {"stage": "rejected", "reason": typed}}
            got = p.learned([price, stage])
            check(got == [{**price, "authority": NOT_SHOWN},
                          {**stage, "fields": {"stage": "rejected", "reason": NOT_SHOWN}}],
                  f"{mode}: so do a price and a reason in the workspace's file ({got})")
            got = [m["title"].split(" — ")[1] for m in p.told_memos(memos)]
            check(got == ["property fact memo", "oilfield fact memo"][:1 + p.OILFIELD],
                  f"{mode}: the memos listed are those that a presentation wrote, and not one that holds more ({got})")
            cut = [t for t in (guest.FILE, guest.DEAL, guest.MEMO) if p.clean_text(t) != t]
            check(not cut, f"{mode}: what a consultant is told of the part kept back stands whole ({cut})")


def of_a_text(check) -> None:
    """The lines that the platform writes of a person's work, and what a person typed in several boxes at once."""
    for mode in MODES:
        with _mode(mode) as p:
            said = [p.clean_text(t) for t in (
                "Investment model saved: 12.1% IRR, residual $2,000 an acre",
                "saved an investment model for Bell 1: 14% IRR",
                "The other side's last figure: $2,345,678 ($5,545 an acre) on 2026-12-26; the gap is +90%.",
                "3 offer(s) accepted at a median 5,545 an acre", "12 likely go, 3 likely no-go",
                "develop and sell lots 71/100")]
            check(said == ["Investment model saved", "saved an investment model for Bell 1",
                           "The other side's last figure is of 2026-12-26.", "3 offer(s) accepted", None, None],
                  f"{mode}: a line of the log or the next step is told without its figure or its verdict ({said})")
            got = p.typed({"afy": 5, "kind": "well", "note": "ask the office; residual land value $2,000 an acre"})
            check(got == {"afy": 5, "kind": "well"},
                  f"{mode}: an answer in several boxes is shown box by box, each whole or not at all ({got})")
            said = [p.asks(letter, "Can you serve the tract?") for letter in (
                "Dear sir or madam: Can you  serve the tract? Thank you.", "Dear sir or madam: Can you serve it?", "")]
            check(said == [True, False, True],
                  f"{mode}: a letter whose question was typed anew takes the question with it ({said})")
            rows = p.alerts_told([{"kind": k, "text": t, "search": "Tier 1 land"} for k, t, _, _ in _ALERTS])
            want = [{"kind": k, "text": t if told[p.OILFIELD] is None else told[p.OILFIELD], "search": "Tier 1 land",
                     **({} if told[p.OILFIELD] is None else {"left_out": ["text"]})} for k, t, *told in _ALERTS]
            check(rows == want and p.scrub({"alerts": rows})["alerts"] == want,
                  f"{mode}: an alert names its search whole, and a paper's findings one by one ({rows})")
            read = {"understood": ["50+ acres", "pipeline within 5 mi"],
                    "ignored": ["mineral", "mill", "a mill beside the pipeline and a pond"]}
            got = [p.unsaid(read), p.scrub({"profile": read})["profile"]["ignored"]]
            check(got == ([{}, read["ignored"]] if p.OILFIELD else [{"understood": 1, "ignored": 2}, ["mill"]]),
                  f"{mode}: a search says how much of its sentence is not shown, and tells each part whole or not at "
                  f"all ({got})")


def of_a_paper(check) -> None:
    """What the developer mode does with the words of an instrument that it lists."""
    term, kept = "the lease is for a term of five years", "reserving one-half of the minerals"
    with _mode("developer") as p:
        rows = [{"type": "Grazing lease", "text": term}, {"type": "WD", "text": term},
                {"type": "RESTRICTIONS SAMPLE OAKS UNIT 2", "class": "pooling", "chip": "Pooling"},
                {"type": "WD", "title": "WARRANTY DEED WITH RESERVATION OF MINERALS", "text": kept,
                 "fractions_as_written": ["one-half"],
                 "reading": {"fractions_as_written": ["1/2"], "land": "Section 1"}}]
        got = p.scrub_response({"documents": rows}, "/api/records/tract/Bell/1/documents")["documents"]
        check(got == [rows[0], {**rows[1], "text": NOT_SHOWN}, {**rows[2], "chip": "Other"},
                      {"type": "WD", "title": f"WARRANTY DEED (a part {NOT_SHOWN})", "text": NOT_SHOWN,
                       "reading": {"land": "Section 1"}}],
              "a grazing lease speaks of its term, a deed that names a lease does not, a subdivision's Unit 2 is no "
              f"pooled unit, and a passage that is not shown leaves neither its title nor its fraction ({got})")
        got = [p.page_told(on, words) for on, words in (
            ([{"index_types": "OGL"}], "a gate"), ([{"type": "WD"}], "a well of oil"), ([], "a well of oil"),
            ([], "a gate"), ([{"title": None}], "a gate"))]
        check(got == [False, True, False, True, True],
              f"a page goes by the instruments on it, and by its own words where they have no name ({got})")
        head = "key,value_as_written,normalized\r\n"; land = "land,all of Section 1,640\r\n"
        file = f"{head}reservation,{kept},0.5\r\n{land}"
        got = [p.desk_csv(file, {"type": t}) for t in ("WD", "OGL", "PL EASE")]
        check(got == [f"{head}reservation,{NOT_SHOWN},\r\n{land}", None, file],
              "and so does a paper's file: a deed's marked, its figure left out, a lease's none, an easement's whole "
              f"({got})")


def of_a_rule(check) -> None:
    """The questions on a county's rules: one key in every mode, so that an answer is found again, and in a presentation
    the rule's name in words."""
    import research
    lots = [{"water_source": water, "sewer_source": "ossf_septic"} for water in ("individual_well", "public_water_ccn")]
    gates = [{"path": path, "value": value, "status": "UNVERIFIED"} for path, value in (
        ("lot_size_rules[0].min_acres", 1.0), ("lot_size_rules[1].min_acres", 1.0),
        ("impervious_cover_rules[0].max_pct", 20), ("platting.preliminary_plan_required", None))]
    asked = {}
    for mode in ("", *MODES):
        with _mode(mode) as p:
            site = {"county": "Bell", "gates": {"load_bearing": p.named_lots(gates, {"lot_size_rules": lots}) if mode
                                                else gates}}
            asked[mode] = {x["key"]: x["question"] for x in research.unknowns(site) if x["component"] == "gates"}
    check(len(asked[""]) == 4 and all(set(a) == set(asked[""]) for a in asked.values()),
          f"a question on a county's rule keeps its key whichever portal asks it ({[len(a) for a in asked.values()]})")
    check(not re.search(r"\bNone\b", str(asked)) and all(len(set(a.values())) == 4 for a in asked.values()),
          "no two are asked in the same words, and one without a figure prints no “None”")
    for mode in MODES:
        said = " | ".join(asked[mode].values())
        check(not re.search(r"\w_\w|\[\d", said) and "Impervious cover, maximum (%): 20" in said,
              f"{mode}: a rule is asked by its name in words ({said[:200]})")


def of_the_switch(check) -> None:
    """ACRE_PRESENTATION as it may be written: a mode, nothing, or a slip, which must not start the portal with its
    scores."""
    got = {}
    for asked in ("developer", "1", "On", " oilfield ", "", "off", "0", "dev", "oil", "yes"):
        with mock.patch.dict(os.environ, {"ACRE_PRESENTATION": asked}):
            try:
                got[asked] = runpy.run_path(os.path.join(HERE, "present.py"))["MODE"]
            except SystemExit as e:
                got[asked] = "stops" if "developer or oilfield" in str(e.code) else f"stops with {e.code}"
    check(list(got.values()) == ["developer"] * 3 + ["oilfield"] + [None] * 3 + ["stops"] * 3,
          f"a presentation that is misspelt stops the portal, and says how it is written ({got})")


def _apart(script: str, what: str, check) -> dict:
    """What a script answers in its last line, run in a process of its own: its throwaway stores stand in the suite's
    own folder, which goes at the end however the script ended, and what it would ask outside is refused here."""
    from smoke_portal import NO_OUTSIDE
    env = {**os.environ, **NO_OUTSIDE, "TMPDIR": os.path.dirname(os.environ["ACRE_INDEX"])}; said = ""
    try:
        r = subprocess.run([sys.executable, "-B", "-c", script], cwd=HERE, env=env, capture_output=True, text=True,
                           timeout=300)
        said = (r.stderr or r.stdout)[-600:]; return json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError, subprocess.TimeoutExpired) as e:
        check(False, f"{what} can be read ({said or e})")
    return {}


def watched(check) -> None:
    """What a saved search's runs tell of, by either portal and by the monitor (WATCH)."""
    if not (d := _apart(WATCH, "the saved searches' runs", check)):
        return
    turns = d["turns"]; told = [(t["on"], t["how"], len(t["told"])) for t in turns if t["told"]]
    check(not told, "no run tells of a tract that did not move, whichever portal ran the search last and whoever ran "
                    f"it ({told})")
    check([t["first"] for t in turns if t["how"] == "page"] == [[True, True], [True, True], [False, False]]
          and all(t["listed"] in ([], [30, 1]) for t in turns),
          "each portal's first run of a search is its first, and a search saved with a map area keeps to it")
    check(all(("listed" in n, "tier1" in n) == (t["on"], not t["on"]) for t in turns for n in t["shown"]),
          f"and the page shows the counts of its own last run ({turns[-1]['shown']})")
    check(sorted(x.split(" ")[0] + x.split(" ")[2] for x in d["moved"]) == ["list_entered:T03", "list_left:GONE"],
          f"a tract that comes onto the list or leaves it is told once ({d['moved']})")
    check(d["turned"] == [[], []], f"the same tracts filed in another order are the same list ({d['turned']})")
    check(d["once"] == [2, 0], "a run that read its search before another run told of a tract does not tell of it "
                               f"again ({d['once']})")
    check(d["renewed"] == [[], ["T05"]], "a run reads the index as it is, not the answer kept from a search of a few "
                                         f"minutes ago ({d['renewed']})")
    back = [x.split()[1] for x in d["back"] if "“county”" in x]
    check(back == ["T05"], f"and so does a pass of the monitor ({d['back']})")
    check(d["passed"] == [0, 1, ""], f"the monitor's pass, a process of its own, ends cleanly ({d['passed']})")
    said = [[" ".join(re.findall(r"\d+ (?:meet it|listed|qualified|Tier 1)$|\d+ (?:meet it|qualified)(?= )", x))
             for x in t["lines"]] for t in turns if t["how"] == "monitor"]
    want = [["30 meet it 30 listed", "1 meet it 1 listed"] if on else ["30 qualified 25 Tier 1",
                                                                      "1 qualified 1 Tier 1"]
            for on in (False, True, False, True)]
    check(all(sorted(x) == sorted(w * 2) for x, w in zip(said, want)) and len(said) == 4,
          f"the monitor says what the list holds, in its pass and in its status ({said[-1]})")
    check(not any(t["own"] for t in turns), "where a run is kept is no part of the page's answer "
                                            f"({[t['own'] for t in turns]})")
    check(d["pushed"][0] == [["4"], [], "Cooke", "Cooke"],
          "a tract pushed off a list that is cut at its limit has not left it, and the run says how far it compared "
          f"({d['pushed'][0]})")
    check(d["pushed"][1] == [[], ["4"], "Cooke", None],
          "and past the county that the last list was cut in, nothing is told of a tract that it could not hold "
          f"({d['pushed'][1]})")
    first, both, day, last = d["notes"]
    check("ACRE_PRESENTATION=developer" in str(first[0]) and "in a presentation" in str(last[1])
          and [first[1], *both, *day, last[0]] == [None] * 6,
          "a monitor that was started for the other portal alone is said on the page of the searches and on the "
          f"data's, and one of the portal's own may run once a day ({d['notes']})")
    check(d["never"][0] is None and "has not run yet" in d["never"][1]
          and "with ACRE_PRESENTATION=developer" in d["never"][1],
          "that no monitor has run at all is said on the data's page alone, and how a presentation's is started "
          f"({d['never']})")
    asked = ["50 acres or more in Bell county with mineral rights", "at least 50 acres in Bell county"]
    check(d["others"] == [[1, asked, [["mineral rights"], []]]] * 3,
          "a search that reads as another customer's is answered with its own sentence and what was not read of it "
          f"({d['others']})")
    check(d["before"] == [[None, [], 1, ["listed", "matched"]], [2, ["matched", "qualified", "tier1"], None, []],
                          [3, [], None, []]],
          f"a store from before keeps each portal's last run in its own place ({d['before']})")
    oilfield, developer = d["archives"]; deed = [["land", "all of Section 1"], ["note", "the oil and gas lease"]]
    check([f[0] for f in oilfield["files"]] == [200, 200] and oilfield["files"][0][1] == deed
          and developer["files"] == [[200, [deed[0], ["note", NOT_SHOWN]]], [409, []]],
          f"a deed's file marks its passage on oil and gas, a lease's is refused ({developer['files']})")
    check(developer["pages"] == [t if n in (0, 1, 4, 5) else None for n, t in enumerate(oilfield["pages"])]
          and None not in oilfield["pages"] and len(set(oilfield["pages"])) == 6,
          "a page of the archive opens where an instrument that is listed stands on it, and one in no instrument by "
          f"its own words ({developer['pages']})")
    check(oilfield["found"] == [["v1#p3", "v1#p4"], None] and developer["found"] == [[], {"other_pages": 2}],
          f"and a search lists the pages that open, and counts the rest ({developer['found']})")
    check(oilfield["history"] == [["v1:d0001", "v1:d0002"], None]
          and developer["history"] == [["v1:d0001"], {"lanes": 1}],
          "a tract's history leaves out what the county's index calls a lease, though it is headed an agreement "
          f"({developer['history']})")
    deeds = ["v2:d%04d" % n for n in range(451, 471)]; pages = ["v2#p%d" % n for n in range(451, 476)]
    check([p[0] for p in developer["past"]] == [deeds, pages, deeds[1:2], deeds]
          and [p[1] for p in developer["past"]] == [{"docs": 450, "other_pages": 450}] * 2 + [{"other_pages": 450},
                                                                                              {"items": 450}],
          "an archive's search and its review list are cut to their length after what is left out, not before "
          f"({developer['past']})")
    check([len(p[0]) for p in oilfield["past"]] == [20, 25, 1, 20] and not any(p[1] for p in oilfield["past"])
          and not set(deeds) & set(oilfield["past"][0][0]),
          f"and the oilfield's are the archive's own ({oilfield['past']})")
    whole = "Tier 1 land"
    check(d["drawn"] == [[409, True, whole]] * 3 + [[200, False, whole]] * 2 + [[200, False, None]],
          "a form that was opened in one mode is not saved in another, where its blanks would be taken for what was "
          f"typed ({d['drawn']})")
    *reads, signed_out = d["reads"]
    check([code for code, _ in reads] == [409] * 4 + [200] * 2 and signed_out == 200
          and all("another mode" in why and why.count("open the page again") == 1 and "saved" not in why
                  for _, why in reads[:4]),
          "nor does a page of another mode read, or a link on it open a file, what the mode does not show: it says to "
          f"open the page again, and it can still sign out ({d['reads']})")
    check([r[0] for r in oilfield["refused"]] == [404, 200] and [r[0] for r in developer["refused"]] == [409, 409]
          and all("presentation" in r[1] for r in developer["refused"]),
          "the picture of such a page is refused, and so is the file of checks, each with the reason "
          f"({developer['refused']})")
    (code, said), (went, rest) = d["away"]; rest = json.loads(rest) if went == 200 else {}
    check(code == 502 and "did not answer" in said,
          f"a survey search says why it failed when the Commission's map does not answer ({code}: {said})")
    check(rest.get("counts", {}).get("abstracts") == 1 and len(rest["notes"]) == 1
          and "parcel layer did not answer" in rest["notes"][0],
          f"and still names the abstracts where only the parcel layer is silent ({went}: {rest.get('notes')})")
    check(d["loops"] == ["beside it"] * 2, "while the desk's search waits for a map, the portal answers everyone else "
                                           f"({d['loops']})")
    (term, _), (words, notes), (code, why, logged) = d["bare"]
    check("S01" in term and "S02" not in term, f"the desk finds an instrument by any word of its entry ({term})")
    check(not words and len(notes) == 1 and "no page reader" in notes[0],
          f"on a host without a page reader, a search of the pages' words says that none was read ({notes})")
    check(code == 501 and "PyMuPDF" in why and "CSV" in why and not logged,
          f"and a runsheet that cannot be written as a PDF says why, and is not logged as made ({code}: {why})")
    kept = d["kept"]; own = [k for k in kept if k[0].startswith("/static/")]
    bare = [k[0] for k in kept if not re.search(r"\?v=[0-9a-f]{10}$", k[0])]
    check(len(own) >= 5 and bare == ["/static/app.js"] and all(k[1] == 200 for k in kept)
          and all(k[2:] == ["no-cache", 304] for k in own),
          "the page asks for each of its scripts but app.js by its contents, and a browser asks again before it uses "
          f"one ({kept})")
    one, two, again, back = (n[0] for n in d["named"])
    check(one != two == again and back == one and all(n[1] == "/static/none.css" for n in d["named"]),
          "so one that an upgrade has changed has another address, and one that it has not keeps its own "
          f"({d['named']})")


def one_tract(check) -> None:
    """What the three portals say of one tract, whose typed texts each mode shows whole or says are not shown."""
    if not (d := _apart(TRACT, "what the three portals say of one tract", check)):
        return
    plain, *shown = d["modes"]; heron, ferry, walnut, zone = PARTS
    n = {k: len(v) for k, v in plain["whole"].items()}
    check(plain["cut"] == [] and min(n[k] for k in (heron, ferry, walnut)) > 15 and n[zone] and plain["late"]
          and not plain["marked"],
          f"the ordinary portal tells each text that a person typed whole, in many places ({n})")
    letters = ("/requests body", "/api/searches name")       # (a letter is shown whole, and so is a search's own name)
    for mode, a in zip(MODES, shown):
        dev = mode == "developer"; hidden = (heron, ferry) if dev else (ferry,)
        check(a["cut"] == [], f"{mode}: nothing tells such a text with a phrase cut out of it ({a['cut']})")
        got = {t: sorted(set(a["whole"][t]) - set(letters)) for t in hidden}
        check(not any(got.values()) and a["marked"] > 20 and len(a["whole"][walnut]) > 15
              and a["whole"][zone] == plain["whole"][zone],
              f"{mode}: one that is not shown is said to be so wherever it stands ({got}, {a['marked']} marked)")
        check(not a["late"] if dev else a["late"] == plain["late"],
              f"{mode}: a reason is judged by the whole of it, and not by its beginning ({a['late']})")
        total = [n + m for n, m in zip(a["listed"], a["not_shown"])]
        check(total == plain["listed"] and all(a["not_shown"][:3]) and a["to_do"] == plain["to_do"] == 14,
              f"{mode}: the register's rows, the questions and each section's lines, with those said to be not shown, "
              f"are the ordinary portal's ({a['listed']} and {a['not_shown']} of {plain['listed']})")
        def source(x: str) -> str:
            return x if not any(t in x for t in hidden) else ", ".join([NOT_SHOWN] + [walnut] * (walnut in x))
        want = [[kind, source(x), v] for kind, x, v in plain["values"]]
        check(a["values"] == want and [v for *_, v in want] == [True, False, True, False],
              f"{mode}: a price says that its source is not shown, and is verified by the one on file ({a['values']})")
        check(a["utility"] == [1, [0.0, 0.0], None, [], []] and plain["utility"][3:] == [["Mossy"], ["2029"]],
              f"{mode}: of a utility's answer the knowledge page keeps that it came, and when ({a['utility']})")
        check(a["heard"] == [[zone, NOT_SHOWN], [NOT_SHOWN if dev else heron]],
              f"{mode}: and of the others', that a part is not shown ({a['heard']})")
        check(len(plain["routes"]) == 3 and a["routes"] == [],
              f"{mode}: the list of the portal's routes names none that is refused ({a['routes']})")
        check(a["sale"] == plain["sale"] and len(a["sale"]) == 2 and all("closed sale" in x for x in a["sale"]),
              f"{mode}: a closed sale is told as one, and as no arithmetic of the platform's ({a['sale']})")
        check(a["scored"] == plain["scored"] and len(a["scored"]) > 8 and a["engine"] == plain["engine"]
              and heron in str(a["engine"]),
              f"{mode}: a re-scoring works from what is on file, and stores what the ordinary portal's does "
              f"({a['engine']})")
        check(a["outcome"] == plain["outcome"] == ["pipeline"],
              f"{mode}: the workspace's file says where an outcome was learned, the deals' pipeline ({a['outcome']})")
    developer, oilfield = (a["room"] for a in shown)
    end = f"covenants or deed restrictions (Title commitment); an encroachment (Title commitment); 2 more {NOT_SHOWN}"
    check(len(developer) == 2 and all(x.endswith(end) for x in developer) and len(oilfield) == 2
          and set(oilfield) < set(plain["room"]),
          "of the data room's findings each is told by itself, and those left out are counted "
          f"({developer}, {oilfield})")
    check(d["line"].endswith("The clerk: received — " + NOT_SHOWN),
          f"what a write answers says of a hidden text that it is not shown ({d['line']})")
    check(d["paper"] == [["received", "unknown", True], "dict", ["received", "received", True], "dict",
                         ["verified", "verified", True]],
          f"a question whose paper is in the data room can be answered, and its answer verified ({d['paper']})")
    same, before, *log = d["again"]
    check(same and not before and len(log) == 1 and log[0].endswith("the answer on file corrected"),
          f"the log tells of an answer that was corrected, and not of one that was saved as it stood ({d['again']})")
    check(all(code == 409 and "changed after the page was opened" in why for code, why in d["after"])
          and len(d["after"]) == 2 and d["on_file"] == [{"status": "received", "response": "two"}],
          f"an answer that was changed after the page was opened is not verified from it ({d['after']})")


def held(stage, check, modes=MODES) -> None:
    """The rules, then side by side each mode in the browser, one tract in every mode and a saved search's runs: each
    waits for a portal or a process of its own most of its time. (One after the other, until 2026-12-27, they took
    eight and a half of the thirty minutes that CI has for everything.)"""
    print("presentations"); rules(check); a_line = threading.Lock(); rooms: list[Room] = []

    def told(cond, msg: str) -> None:
        with a_line:
            check(cond, msg)

    def read(room: Room) -> None:
        t = time.time()
        try:
            room.run()
        except Exception as e:                               # (what breaks off in a thread would end there unheard)
            told(False, f"{room.mode}: the browser's part broke off: {type(e).__name__}: {str(e)[:300]}")
        with a_line:
            print(f"  ({room.mode} read in {time.time() - t:.0f} s)")
    try:
        for mode in modes:
            rooms.append(Room(mode, stage, told))
        beside = [threading.Thread(target=read, args=(room,), daemon=True) for room in rooms]
        for thread in beside:
            thread.start()
        one_tract(told); watched(told)
        for thread in beside:
            thread.join()
    finally:                                                 # a run that is stopped leaves no portal and no browser
        for room in rooms:
            room.st.close()


if __name__ == "__main__":
    import smoke_portal as SP                                # the stage, and the suite's index and throwaway stores
    SP.stoppable(); SP.T.make_index(); held(SP.Stage, SP.check, [m for m in sys.argv[1:] if m in MODES] or MODES)
    print(f"{SP._fails} presentation smoke check(s) failed" if SP._fails else "presentation smoke passed")
    sys.exit(1 if SP._fails else 0)
