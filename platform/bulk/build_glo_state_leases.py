#!/usr/bin/env python3
"""The State's own oil and gas leases as the General Land Office maps them → data/oil/glo_state_leases.json.gz.

    python3 platform/bulk/build_glo_state_leases.py [--no-download]

WHAT. The General Land Office (GLO) leases the minerals the State owns: under land it sold with the minerals kept
back, under its agencies' land, under rivers, and under highways and county roads. Its public map draws the land under
the leases it keeps: those of now (layer 1) and those that no longer hold it (layer 11), with the lease's dates, acres,
royalty and bonus. Few that ended before 2000 are kept (206 of the 8,234 past leases with a day of ending filed), and
none is of University Lands (land type 99 in the legend), which the University leases itself. A lease that gave up a
part of its land is drawn on both layers, 548 of the 18,844 numbers on 2026-12-26, with every figure the same on each
drawing: so leases are counted by number, not by drawing. Two things in it are on no other public record here:

  * WHAT PRIVATE LEASES PAID. Natural Resources Code, Sec. 32.201(b)(1), on oil and gas under a highway or other road
    the State owns: "In instances where the adjoining land is covered by an existing oil and gas lease currently in
    effect, the royalty, bonus, and rental shall be identical to those amounts contained in the lease covering the
    adjoining land or, in the event there is more than one lease covering adjoining land, shall be no less favorable to
    the state than the most favorable of such leases." The GLO's Guidelines for Leasing State or County Roads (revised
    05/2026) say it as "The State and County receive the highest bonus and royalty of any adjacent leases to the ROW",
    and the "going rate" where those beside it are held by production. So a road lease (kind "road") tells of the leases
    beside it, most of them private. On this map, beside the 24 road leases made since 2009 within ten metres of another
    lease then in effect (free royalty land left out, where what is filed is the royalty the State kept, not the
    lease's), the royalty is no less than the best of those on 19 of 22, and the bonus on 12 of 21: the nine lower ones
    lie beside leases made one day to 30 months before. Where the land beside it is not leased the terms are bid for, at
    no less than an eighth and $10 an acre (Secs. 32.1072 and 32.1073).
  * WHOSE THE MINERALS ARE, by the land type filed with each lease and the GLO's legend to its map (LEGEND_URL, read
    2026-12-26). 07 is Relinquishment Act land, sold with a mineral classification between 1895 and 1931: the State owns
    the minerals, and whoever owns the surface leases them as its agent for half of the bonus, rental and royalty (GLO,
    Guidelines for Leasing Relinquishment Act Lands, revised 5/13/2025). 08 is Free Royalty Land, sold with a royalty
    kept (Secs. 51.054 and 52.131). The rest the State leases itself: 04 School Land Fee, 12 Escheat Lands and 19
    Surface and All Minerals Acquired, whose surface the legend has as the State's too; 15 Upland tracts sold with all
    minerals reserved; 16 Surface Sold / Partial Minerals Reserved and 18 Surface and Part Minerals Acquired, where it
    owns a part of them, on 18 with the surface; 14 Gifts and 13 Judgments; and AGENCIES, the land of its prisons, parks
    and other agencies.
    The legend has all of the surface and the minerals of 13 and 14 as the State's "unless otherwise noted". But 40 of
    the 44 leases of land won by judgment pay it under a sixteenth, as the owner of a part of a unit is paid, and the
    one lease of a gift is typed "Upland Part Minerals": so a part is allowed for on both, and nothing is said of their
    surface. Of its agencies' land the legend does not say how much of the minerals is the State's, and 15 of the 39
    leases on park land typed 59 pay under a sixteenth too.
    A lease that has ended keeps the type of its day, and some of that land has been sold since. One still in force when
    the State sold the surface has been typed anew: 41 of the 648 leases typed 15 alone, the land sold after June 15,
    1973, are older than that.

WHO MADE A LEASE OF RELINQUISHMENT ACT LAND. The surface owner, as the State's agent: typed "RAL", or not typed at all;
two typed "Free Royalty" on land typed 07 and nothing else are read so too (MF067072 and MF112644, both filed at an
agent's half). Where that agency is forfeited, no owner is found, or the owner is the lessee, the State makes the lease
and the owner has no part in what it pays (Natural Resources Code, Secs. 52.175, 52.186 and 52.190; one who was not to
be found and comes forward within two years has half of the royalty): 85 leases of such land are typed "Upland Fee" or
"52.190". More are the State's own and not typed so. 98 leases of the owners' types are filed at over 15 percent, as a
State's half would be of a royalty over 30, and 62 of those are dated on a day with three or more leases of the State's
own making, as 79 of the 85 are and 255 of the 6,578 filed at a half since 1985. Those 62 are read as the State's
(state_days). Of the 36 others nothing says who made them; nor whether the 34 filed at about an eighth before 1979 are
filed at the half. An eighth was the usual whole for long, and the State's own leases, at a sixth until 1973 and a fifth
until 1978, went to a quarter, of which an eighth is the half, only in 1979 (a quarter is filed on 3 of the 89 of 1970
to 1978 and on 14 of the 25 of that year). half is None there, and no bonus is told by their total.

HOW IT IS READ. Both layers of the GLO's own map server, 500 drawings a page, each page kept as served under
data/water/raw/glo_state_leases/ (git-ignored) and the whole held to the count the layer gives and then to the numbers
of the drawings it holds, so that a lease that came or went between two pages is not missed. The server drops many a
connection: a page is asked for under the network rule (three more times at most) and a page that still does not come
is asked for in halves. The pages gather in a folder of their own, which takes the last reading's place once it is
whole, and once every field's values are of the form known here (FORMS): an answer with its dates or figures written
another way would read as leases without them, and is refused before anything is written. A run begun that day or the
day before goes on from the pages it holds, and the reading is dated by the day it was begun.

NAMES ARE NEVER ASKED FOR. The layers also hold the lessee, the lessor, the field's name, a comment and the depth
clauses as written, which quote wells by name. FIELDS leaves every one of them out, so none is ever sent, and a page
with a field that was not asked for is refused.

KEPT. For each drawing: the number, whether the land drawn is under the lease now, the land type and the kind of lease,
its status and the date of it, its date, the end and the length of its primary term, its gross and net acres and those
of the drawing; of a lease on the layer of now also the undivided share of the minerals it holds and the acres it holds
where they are other than it was made for (THE ACRES OF NOW, below); the royalty on oil and on gas, whether that and the
bonus were filed as the State's half, the bonus an acre, whether it is limited to depths and which, its counties and a
point inside the drawing; and the drawing itself, to about a metre, for the land types above and for every lease of the
last ten years that the State made, under a road or a river too, or an owner made as its agent. Of the 15,784 numbers
kept 13,961 are leases, 1,799 are roads, riverbeds and shares of the minerals filed as unleased, and 24 are agreements
that give the State a share of production.

LEFT OUT are the leases under bays, lakes and the Gulf (3,083 drawings on 2026-12-26); those that carry nothing, no
number, land type or date (44); and those drawn over five kilometres outside of every county they are filed in (13, up
to 825 km off, one of them the newest lease about Fort Stockton): the drawing is wrong or the county is, and the map
does not say which.

THE DRAWING AND THE ACRES. Of the leases drawn once on the land types above 8,214 of 10,035 are drawn to within a tenth
of the acres they are filed for, the middle one to 1.9 percent. 347 are drawn over half as large again, the middle one
of them filed for 21 acres and drawn over 114: some of an acre or two, or of an undivided few, over a whole section.
A lease that has given up land since may still be drawn whole. All of these figures are kept, and the line says so where
they lie that far apart.

THE BONUS. The layers give a total, on 16,582 of the 18,844 numbers, and a figure an acre on 3,274; 0 is one not given.
The total is held to the acres it was paid on, the net acres filed when the lease was made: of 98 leases that have
given up over a tenth of them since and give both figures, the figure an acre goes with those acres on 83 and with the
acres of now on 8. 9,673 leases, most of them made before 2009, file no net acres of that day: those of now stand for
them where they are its gross acres too, and 624 totals have no acres to go with.
  Where the net acres of that day are the fewer, as on leases of undivided shares, the figure an acre goes with them on
264 of the 338 leases that give both, and with the gross on 12. But a total that is no round hundred and is a whole or a
half dollar for each of the gross acres, to the cent, and not of the net, was paid on the gross, by the look of it: of
the nine such that file a figure an acre too it goes with the gross on 8. None is kept for the 21 that file none.
  On the State's own land, rivers and roads the total is the whole bonus: over those acres it is the figure an acre on
1,043 of the 1,065 leases that give both, and of the 151 leases of a tabulated sale that are found among its tracts by
county and acreage 149 are at a high bid of it (platform/qa/glo_leases_check.py, 2026-12-26). Where the two disagree the
total holds for a lease sold at a sale, and no bonus is kept for another.
  On a lease that an owner made as the State's agent the total is the State's half. The GLO's lease form gives the
amount "To the State of Texas" on a line of its own and then: "The total bonus consideration paid represents a bonus of
... dollars per acre, on ... net acres"; and the figure an acre is twice the total over the acres on 610 of the 798 that
give both. On 88 it equals it and on 20 it is less, 96 of these 108 dated from November 2021 to September 2023 and 2
since: a habit of filing, for the State's part an acre is on them what it is on the leases of the other form nearby (17
of the 108 have one within 3 miles and 200 days, the middle one at 1.00 of it; 47 within 5 miles and a year, 0.94),
where the whole would be twice it. So the bonus kept is the figure an acre where it is twice the State's half, to a
tenth, and twice the half where the figure is that half; where it is neither, as on 70, nothing says which is right and
none is kept. Twice is the most it can have been: the guidelines hold the State's part to be no less than the owner's,
who may waive or put off theirs.
  None is kept under $1 an acre or over $50,000, nor of ten dollars or less for a whole lease. Two leases sold at sales
carry the bonus and the acres, to the hundredth, of another tract of the same day, over which the other lease is drawn
and they are not (MF122056 and MF122313): their acres and bonus are not kept.

THE ROYALTY of a lease an owner made is the State's half too: an eighth on 594 of the 662 dated since 2021, for a lease
at a quarter. It is kept as filed, with half set. Over a half (8) it is a slip, and none is kept. Where the State makes
the lease of such land itself the royalty filed is the whole, a quarter on 81 of the 85 typed so. Since September 1985
no bid under an eighth may be accepted for a road (Sec. 32.1072), and beside a leased tract its lease has that lease's
royalty (Sec. 32.201(b)(1)), seldom less than an eighth: 23 filed for less may give a part of it, and none is kept of
them.

A SHARE, AND THE ACRES OF NOW. Owners of undivided shares lease them one by one, each lease drawn over the whole tract.
The layers' mark for it does not tell them: 1,057 of the 1,826 leases that carry it, and both acreages, are filed for as
many net acres as gross, to 5 percent. So a lease is read as one of a share where its net acres are under 95 percent of
its gross; and both as they stand now, for a lease that has given up land files the net acres it has left beside the
gross acres it was made for, and those two make no share of anything (holds()). The gross acres of now are filed for
3,081 of the 5,719 leases kept of that layer. Where they are not and the net acres of now are more than the lease was
made for, it has grown and they stand for both; where less than nine tenths of its first acres are drawn, the acres
drawn stand for the gross.
  A lease that is drawn over its net acres, to a tenth, and over no more than eight tenths of its gross ones holds all
of what is drawn, for a share is drawn over the whole tract. One that carries no mark and is not filed as made for a
share has kept a part of the land, its net acres, and not a share of it. On land where the State may own but a part of
the minerals (PARTIAL) the net acres may be that part, and that is not said.
  The leases bear it out where several hold one tract: of the 116 sets of them that are all read as shares the shares
add up to one, to two hundredths, in 54; read by the acres each was made for, in 40 of 113.

WHAT IT IS NOT. The GLO's drawing, of which it says that it "makes no representations or warranties regarding the
accuracy or completeness of the information" and that its layers "do not purport to depict or establish boundaries
between private and public land". Not a title opinion, not a survey, and not an offer: what a lease paid is not what
another would.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import county_shapes                                               # noqa: E402
import restpull                                                    # noqa: E402
from arcgis_pull import query                                      # noqa: E402
from counties import ROSTER                                        # noqa: E402
from netrule import Refused                                        # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "glo_state_leases")
OUT = os.path.join(ROOT, "data", "oil", "glo_state_leases.json.gz")
VERSION = "glo-state-leases-3"
SERVICE = "https://gisweb.glo.texas.gov/arcgis/rest/services/Rebuild/EnergyResources/MapServer"
PAGE_URL = "https://www.glo.texas.gov/land/gis-maps-and-data"
LAYERS = {1: True, 11: False}                                       # the layer: whether its land is leased now
FIELDS = ("OBJECTID", "LEASE_NUMBER", "LEASE_STATUS", "LEASE_STATUS_DATE", "EFFECTIVE_DATE", "PRIMARY_TERM_END_DATE",
          "PRIMARY_TERM_YEAR", "BONUS_AMOUNT", "BONUS_AMOUNT_PER_ACRE", "ORIGINAL_GROSS_ACRES", "ORIGINAL_NET_ACRES",
          "CURRENT_GROSS_ACRES", "CURRENT_NET_ACRES", "LEASE_TYPE", "UNDIVIDED_INTEREST", "ALL_DEPTHS", "DEPTH_FROM",
          "DEPTH_TO", "LEASE_ROYALTY_GAS", "LEASE_ROYALTY_OIL", "LAND_TYPE", "COUNTY")
PAGE, LEAST, PAUSE = 500, 50, 3.0                          # drawings a page, the least asked for, seconds between
MIN = {1: 6000, 11: 10000}                                         # fewer than this is not the whole layer
LEGEND_URL = "https://gisweb.glo.texas.gov/webpage/GISWebLegend.pdf"                     # the key to the land types
AGENCIES = ("31", "34", "50", "51", "52", "55", "59", "60", "61", "62", "63", "64")     # prisons, parks and others
OUTLINED = ("07", "08", "04", "12", "13", "14", "15", "16", "18", "19", *AGENCIES)     # the State has minerals in these
PARTIAL = {"13", "14", "16", "18", *AGENCIES}                 # and in these it may have but a part of them
RECENT_YEARS = 10                                             # a road's or a river's lease so new is outlined as well
SEA = ("02", "03", "05")                                      # bays, lakes and the Gulf: no parcel lies there
TOLERANCE_M = 1.0
FIRST_YEAR = 1917                                             # one lease is dated January 1, 1901; the next is of 1920
LEAST_USD, MOST_USD = 1, 50_000                               # an acre: a bonus outside them is not believed
NAMED_USD = 10                                                # "ten dollars and other consideration": named, not paid
LEAST_BID_USD = 10                                            # an acre: the least the State leases its minerals for
AGREE = 0.1                                                   # two figures of one bonus agree to a tenth, or one is off
HALF = 0.15                                                   # a royalty over it is the whole one, not the State's half
EIGHTH = 0.12                                                 # about an eighth, before OLD: the half, or the whole
OLD = "1979-01-01"                                            # since then the State's own leases are at a quarter
STATE_DAY = 3                                                 # so many leases of its own on one day: it was leasing
ROADS_LAW = "1985-09-01"                                      # since then no lease under a road is let under an eighth
LEAST_ROAD = 0.1249
MOST_HALF = 0.5                                               # an agent's lease files none over it: 0.9375 is a slip
SHARE = 0.95                                                  # net acres under this of the gross: an undivided share
LESS = 0.9                                                    # drawn over less of its first acres: it gave some up
ALONE = 0.8                                                   # drawn over so little of its gross acres: its net alone
DEEPEST_FT = 30_000                                                # deeper than any well here: a slip of the keys
SHALLOWEST_FT = 500                                                # none is to so little: two "to 100 ft" hold laterals
ODD = 0.01                                                         # so much of a reading in no known form: refused
ASTRAY_M = 5_000                                                   # a county's road runs along its line, not beyond
PLACES = ("number", "active", "land", "kind", "status", "status_date", "dated", "term_end", "term_months",
          "gross_acres", "net_acres", "acres_now", "drawn_acres", "share", "oil", "gas", "half", "bonus", "depths",
          "depth_from", "depth_to", "counties", "lat", "lon", "rings")
_KINDS = (                                                         # the GLO's lease type, as it begins: our word for it
    ("HROW", "road"), ("RAL HROW", "road"), ("RAL Unleased", "unleased share"), ("RAL", "relinquishment act"),
    ("52.190", "state land"), ("Free Royalty", "free royalty"), ("Upland", "state land"),
    ("River Fee", "river"), ("32.207", "unleased"), ("52.076", "unleased"), ("52.154", "unleased"),
    ("32.206", "unleased"),
    ("Bay", "bay"), ("Gulf", "gulf"), ("Unit", "agreement"), ("MPAA", "agreement"), ("CRA", "agreement"),
    ("Court", "judgment"), ("TDCJ", "agency"), ("TPWD", "agency"), ("DADS", "agency"), ("A&M", "agency"),
    ("SBVI", "agency"), ("TYC", "agency"), ("TXDot", "agency"), ("THC", "agency"), ("TWC", "agency"),
    ("Midwestern", "agency"), ("Commun", ""))                      # a lease in a federal unit: by its land
SOLD = ("state land", "river", "agency")                            # leased by sealed bid, at the sales
ITS_OWN = (*SOLD, "road", "bay", "gulf")                            # what the State leases itself
_BY_LAND = {"07": "relinquishment act", "08": "free royalty", "01": "river", "56": "road", "65": "road",
            "13": "judgment", **dict.fromkeys(("04", "12", "14", "15", "16", "18", "19"), "state land"),
            **dict.fromkeys(AGENCIES, "agency")}
ENDED = ("Expired", "Terminated", "Released", "Cancelled", "Forfeited", "Withdrawn", "Inactive")
STATUSES = ("Producing", "Active", "Unitized", "Held by Production", "Shut-in", "Suspended", "Extended", "Pending",
            "Expiration Pending", "Termination Pending", "Litigation Hold", "Expired", "Terminated", "Released",
            "Cancelled", "Forfeited", "Withdrawn", "Inactive", "Status Not Available")
_DAY, _FIGURE, _SHARE = r"\d{1,2}/\d{1,2}/\d{4}", r"\d*\.?\d+", r"[01]?\.\d+|[01]"
_DEPTHS = r"\d+(\.\d*)?( ; (\d+(\.\d*)?)?)*"
FORMS = {                                   # the form of a field's values, and the least part of a layer to give one
    "LEASE_NUMBER": (r"MF?\d+\w*", 0.9), "LEASE_STATUS": ("|".join(STATUSES), 0.9), "LEASE_STATUS_DATE": (_DAY, 0.9),
    "EFFECTIVE_DATE": (_DAY, 0.9), "PRIMARY_TERM_END_DATE": (_DAY, 0.8), "BONUS_AMOUNT": (_FIGURE, 0.7),
    "PRIMARY_TERM_YEAR": (r"\d+ years?, \d+ months?, \d+ days?", 0.9), "BONUS_AMOUNT_PER_ACRE": (_FIGURE, 0.04),
    "ORIGINAL_GROSS_ACRES": (_FIGURE, 0.9), "ORIGINAL_NET_ACRES": (_FIGURE, 0.2), "CURRENT_GROSS_ACRES": (_FIGURE, 0.2),
    "CURRENT_NET_ACRES": (_FIGURE, 0.7), "LEASE_TYPE": ("(" + "|".join(re.escape(w) for w, _k in _KINDS) + ").*", 0.3),
    "UNDIVIDED_INTEREST": ("(?i)yes|no", 0.8), "LAND_TYPE": (r"\d\d( ; \d\d)*", 0.9), "DEPTH_TO": (_DEPTHS, 0.03),
    "ALL_DEPTHS": ("(All Depths Save and Except|Allow All Depths|Specified Depths)( ; .*)?", 0.4),
    "DEPTH_FROM": (_DEPTHS, 0.03), "LEASE_ROYALTY_GAS": (_SHARE, 0.9), "LEASE_ROYALTY_OIL": (_SHARE, 0.9)}


def _page_path(raw: str, layer: int, offset: int) -> str:
    return os.path.join(raw, f"l{layer}_{offset:05d}.json")


def _checked(d: dict, fields: tuple = FIELDS) -> list[dict]:
    """A page's drawings, refused where it holds a field that was not asked for: a name could be in it."""
    got = d.get("features") or []
    more = {k for f in got for k in (f.get("attributes") or {})} - set(fields)
    if more:
        raise SystemExit(f"the layer answered with {len(more)} field(s) that were not asked for; nothing is kept")
    return got


def _begun(part: str) -> str:
    """The day the reading in the folder was begun: today, in an empty one, where none was begun since yesterday."""
    path, today = os.path.join(part, "begun.json"), _dt.date.today()
    try:
        with open(path, encoding="utf-8") as fh:
            day0 = _dt.date.fromisoformat(json.load(fh)["begun"])
    except (OSError, ValueError, KeyError, TypeError):
        day0 = None
    if day0 is None or not 0 <= (today - day0).days <= 1:
        shutil.rmtree(part, ignore_errors=True)
        os.makedirs(part)
        day0 = today
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"begun": day0.isoformat()}, fh)
    return day0.isoformat()


def fetch(raw: str = RAW, layers=LAYERS, fields: tuple = FIELDS, least=MIN, check=None) -> dict:
    """Both layers, page by page, and the note beside them: into a folder of their own, and into raw once whole. For
    other layers than the leases' (build_glo_units.py) give theirs, their fields, the fewest drawings that are the
    whole of each, and in check what refuses an answer of another form, as usable() does."""
    part = raw + ".part"
    note: dict = {"service": SERVICE, "fields": list(fields), "retrieved": _begun(part), "counts": {}}
    for layer in layers:
        url = f"{SERVICE}/{layer}"
        n = int(query(url, {"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"])
        note["counts"][str(layer)] = n
        offset, size = 0, PAGE
        while offset < n:
            path = _page_path(part, layer, offset)
            if not os.path.exists(path):
                time.sleep(PAUSE)
                try:
                    d = query(url, {"where": "1=1", "outFields": ",".join(fields), "returnGeometry": "true",
                                    "outSR": "4326", "geometryPrecision": "6", "orderByFields": "OBJECTID",
                                    "resultOffset": offset, "resultRecordCount": size, "f": "json"}, timeout=120)
                except Refused:
                    raise
                except RuntimeError:
                    if size // 2 < LEAST:
                        raise
                    size //= 2                                     # the server could not send so many: ask for half
                    continue
                if not _checked(d, fields):
                    raise SystemExit(f"layer {layer} stopped at {offset:,} of the {n:,} it counts; run again to go on")
                with open(path + ".part", "w", encoding="utf-8") as fh:
                    json.dump(d, fh)
                os.replace(path + ".part", path)
            with open(path, encoding="utf-8") as fh:
                offset += len(_checked(json.load(fh), fields))
    with open(os.path.join(part, "note.json"), "w", encoding="utf-8") as fh:
        json.dump(note, fh, indent=1)
    try:
        got, _note = held(part, layers, fields, least)             # refused here, the last reading still stands
        for layer, feats in got.items():                           # a lease that came or went between two pages
            ids = query(f"{SERVICE}/{layer}", {"where": "1=1", "returnIdsOnly": "true", "f": "json"})["objectIds"]
            if set(ids or ()) != {f["attributes"]["OBJECTID"] for f in feats}:
                raise SystemExit(f"layer {layer} changed while it was read; nothing is kept, run again")
    except SystemExit:
        shutil.rmtree(part, ignore_errors=True)                    # and the next run begins a new one
        raise
    (check or usable)(got, note["retrieved"])                      # refused here, both stand: the new one in its folder
    last = raw + ".last"
    shutil.rmtree(last, ignore_errors=True)
    if os.path.isdir(raw):
        os.rename(raw, last)
    os.rename(part, raw)
    shutil.rmtree(last, ignore_errors=True)
    return note


def held(raw: str = RAW, layers=LAYERS, fields: tuple = FIELDS,
         least=MIN) -> tuple[dict[int, list[dict]], dict]:
    """({layer: its drawings}, the note), from the pages on disk, each layer held to its own count, none twice."""
    try:
        with open(os.path.join(raw, "note.json"), encoding="utf-8") as fh:
            note = json.load(fh)
    except FileNotFoundError:
        raise SystemExit("no whole reading is on disk: run without --no-download") from None
    out: dict[int, list[dict]] = {}
    sha = hashlib.sha256()
    for layer in layers:
        n, got, offset = int(note["counts"][str(layer)]), [], 0
        while offset < n:
            with open(_page_path(raw, layer, offset), "rb") as fh:
                body = fh.read()
            sha.update(body)
            page = _checked(json.loads(body), fields)
            if not page:
                break
            got += page
            offset += len(page)
        ids = {f["attributes"]["OBJECTID"] for f in got}
        if n < least[layer] or len(got) != n or len(ids) != n:
            raise SystemExit(f"layer {layer}: {len(got):,} drawings on disk, {len(ids):,} of them distinct, against "
                             f"the {n:,} it counts (at least {least[layer]:,} expected); nothing is written")
        out[layer] = got
    note["sha256"] = sha.hexdigest()
    return out, note


def _text(v) -> str:
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ")).strip()


def day(v) -> str | None:
    """A date filed as month/day/year, as ISO; None for none, and for one no lease can have."""
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", _text(v))
    if not m:
        return None
    try:
        d = _dt.date(int(m[3]), int(m[1]), int(m[2]))
    except ValueError:
        return None
    return d.isoformat() if FIRST_YEAR <= d.year <= _dt.date.today().year + 15 else None


def number(v) -> float | None:
    """A figure filed as text; None where it is missing or nought, which here is a figure not given."""
    try:
        x = float(_text(v))
    except ValueError:
        return None
    return x if x > 0 else None


def months(v) -> int | None:
    """The primary term in months, from "3 years, 0 months, 0 days"; None where it is nought, or not whole months."""
    m = re.fullmatch(r"(\d+) years?, (\d+) months?, 0+ days?", _text(v))
    n = int(m[1]) * 12 + int(m[2]) if m else 0
    return n or None


def marked(a: dict) -> bool:
    """Whether the lease carries the mark of an undivided interest, which is filed as "Yes" and as "YES"."""
    return _text(a["UNDIVIDED_INTEREST"]).lower() == "yes"


def paid_on(a: dict) -> float | None:
    """The acres a lease's bonus was paid on: the net acres filed when it was made, or the gross where they are fewer.
    Most leases made before 2009 file no net acres of that day, and the net acres now are fewer where it has given up
    land since: they stand for it only where they are the gross acres of that day, to 2 percent."""
    gross, net, now = (number(a[k]) for k in ("ORIGINAL_GROSS_ACRES", "ORIGINAL_NET_ACRES", "CURRENT_NET_ACRES"))
    if net:
        on = min(net, gross or net)
    elif now and gross:
        on = now if abs(now / gross - 1) <= 0.02 else None
    else:
        on = now or (None if marked(a) else gross)
    total = number(a["BONUS_AMOUNT"])
    if total and gross and on and on < SHARE * gross and not number(a["BONUS_AMOUNT_PER_ACRE"]):
        if abs(total - round(total, -2)) > 1 and evenly(total, gross) and not evenly(total, on):
            return None                                             # paid on the gross acres, by the look of it
    return on


def evenly(total: float, acres: float) -> bool:
    """Whether a total is a whole or a half dollar for each of the acres, to the cent."""
    each = round(2 * total / acres) / 2
    return abs(total - each * acres) <= max(0.011, total * 1e-6)


def holds(a: dict, drawn: float, partial: bool) -> tuple[list[float] | None, float | None]:
    """(the undivided share that a lease in force holds, as its net and its gross acres, None where it holds the whole;
    the gross acres it holds, where they are other than it was made for): THE ACRES OF NOW, above. drawn: the acres
    drawn for it; partial: the State may own but a part of the minerals there, and the net acres may be that part."""
    first, net0, now, net = (number(a[k]) for k in ("ORIGINAL_GROSS_ACRES", "ORIGINAL_NET_ACRES",
                                                    "CURRENT_GROSS_ACRES", "CURRENT_NET_ACRES"))
    if not now and net and first:                                   # no gross acres now, as of most older leases: more
        now = net if net > first else drawn if drawn < LESS * first else None       # than it had, or those drawn
    net = net or net0 and net0 * (now / first if now and first else 1)              # none now: as great a part as then
    other = now if now and first and abs(now / first - 1) > 0.02 else None
    gross = other or first or now
    if not net or not gross or net >= SHARE * gross:
        return None, other
    if other in (None, drawn) and abs(net / drawn - 1) <= AGREE and drawn <= ALONE * (first or gross):
        return None, net                                            # the land drawn is its net acres: it holds it all
    if marked(a) or (net0 and first and net0 < SHARE * first):
        return [net, gross], other
    return None, other if partial else net


def halved(agent: bool, oil: float | None, dated: str | None) -> bool | None:
    """Whether what is filed of a lease is the State's half of it (THE ROYALTY, above); None where nothing says."""
    if not agent:
        return False
    return None if oil and (oil > HALF or oil >= EIGHTH and dated and dated < OLD) else True


def bonus(total: float | None, an_acre: float | None, acres: float | None, half: bool | None,
          sold: bool) -> float | None:
    """The whole bonus an acre (THE BONUS, above), or None. half: the total is the State's half, None where nothing says
    whether it is. sold: the lease was sold by sealed bid."""
    total = total if total and total > NAMED_USD else None
    if total and (half is None or an_acre and not acres):
        return None                                                 # two figures, and nothing to hold one to the other
    each = total / acres if total and acres else None
    if not each or not an_acre:
        got = each * (2 if half else 1) if each else an_acre
    elif half:
        got = (an_acre if abs(an_acre / each / 2 - 1) <= AGREE else
               2 * each if abs(an_acre / each - 1) <= AGREE else None)
    elif abs(an_acre / each - 1) <= AGREE or sold and each >= LEAST_BID_USD:
        got = each
    else:
        got = None
    return round(got, 2) if got and LEAST_USD <= got <= MOST_USD else None


def copied(leases: list[dict]) -> set[str]:
    """The numbers of the leases sold by sealed bid that carry another's figures: two of one day with one bonus and one
    acreage, and that acreage is what the one is drawn over and nowhere near what the other is. Of whole acres it does
    not tell: one bidder's like bids on like tracts, as eight sections of 640 acres on April 5, 2011, are no slip."""
    drawn: dict[str, float] = {}
    same: dict[tuple, set] = {}
    for r in leases:
        drawn[r["number"]] = drawn.get(r["number"], 0) + r["drawn_acres"]
        if r["kind"] in SOLD and r["bonus"] and r["net_acres"] and r["net_acres"] % 1:
            same.setdefault((r["dated"], r["bonus"], r["net_acres"]), set()).add(r["number"])
    out = set()
    for (_day, _usd, acres), numbers in same.items():
        fits = {n: drawn[n] / acres for n in numbers}
        if any(abs(x - 1) <= 0.1 for x in fits.values()):
            out |= {n for n, x in fits.items() if not 2 / 3 <= x <= 1.5}
    return out


def kind(lease_type, land: list[str]) -> str:
    """Our word for the kind of lease: by the GLO's lease type, or where it gives none, as for most past leases, by the
    land type; "other" for what neither says."""
    t = _text(lease_type)
    word = next((w for start, w in _KINDS if t.startswith(start)), "other") if t else ""
    return word or next((_BY_LAND[x] for x in land if x in _BY_LAND), "other")


def depths(a: dict) -> tuple:
    """(whether the lease covers all depths, some, or it is not said; from; to): the two in feet where the depths it
    covers are given as one pair. "All Depths Save and Except" gives the depths left out, so none is kept there. One
    filed for all depths and for some holds all of them on a part of its land, and nothing says on which."""
    t = _text(a["ALL_DEPTHS"])
    words = {x.strip() for x in t.split(";") if x.strip()}
    said = None if not t else "some" if "Allow All Depths" not in words else "all" if len(words) == 1 else None
    ends = [_text(a[k]) for k in ("DEPTH_FROM", "DEPTH_TO")]
    if t != "Specified Depths" or not all(re.fullmatch(r"\d+(\.\d+)?", x) for x in ends):
        return said, None, None
    top, bottom = map(float, ends)
    return (said, top, bottom) if top < bottom and SHALLOWEST_FT <= bottom <= DEEPEST_FT else (said, None, None)


def _shape(rings: list) -> tuple:
    """(a lease's shape, in the metres its acres are taken in, None without one; its rings drawn to TOLERANCE_M)."""
    import numpy as np
    import shapely
    ps, kept = [], []
    for r in rings:
        a = np.asarray(r, dtype=float)
        if len(a) < 4:
            continue
        x, y = _TO().transform(a[:, 0], a[:, 1])
        p = shapely.Polygon(np.c_[x, y])
        ps.append(shapely.make_valid(p))
        q = shapely.get_coordinates(p.simplify(TOLERANCE_M))
        lon, lat = _BACK().transform(q[:, 0], q[:, 1])
        kept.append([[round(float(i), 5), round(float(j), 5)] for i, j in zip(lon, lat)])
    if not ps:
        return None, []
    g = ps[0]
    for p in ps[1:]:
        g = g.symmetric_difference(p)                              # Esri's rings: one inside another is a hole in it
    return None if g.is_empty else g, kept


def _outline(rings: list) -> tuple:
    """((lat, lon) of a point inside, the rings drawn to TOLERANCE_M, the acres drawn) of a lease's shape; None without
    one."""
    g, kept = _shape(rings)
    if g is None:
        return None, [], None
    c = g.representative_point()
    lon, lat = _BACK().transform(c.x, c.y)
    return (round(float(lat), 6), round(float(lon), 6)), kept, float(f"{g.area / 4046.8564224:.6g}")


def _astray(at: tuple, counties: list[str]) -> bool:
    """Whether the point lies over ASTRAY_M outside of every county the lease is filed in."""
    far = [county_shapes.distance_m(c, at[1], at[0]) for c in counties]
    return bool(far) and all(x is not None and x > ASTRAY_M for x in far)


_PROJ: dict = {}


def _TO():
    if "to" not in _PROJ:
        import pyproj
        _PROJ["to"] = pyproj.Transformer.from_crs(4326, 3083, always_xy=True)
        _PROJ["back"] = pyproj.Transformer.from_crs(3083, 4326, always_xy=True)
    return _PROJ["to"]


def _BACK():
    _TO()
    return _PROJ["back"]


def counties(a: dict) -> list[str]:
    """The counties a drawing is filed in; a name the roster does not know stops the build."""
    named = [c.strip() for c in _text(a["COUNTY"]).split(";") if c.strip()]
    unknown = [c for c in named if c not in ROSTER]
    if unknown:
        raise SystemExit(f"{len(unknown)} county name(s) the roster does not know, {unknown[0]!r} first; nothing is "
                         "written")
    return named


def state_days(layers: dict[int, list[dict]]) -> set[str]:
    """The days on which the State made STATE_DAY leases of its own or more, by the GLO's types for them: its sales, and
    the days it leases roads."""
    made: dict[str, set] = {}
    for feats in layers.values():
        for f in feats:
            a = f["attributes"]
            d = day(a["EFFECTIVE_DATE"])
            if d and kind(a["LEASE_TYPE"], [x.strip() for x in _text(a["LAND_TYPE"]).split(";")]) in ITS_OWN:
                made.setdefault(d, set()).add(_text(a["LEASE_NUMBER"]))
    return {d for d, numbers in made.items() if len(numbers) >= STATE_DAY}


def parse(layers: dict[int, list[dict]], read: str) -> tuple[list[dict], dict]:
    """(the drawings kept, those of land under lease now first and each by its lease's date; what was left out and
    why), of the layers as read on that day."""
    out, left = [], {"under a bay, a lake or the Gulf": 0, "no lease number": 0, "no outline": 0,
                     "drawn outside its counties": 0}
    recent = f"{int(read[:4]) - RECENT_YEARS}{read[4:]}"
    leasing = state_days(layers)
    filed, whole = [], {}
    for layer, feats in layers.items():
        for f in feats:
            a = f["attributes"]
            land = [x.strip() for x in _text(a["LAND_TYPE"]).split(";") if x.strip()]
            t = _text(a["LEASE_TYPE"])
            if t == "Free Royalty" and land == ["07"]:
                t = ""                                             # such land is leased by the State's agent, or by it
            k = kind(t, land)
            if k in ("bay", "gulf") or land and all(x in SEA for x in land):
                left["under a bay, a lake or the Gulf"] += 1
                continue
            name = _text(a["LEASE_NUMBER"])
            if not name:                                           # these carry no land type, term or date either
                left["no lease number"] += 1
                continue
            at, rings, drawn = _outline((f.get("geometry") or {}).get("rings") or [])
            if at is None:
                left["no outline"] += 1
                continue
            named = counties(a)
            if _astray(at, named):
                left["drawn outside its counties"] += 1
                continue
            gross = number(a["ORIGINAL_GROSS_ACRES"]) or number(a["CURRENT_GROSS_ACRES"])
            net = number(a["ORIGINAL_NET_ACRES"]) or number(a["CURRENT_NET_ACRES"])
            said, top, bottom = depths(a)
            agent = k == "relinquishment act" and t.startswith("RAL") or not t and land == ["07"]
            oil, gas = (x if x and (x <= MOST_HALF if agent else x < 1) else None for x in (
                number(a["LEASE_ROYALTY_OIL"]), number(a["LEASE_ROYALTY_GAS"])))
            dated, end = day(a["EFFECTIVE_DATE"]), day(a["PRIMARY_TERM_END_DATE"])
            if agent and (oil or 0) > HALF and dated in leasing:
                agent = False                                      # filed whole, on a day the State was leasing: its
                k = "state land" if "07" in land else kind("", land)
            if k == "road" and (dated or "") >= ROADS_LAW and (oil or 1) < LEAST_ROAD:
                oil = gas = None
            half = halved(agent, oil, dated)
            drawn_too = k in (*SOLD, "road", "relinquishment act") and (dated or "") >= recent
            filed.append(a)
            if LAYERS[layer]:
                whole[name] = whole.get(name, 0) + drawn
            out.append({
                "number": name, "active": LAYERS[layer], "land": land, "kind": k,
                "status": _text(a["LEASE_STATUS"]) or None, "status_date": day(a["LEASE_STATUS_DATE"]),
                "dated": dated, "term_end": end if end and end > (dated or "") else None,
                "term_months": months(a["PRIMARY_TERM_YEAR"]), "gross_acres": gross, "net_acres": net,
                "acres_now": None, "drawn_acres": drawn, "share": None,
                "oil": oil, "gas": gas, "half": half,
                "bonus": bonus(number(a["BONUS_AMOUNT"]), number(a["BONUS_AMOUNT_PER_ACRE"]), paid_on(a), half,
                               k in SOLD),
                "depths": said, "depth_from": top, "depth_to": bottom,
                "counties": named, "lat": at[0], "lon": at[1],
                "rings": rings if drawn_too or any(x in OUTLINED for x in land) else None})
    others = copied(out)
    for r, a in zip(out, filed):
        if r["number"] in others:
            r.update(gross_acres=None, net_acres=None, bonus=None)
        elif r["active"]:
            r["share"], r["acres_now"] = holds(a, whole[r["number"]], bool(PARTIAL & set(r["land"])))
    out.sort(key=lambda r: (not r["active"], r["dated"] or "", r["number"]))
    return out, left


def usable(layers: dict[int, list[dict]], read: str) -> tuple[list[dict], dict]:
    """What parse() makes of the layers, refused where the answer has taken another form than FORMS: a field that few
    drawings give any longer, or values of it that are none it had; and where many a drawing has no outline or lies
    outside of its counties. An answer so changed would else be read as leases without a date, a royalty or a bonus."""
    formed(layers, FORMS)
    leases, left = parse(layers, read)
    placed(left, layers)
    return leases, left


def placed(left: dict, layers: dict[int, list[dict]]) -> None:
    """Refused where many a drawing has no outline, or lies outside of its counties."""
    lost, drawn = left["no outline"] + left["drawn outside its counties"], sum(map(len, layers.values()))
    if lost > ODD * drawn:
        raise SystemExit(f"{lost:,} of {drawn:,} drawings have no outline or lie outside of their counties; nothing is "
                         "written")


def formed(layers: dict[int, list[dict]], forms: dict) -> None:
    """Refused where a field that few drawings give any longer, or values of it are none it had."""
    for layer, feats in layers.items():
        for field, (form, least) in forms.items():
            given = [x for x in (_text(f["attributes"].get(field)) for f in feats) if x]
            odd = sum(1 for x in given if not re.fullmatch(form, x))
            if len(given) < least * len(feats) or odd > ODD * len(given):
                raise SystemExit(f"layer {layer}: {field} is given on {len(given):,} of {len(feats):,} drawings, on "
                                 f"{odd:,} of them in no form known here; nothing is written")


def build(raw: str = RAW, do_download: bool = True, out: str = OUT) -> dict:
    if do_download:
        fetch(raw)
    layers, note = held(raw)
    leases, left = usable(layers, note["retrieved"])
    by: dict[str, int] = {}
    for r in leases:
        key = f"{r['kind']}, {'leased now' if r['active'] else 'past'}"
        by[key] = by.get(key, 0) + 1
    meta = {
        "version": VERSION,
        "source": "Texas General Land Office, Energy Resources map service: the land under its oil and gas leases now "
                  "(layer 1) and the land no longer under one (layer 11)",
        "url": SERVICE, "page": PAGE_URL, "legend": LEGEND_URL, "retrieved": note["retrieved"],
        "built": _dt.date.today().isoformat(),
        "sha256": note["sha256"], "counts": note["counts"],
        "leases": len({r["number"] for r in leases}), "drawings": len(leases), "left_out": left,
        "by_kind": dict(sorted(by.items(), key=lambda t: -t[1])),
        "outlined": sum(1 for r in leases if r["rings"]), "simplified_m": TOLERANCE_M, "fields": list(PLACES),
        "road_terms": "Natural Resources Code, Sec. 32.201(b)(1): where the land beside a road is leased, the State's "
                      "lease of the minerals under the road carries a royalty, bonus and rental no less than the best "
                      "of the leases beside it",
        "is_not": "the General Land Office's drawing, which it says does not establish boundaries between private and "
                  "public land: not a title opinion, and what one lease paid is not what another would",
    }
    mb = restpull.write(out, {"meta": meta, "leases": [[r[k] for k in PLACES] for r in leases]})
    print(f"{meta['leases']:,} leases in {len(leases):,} drawings, {meta['outlined']:,} of them outlined → "
          f"{os.path.relpath(out, ROOT)} ({mb:.1f} MB)")
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--no-download", action="store_true", help="build from the pages already on disk")
    args = ap.parse_args(argv)
    meta = build(do_download=not args.no_download)
    for k, n in meta["by_kind"].items():
        print(f"  {n:6,}  {k}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
