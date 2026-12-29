#!/usr/bin/env python3
"""The Railroad Commission's usable-quality water protection depths, well by well, from the Full Wellbore file
→ data/water/protection_depths.json.gz.

    python3 platform/bulk/build_protection_depths.py [--fetch] [--file PATH] [--downloaded YYYY-MM-DD]

SOURCE. RRC's "Full Wellbore" data set (Data Sets Available for Download, ASCII or EBCDIC, weekly), laid out in the Oil and
Gas Well Bore System Magnetic Tape User's Guide (wba091, "Last updated May 20, 2019", sha256 71891d48dede8a82…). The file
is a hierarchy of 247-byte records keyed by their first two bytes. A root record (01) carries a well's API number — the
county code at positions 3-5 and the unique number at 6-10 — and the records after it, up to the next root, are that
well's segments. Segment 11, WBFRESH, "Well Bore Usable Quality Water Protection" (recurring, 30 bytes), gives one
interval a record:

    3-5    WB-FRESH-WATER-CNTR             the interval's counter
    6-13   WB-TWDB-DATE                    CCYYMMDD: "date of letter from Texas Department of Water Resources which
                                           indicates depths at which water needs to be protected"
    14     WB-SURFACE-CASING-DETER-CODE    'Y': "field rules are in effect"
    15-18  WB-UQWP-FROM                    "depth at top of interval where usable quality water is found"
    19-22  WB-UQWP-TO                      "depth of bottom of interval in same zone where usable quality water is found"

THE DOWNLOAD. The builder was written from the manual on 2026-10-30, when RRC's download server (mft.rrc.texas.gov)
refused the cloud session. On 2026-11-08 the server answered it, and --fetch downloads the file through the public link
the Data Sets page gives for the Full Wellbore (ASCII): the link's page lists dbf900.txt.gz with its date, and the file
streams from the page's own form. Its stated length must arrive and the gzip stream must read to its end, or nothing
replaces the last download; a 403 or 407 is never retried. The page also lists an uncompressed dbf900.txt dated
2022-04-23, which is not this week's file and is not read. A file placed by hand under data/water/raw/rrc_wellbore/
(git-ignored) is read as is, a .zip or .gz unpacked. A file that does not read as the manual says — no root record
first, or interval fields that are not digits — is refused with its counts, never misread. So is one that stops short
of the state (whole, below): RRC's file of 2026-12-24 ended after county 417.

WHAT THE FILE OF 2026-11-07 HELD (downloaded 2026-11-08): 30,010,580 records, 1,214,063 well bores and 817,947 WBFRESH
records, every one 22 bytes and every interval's top 0, so each runs from the surface to its bottom. 239,119 have a bottom
of 0, with or without a letter date; they are counted and not kept, and 79,148 wells have nothing else. 88,325 repeat
another of the same well exactly and are kept once. Of those with a depth, 194 carry a letter date that is no calendar
date (19010000, 19940300) and 11 one before 1919, the Railroad Commission's first oil and gas conservation rules, or after
the download (19000201, 20660324): the interval is kept, undated. 457,763 wells carry intervals, letters dated
1922-04-29 to 2026-10-01; 456,987 are placed, with 489,726 intervals: 133,167 at a surface hole from layer 9 (172,416
features, 171,663 wells), 323,814 at their own position in the file (below) and 6 at a bottom spot; 776 have no
position. Its plugging records (read 2026-11-12): 484,723 W-3s on 475,633 well bores and 1,728,101 plug records. The
latest W-3 of 445,491 bores reports plugs, and that of 30,142 more reports none; of the 440,210 of those bores their own
records say are gone (below), 431,070 are placed (17,331 at a surface hole, 413,730 at their own position and 9 at a
bottom spot), 9,140 have no position, and 365,084 of the placed give the depth of usable water. 503 W-3 dates are no
calendar date, and the record's other date stands where it has one.

WHAT IS KEPT, per well with a WBFRESH interval: the 8-digit API number (county code and unique number); each interval's
top, bottom, letter date and field-rule flag; and a position — the surface hole, where the surface casing and so the
protection depth is set. A horizontal or directional well's surface hole is read from layer 9 of the RRC GIS viewer
("Horiz/Dir Surface Locations", every feature, held to the layer's own count): its bottom spot can lie a mile or more
from the pad. Any other well sits at its own position in the file (below), else at its bottom spot in
data/water/rrc_wellbores.json.gz, which for a vertical well lies under the surface hole. Only the root and WBFRESH
records and that position are read for them: no operator, lease or well name is.

THE BORE'S OWN POSITION (protection-depths-6, 2026-11-12). Segment 13, WBNEWLOC, "Well Bore New Location"
(non-recurring), gives the well bore's location in the file itself:

    133-142  WB-WGS84-LATITUDE    S9(3)V9(7): "LOCATION OF WELL ACCORDING TO SYSTEM OF SPHERICAL COORDINATES OF THE
                                  EARTH WHICH RUN EAST AND WEST"
    143-152  WB-WGS84-LONGITUDE   S9(3)V9(7): "... WHICH RUN NORTH AND SOUTH"

each read with its sign over-punched in the last character, as the wells store reads them (oil_sources.signed7), the
longitude taken west. It is the wells store's position for a bore (data/oil/wells), and where layer 9 gives a surface
hole it is that hole: within 0.01 mi of it at 137,718 of the 138,579 bores layer 9 places, and like it a median 1.05 mi
from the bore's bottom spot. A bore with no surface hole sits there before its bottom spot. For a vertical well the two
are one point (601,601 of the 604,620 bores it moves, within 5 ft, the median 0.014 ft: the file gives seven decimals,
the bottom spots eight); for a horizontal one it is the pad, not the lateral's end (69 of the 160 bores it moves more
than 0.05 mi are horizontal by the wells store's rule, and all 18 it moves more than a mile, at most 2.88 mi); and 105
bores with neither are placed for the first time. Where it lies more than OWN_REACH_MI (5 mi) from a bottom spot on file,
farther than all but 5 of layer 9's 138,577 surface holes lie from theirs, one of the two is wrong and the file does not
say which: the bore stays at its bottom spot (11 bores, 5.4 to 106 mi apart). 6,889 of the segment's records give no
position, one bore carries the segment twice (the last stands), and none lies outside Texas's box. Nothing else of the
segment is read: not the abstract, the survey name, the block, the section, the distances from the survey lines, the
plane coordinates or the verification flag (position 178, which in this file holds no 'Y', 'N' or 'C').

THE PLUGGING RECORDS (2026-11-12). Segment 14, WBPLUG, "Well Bore Plugging Data" (recurring), is a W-3 plugging report:

    3-10     WB-DATE-W3-FILED              "THE DATE STAMPED ON FORM WHEN IT IS RECEIVED IN THE RRC DISTRICT OFFICE"
    11-18    WB-DATE-WELL-BORE-PLUGGED     "THE DATE REPORTED ON W-3 FORM BY OPERATOR"
    19-23    WB-PLUG-TOTAL-DEPTH           "THE MAXIMUM DEPTH OF THE PLUGGED BORE"
    132-136  WB-PLUG-FRESH-WATER-DEPTH     "THE MAXIMUM DEPTH OF USABLE WATER IN THE BORE"
    137-156  WB-PLUG-FROM-UWQP OCCURS 4 TIMES   "THE DEPTH OF THE TOP OF USABLE WATER ZONE"
    157-176  WB-PLUG-TO-UWQP OCCURS 4 TIMES     "THE DEPTH OF THE BOTTOM OF USABLE WATER ZONE"
    177      WB-PLUG-MATERIAL-LEFT         "OPERATOR INDICATES WHETHER OR NOT ANY NON-DRILLABLE MATERIAL WAS LEFT IN
                                           HOLE. FORMAT IS 'Y' = YES 'N' = NO"
    220-226  WB-STATE-FUNDED-PLUG-NUMBER   "THIS 7 DIGIT NUMBER IS ASSIGNED TO EACH LEASE THAT IS PLUGGED WITH STATE
                                           FUNDS" (read for whether one is given; the number is never kept)

Each plug it reports follows it as a segment 16, WBPLREC, "Well Bore Plugging Record":

    11-15    WB-MEAS-TOP-OF-PLUG           "MECHANICALLY-VERIFIED DEPTH TO WHICH TOP OF PLUG WAS SET"
    16-20    WB-BOTTOM-TUBE-PIPE-DEPTH     "DEPTH TO WHICH BOTTOM OF PLUG WAS SET INSIDE CASING"
    21-25    WB-PLUG-CALC-TOP              "ESTIMATED DEPTH TO WHICH TOP OF PLUG WAS SET (MAY BE REPORTED IN LIEU OF
                                           MEASURED TOP OF PLUG OR ALONG WITH TOP OF PLUG)"

Kept, per well bore its own records say is gone (below) whose latest plugging record (by its date plugged, else the
date it reached RRC, else the file's order) reports plugs: that date, the usable-water depth and the bore's total depth
where the record gives them, and each plug's top (the measured top where given, else the calculated one) and bottom as
reported, a depth of 0 kept as none, placed as the intervals are. Since protection-depths-5 (2026-11-12) a fifth
element, where either holds, keeps two of the W-3's flags: 1 where it gives a state-funded plugging number, 2 where it
marks non-drillable material left in the hole ('Y'). Since protection-depths-7 (2026-11-13) a sixth, where the W-3
lists any, keeps its usable-water zones (THE USABLE-WATER ZONES, below), the flags then 0 where neither holds.
Nothing else of either segment is read: not the cementing company, the plugged well's lease or gas well number, the
mud, the log, a plug's sacks or material, the remarks (segment 15) or any other plugging segment.

THE USABLE-WATER ZONES (protection-depths-7, 2026-11-13). A W-3 can list up to four zones of usable water in the bore,
each a top and a bottom, at 137-176 above. In the file of 2026-11-07, 36,042 of its 484,723 W-3s list one or more,
41,306 zones in all, and 589 slots are not digits and are not read. Of the plugged bores the store keeps, 31,930 have a
latest W-3 that lists zones (36,899: 27,885 bores list one, 3,188 two, 790 three, 67 four), and 17,627 of those W-3s
give no usable-water depth beside them: there the zones are all the W-3 says of usable water. A top of 0 is kept as 0,
the surface, which the file cannot tell from a top not given; a bottom of 0 is kept as none (2,120 zones in the file),
and a bottom above its top (3,759) as given. Where a W-3 gives both, its deepest zone's bottom is its usable-water
depth at 4,852 of 13,284 bores, below it at 1,962 and above it at 6,470: the zones are kept beside the depth, not in
its place.

THE H-15'S BASE OF USABLE WATER (protection-depths-8, 2026-11-13). Segment 23, WBH15, "Well Bore H-15 Report"
(recurring), gives a bore's H-15 reports, the most current first: the guide's date key is "Derived by subtracting the
mailing date for the H-15 Listing from 999999999.", and its line for the record ID reads "most current segment in the
first position encountered when reading the data base."; of 704,528 consecutive pairs of dated reports within a bore in
the file of 2026-11-07, 703,195 run newest first by test date. Five fields are read: WB-H15-TEST-DATE (62-69, "Date the
test on the wellbore was conducted."), WB-H15-BASE-USABLE-WATER (70-75, PIC 9(06), "The bottom of the deepest usable
water in the bore area. This is determined by the Texas Water Commission."), WB-H15-TYPE-TEST-FLAG (76: F "Fluid Level
Test", M "Mechanical Integrity Test"), WB-H15-TOP-OF-FLUID (77-82, "Top of fluid in the wellbore if fluid level test
conducted.") and WB-H15-FLUID-TEST-FLAG (83: W "Wire Line Test", S "Sonic Survey", V "Visual Test", O "Other"); never
the operator (12-17), lease (45-49), well (50-55) or gas well (56-61) number on it, or its remarks (segment 24). Of the
file's 1,052,087 H-15s, 875,224 give a base and 176,863 none. A third table, h15, keeps for each bore the first in the
file's order that gives a base no deeper than the deepest bottom any WBFRESH interval in the file gives
(h15_base_cap_ft, 9,951 ft; 246 deeper are counted and not kept, and 4 bores have only such): at 110,241 bores that is
the most current H-15, at 57,036 an earlier one, the most current giving none. 165,485 bores are placed as the other
tables place theirs (5,526 at a surface hole, 159,956 at their own position, 3 at a bottom spot) and 1,792 are not.
Their bases run from 1 to 9,760 ft, a median 490. 123,251 of the reports kept give the top of fluid, all of them fluid
level tests, and at 18,018 it lies above the base. 99,579 of the bores carry no WBFRESH letter; of the 65,906 that do,
the base is their protection depth (protectiondepths.depth_of: the deepest bottom of the latest dated letter) at 28,799,
shallower at 14,074 and deeper at 23,033. A test date that is no calendar date (124 among the reports with a base) or
falls after the download (462) is kept as none.

WHAT IT IS NOT. An interval is where usable-quality water must be protected at that well, as the letter of that date
found it: not today's determination (RRC's Permian Basin Disposal Well Review says a determination can deepen after a
well is drilled), not the base of fresh water, and not a measurement of the aquifer.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import gzip
import hashlib
import html
import json
import math
import os
import re
import sys
import zipfile
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "protection_depths.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "rrc_wellbore")
CASING = os.path.join(ROOT, "data", "water", "surface_casing.json.gz")
WELLBORES = os.path.join(ROOT, "data", "water", "rrc_wellbores.json.gz")
VERSION = "protection-depths-8"         # 3: the latest W-3 plugging record's plugs and usable-water depth (plugged)
                                        # 4: kept only for a bore gone by its own records (build_oil_production.gone_from)
                                        # 5: two of the W-3's flags, a record's fifth element where either holds
                                        # 6: a bore with no surface hole at the file's own position (segment 13) first
                                        # 7: the W-3's usable-water zones, a record's sixth element where it lists any
                                        # 8: a third table, h15, of each bore's H-15 base of usable water
SCALE = 10 ** 8          # degrees × 10^8: the casing and wellbore stores' own precision (round 9, step 80)
REC = 247
ROOT_ID, FRESH_ID = "01", "11"
PLUG_ID, PLUGREC_ID = "14", "16"          # WBPLUG, the W-3 plugging record; WBPLREC, one of its plugs
NEWLOC_ID = "13"                          # WBNEWLOC: only its WGS84 latitude and longitude are read
AT_SURFACE_HOLE, AT_OWN_POSITION, AT_BOTTOM_SPOT = 1, 2, 0     # surface_point: where a bore is placed
TEXAS = (25.5, 36.8, -106.9, -93.3)       # a position outside this box is a mapping error, counted and not used
# Of the 138,577 surface holes layer 9 gave with a bottom spot on file (the file of 2026-11-07), all but 5 lie within
# 5 mi of it: a bore's own position farther than this from its bottom spot is not taken for its surface hole.
OWN_REACH_MI = 5.0
STATE_FUNDED, MATERIAL_LEFT = 1, 2        # the W-3's flags kept (a record's fifth element, where either holds)
ZONE_SLOTS = 4                            # WB-PLUG-FROM-UWQP OCCURS 4 TIMES (137-156), then WB-PLUG-TO-UWQP (157-176)
H15_ID = "23"                             # WBH15, the H-15 report: only its test date, base of usable water,
H15_TYPES, H15_FLUID = "FM", "WSVO"       # test type, top of fluid and fluid test kind are read
MANUAL = {"name": "Oil and Gas Well Bore System Magnetic Tape User's Guide (wba091)", "updated": "2019-05-20",
          "url": "https://www.rrc.texas.gov/media/cx2i4xrm/wba091_well-bore-database.pdf",
          "sha256": "71891d48dede8a82c9ac73d2c35710de28ec18737598bd7e0cce9fd4fa027e24"}
SOURCE_PAGE = "https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/"
# The Full Wellbore (ASCII) link on SOURCE_PAGE, its page's form, and this week's file on it.
LINK = "https://mft.rrc.texas.gov/link/b070ce28-5c58-4fe2-9eb7-8b70befb7af9"
FORM = "https://mft.rrc.texas.gov/webclient/godrive/PublicGoDrive.xhtml"
FILE = "dbf900.txt.gz"
UA = "ACRE AI (reading the Railroad Commission's open data)"
# No letter for a Railroad Commission well file can predate the Commission's first oil and gas conservation rules.
EARLIEST_LETTER = "1919-01-01"
# A share of the interval records this large that will not read as digits means the layout is not the manual's.
UNREADABLE_LIMIT = 0.2
# The county code an API number opens with, for Texas's 254 counties: the odd numbers from 001 to 507 in the alphabet's
# order. Every one has a well bore on file.
COUNTY_CODES = frozenset(f"{n:03d}" for n in range(1, 508, 2))


def _open(path: str):
    """The file's bytes as a stream: a .gz unpacked, a .zip's largest member, else the file."""
    if path.endswith(".gz"):
        return gzip.open(path, "rb")
    if path.endswith(".zip"):
        z = zipfile.ZipFile(path)
        member = max(z.infolist(), key=lambda i: i.file_size)
        return z.open(member)
    return open(path, "rb")


def records(path: str, counts: Counter):
    """Each record as text, 247 characters: ASCII or EBCDIC (cp037), one record a line or fixed-length with no separator,
    told apart from the first record, which must be a root (01)."""
    with _open(path) as fh:
        head = fh.read(REC + 2)
    if head[:2] == b"01":
        enc = "latin-1"
    elif head[:2] == "01".encode("cp037"):
        enc = "cp037"
    else:
        raise SystemExit(f"{path}: the first record is not a well-bore root (id 01) in ASCII or EBCDIC, as wba091 lays the "
                         "file out; nothing is written")
    lined = b"\n" in head if enc == "latin-1" else "\n".encode("cp037") in head
    counts["encoding_" + ("ascii" if enc == "latin-1" else "ebcdic")] = 1
    counts["framing_" + ("lines" if lined else "fixed")] = 1
    sep = b"\n" if enc == "latin-1" else "\n".encode("cp037")
    with _open(path) as fh:
        if lined:
            buf = b""
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                buf += chunk
                *lines, buf = buf.split(sep)
                for raw in lines:
                    raw = raw.rstrip(b"\r" if enc == "latin-1" else "\r".encode("cp037"))
                    if raw:
                        yield raw.decode(enc).ljust(REC)
            if buf.strip():
                yield buf.decode(enc).ljust(REC)
        else:
            while True:
                raw = fh.read(REC)
                if not raw:
                    break
                if len(raw) < REC:
                    counts["short_trailing_record"] += 1
                    break
                yield raw.decode(enc)


def _date(s: str, latest: str, counts: Counter) -> str | None:
    """CCYYMMDD as an ISO date; None for no date (zeros), and None, counted, for one that is not a calendar date or falls
    before EARLIEST_LETTER or after `latest` (the download's date)."""
    if not s.strip("0 "):
        return None
    try:
        d = _dt.date(int(s[0:4]), int(s[4:6]), int(s[6:8])).isoformat()
    except ValueError:
        counts["wbfresh_letter_date_not_a_date"] += 1
        return None
    if not EARLIEST_LETTER <= d <= latest:
        counts["wbfresh_letter_date_out_of_range"] += 1
        return None
    return d


def _pdate(s: str, latest: str, counts: Counter) -> str | None:
    """A plugging record's CCYYMMDD as an ISO date; None for none (zeros), and None, counted, for one that is not a
    calendar date or falls after `latest` (the download's date)."""
    if not s.strip("0 "):
        return None
    try:
        d = _dt.date(int(s[0:4]), int(s[4:6]), int(s[6:8])).isoformat()
    except ValueError:
        counts["plugging_date_not_a_date"] += 1
        return None
    if d > latest:
        counts["plugging_date_after_the_download"] += 1
        return None
    return d


def _hdate(s: str, latest: str, counts: Counter) -> str | None:
    """An H-15's test date, CCYYMMDD, as an ISO date; None for none (zeros), and None, counted, for one that is not a
    calendar date or falls after `latest` (the download's date)."""
    if not s.strip("0 "):
        return None
    try:
        d = _dt.date(int(s[0:4]), int(s[4:6]), int(s[6:8])).isoformat()
    except ValueError:
        counts["h15_test_date_not_a_date"] += 1
        return None
    if d > latest:
        counts["h15_test_date_after_the_download"] += 1
        return None
    return d


def _ft(s: str) -> int | None:
    """A plug record's five-digit depth: None for 0 or a field that is not digits."""
    s = s.strip()
    return int(s) or None if s.isdigit() else None


def _mi(p: tuple, q: tuple) -> float:
    """Miles between two (lat, lon) points in degrees, on a sphere of the Earth's mean radius: enough to tell a few miles
    from a hundred, which is all it is asked."""
    la1, lo1, la2, lo2 = map(math.radians, (p[0], p[1], q[0], q[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 3958.8 * math.asin(min(1.0, math.sqrt(h)))


def _key(iv):
    """Intervals in order of top, bottom, letter date (undated first) and field rule."""
    return iv[0], iv[1], iv[2] or "", iv[3]


def _flags(rec: str) -> int:
    """A W-3's two flags kept: STATE_FUNDED where WB-STATE-FUNDED-PLUG-NUMBER (220-226) gives a number, which is not
    kept, and MATERIAL_LEFT where WB-PLUG-MATERIAL-LEFT (177) is 'Y'."""
    sf = rec[219:226].strip()
    return (STATE_FUNDED if sf.isdigit() and int(sf) else 0) | (MATERIAL_LEFT if rec[176:177] == "Y" else 0)


def _zones(rec: str, counts: Counter) -> list:
    """A W-3's usable-water zones, WB-PLUG-UWQP (137-176), as [[top ft, bottom ft or None], ...] in the file's order:
    WB-PLUG-FROM-UWQP OCCURS 4 TIMES PIC 9(05), "THE DEPTH OF THE TOP OF USABLE WATER ZONE", at 137-156, then
    WB-PLUG-TO-UWQP OCCURS 4 TIMES PIC 9(05), "THE DEPTH OF THE BOTTOM OF USABLE WATER ZONE", at 157-176. A slot
    whose two depths are both 0 or blank lists no zone. A top of 0 is kept as 0, the surface, which the file cannot
    tell from a top not given; a bottom of 0 is kept as None. A slot that is not digits is counted and not read."""
    out = []
    for i in range(ZONE_SLOTS):
        a, z = rec[136 + 5 * i:141 + 5 * i].strip(), rec[156 + 5 * i:161 + 5 * i].strip()
        if (a and not a.isdigit()) or (z and not z.isdigit()):
            counts["w3_zone_slots_not_digits"] += 1
            continue
        top, bottom = int(a or 0), int(z or 0)
        if not (top or bottom):
            continue
        if not bottom:
            counts["w3_zones_without_a_bottom"] += 1
        elif top > bottom:
            counts["w3_zones_with_the_top_below_the_bottom"] += 1
        out.append([top, bottom or None])
    if out:
        counts["w3s_listing_a_zone"] += 1
        counts["w3_zones"] += len(out)
    return out


def whole(path: str) -> None:
    """Stops where the Full Wellbore file holds no well bore for some of Texas's counties, before anything is built on
    it. RRC writes the file in the order of the API numbers, and the one it listed on 2026-12-24 ended after county 417,
    933,710 well bores of about 1,215,000, its gzip stream whole and its size the one listed: a store built on it would
    have lost forty-five counties without a word, Tarrant, Travis, Ward, Winkler and Yoakum among them."""
    held = {rec[2:5] for rec in records(path, Counter()) if rec[:2] == ROOT_ID}
    missing = sorted(COUNTY_CODES - held)
    if missing:
        raise SystemExit(f"{path}: no well bore for {len(missing)} of Texas's {len(COUNTY_CODES)} counties (the first "
                         f"of them API county code {missing[0]}, the last {missing[-1]}), so the file stops short of "
                         "the state. Nothing is written; the store on disk is kept until RRC's file is whole again")


def read(path: str, latest: str | None = None, plugged: dict | None = None,
         own: dict | None = None, h15: dict | None = None) -> tuple[dict, Counter]:
    """({api8: [[top, bottom, letter date or None, field rule 0/1], ...]}, counts) from the Full Wellbore file; a record
    repeating another of the same well is kept once, and letter dates after `latest` (default today) are not read.
    Where `plugged` is given, the same pass fills it with each well bore's latest plugging record that reports plugs:
    {api8: [date plugged (else the date the W-3 reached RRC), usable-water depth or None, the bore's total depth or None,
    [[top, bottom], ...], the W-3's flags (_flags) where either holds or it lists a zone, and its usable-water zones
    (_zones) where it lists any]}. Where `own` is given, it fills that with
    each well bore's own position, segment 13's WGS84 latitude and longitude (the sign over-punched, read as the wells
    store reads it), where both are given and lie in Texas's box: {api8: (lat, lon)}. Where `h15` is given, it fills
    that with each well bore's H-15 reports (segment 23) that give a base of usable water, in the file's order, the most
    current first: {api8: [[test date or None, base ft, test type 'F' or 'M' or None, top of fluid ft or None, fluid
    test kind 'W', 'S', 'V' or 'O' or None], ...]}."""
    latest = latest or _dt.date.today().isoformat()
    counts: Counter = Counter()
    wells: dict = {}
    seen_fresh: set = set()
    cur = None
    prec: list | None = None
    recs: dict = {}
    from oil_sources import signed7                                         # noqa: PLC0415 — the wells store's decoding
    for rec in records(path, counts):
        counts["records"] += 1
        rid = rec[:2]
        if rid == ROOT_ID:
            api = rec[2:10]
            cur = api if api.isdigit() else None
            prec = None
            counts["roots" if cur else "roots_without_an_api_number"] += 1
        elif rid == FRESH_ID:
            counts["wbfresh_records"] += 1
            if cur is None:
                counts["wbfresh_before_any_root"] += 1
                continue
            seen_fresh.add(cur)
            frm, to = rec[14:18], rec[18:22]
            if not (frm.strip().isdigit() and to.strip().isdigit()):
                counts["wbfresh_unreadable"] += 1
                continue
            top, bottom = int(frm), int(to)
            if top > bottom:
                counts["wbfresh_top_below_bottom"] += 1
            if not bottom:
                counts["wbfresh_zero_bottom"] += 1
                continue
            iv = (top, bottom, _date(rec[5:13], latest, counts), 1 if rec[13] == "Y" else 0)
            got = wells.setdefault(cur, set())
            if iv in got:
                counts["wbfresh_repeated"] += 1
            got.add(iv)
        elif plugged is not None and rid == PLUG_ID:
            counts["plugging_records"] += 1
            if cur is None:
                counts["plugging_record_before_any_root"] += 1
                prec = None
                continue
            when = _pdate(rec[10:18], latest, counts) or _pdate(rec[2:10], latest, counts)
            prec = [when, _ft(rec[131:136]), _ft(rec[18:23]), [], len(recs.setdefault(cur, [])), _flags(rec),
                    _zones(rec, counts)]
            recs[cur].append(prec)
        elif plugged is not None and rid == PLUGREC_ID:
            counts["plug_records"] += 1
            if prec is None:
                counts["plug_record_before_any_plugging_record"] += 1
                continue
            top, bottom, calc = _ft(rec[10:15]), _ft(rec[15:20]), _ft(rec[20:25])
            prec[3].append([top or calc, bottom])
        elif h15 is not None and rid == H15_ID:
            if cur is None:
                continue
            counts["h15_records"] += 1
            base = rec[69:75].strip()                                       # WB-H15-BASE-USABLE-WATER, 70-75
            if not base.isdigit() or not int(base):
                counts["h15_base_not_digits" if base and not base.isdigit() else "h15_without_a_base"] += 1
                continue
            fluid = rec[76:82].strip()                                      # WB-H15-TOP-OF-FLUID, 77-82
            kind, how = rec[75:76], rec[82:83]                              # WB-H15-TYPE-TEST-FLAG, -FLUID-TEST-FLAG
            h15.setdefault(cur, []).append([_hdate(rec[61:69], latest, counts), int(base),
                                            kind if kind and kind in H15_TYPES else None,
                                            int(fluid) if fluid.isdigit() and int(fluid) else None,
                                            how if how and how in H15_FLUID else None])
            counts["h15_records_with_a_base"] += 1
        elif own is not None and rid == NEWLOC_ID:
            if cur is None:
                continue
            lat, lon = signed7(rec[132:142]), signed7(rec[142:152])     # 133-142 and 143-152; nothing else of it
            if not (lat and lon):
                counts["own_position_not_given"] += 1
                continue
            lon = -abs(lon)
            if not (TEXAS[0] <= lat <= TEXAS[1] and TEXAS[2] <= lon <= TEXAS[3]):
                counts["own_position_outside_texas"] += 1
                continue
            if cur in own:                                                  # the segment does not recur; the last stands
                counts["own_position_repeated"] += 1
            own[cur] = (lat, lon)
    if not counts["roots"]:
        raise SystemExit(f"{path}: no well-bore root record with an API number in {counts['records']:,} records; nothing is written")
    if counts["wbfresh_records"] and counts["wbfresh_unreadable"] > UNREADABLE_LIMIT * counts["wbfresh_records"]:
        raise SystemExit(f"{path}: {counts['wbfresh_unreadable']:,} of {counts['wbfresh_records']:,} WBFRESH records do not read "
                         "as wba091 lays them out (depths at positions 15-22); nothing is written")
    counts["wells_with_no_depth_kept"] = len(seen_fresh) - len(wells)
    if plugged is not None:
        counts["well_bores_with_a_plugging_record"] = len(recs)
        for api, rs in recs.items():
            last = max(rs, key=lambda r: (r[0] or "", r[4]))
            if last[3]:
                plugged[api] = last[:4] + ([last[5], last[6]] if last[6] else [last[5]] if last[5] else [])
            else:
                counts["latest_plugging_record_with_no_plugs"] += 1
        counts["well_bores_whose_latest_plugging_record_reports_plugs"] = len(plugged)
    return {a: [list(iv) for iv in sorted(v, key=_key)] for a, v in wells.items()}, counts


def gone(path: str, plugged: dict, counts: Counter) -> None:
    """Keep in `plugged` (read's) only the well bores the file's own records say are gone, by the rule and the function
    the production index and the wells store use (build_oil_production.gone_from): marked plugged (the root segment's
    plug flag), a date plugged on file, and no filing of the bore's after that date, which a re-entry would leave. The
    plugging facts are wellbore_links' own, read in a second pass over the file. The others are counted and dropped."""
    from build_oil_production import gone_from, wellbore_links               # noqa: PLC0415 — it imports records() from here
    facts: dict = {}
    wellbore_links(path, log=lambda *_a: None, plugs=facts)
    for api in sorted(plugged):
        f = facts.get(api)
        if gone_from(f) is None:
            del plugged[api]
            counts["latest_plugging_record_of_a_bore_with_no_root_read" if f is None else
                   "latest_plugging_record_of_a_bore_not_marked_plugged" if not f[0] else
                   "latest_plugging_record_with_no_date_plugged" if not f[1] else
                   "latest_plugging_record_before_a_filing_of_its"] += 1
    counts["well_bores_gone_by_their_own_records_whose_latest_plugging_record_reports_plugs"] = len(plugged)


def layer9() -> tuple[dict, dict]:
    """({api8: (lat, lon)}, what was read): the surface hole of every horizontal and directional well, from layer 9 of the
    RRC GIS viewer, every feature read and held to the layer's own count."""
    import time
    import urllib.parse
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_surface_casing as bsc                                  # noqa: E402
    from netrule import counted                                         # noqa: E402
    count = int(bsc._get(f"{bsc.LAYER}/query?where=1%3D1&returnCountOnly=true&f=json", timeout=120).get("count") or 0)
    pts: dict = {}
    off = read = 0
    while True:
        q = urllib.parse.urlencode({"where": "1=1", "outFields": "API,GIS_LAT83,GIS_LONG83", "returnGeometry": "false",
                                    "orderByFields": "OBJECTID", "resultOffset": off, "resultRecordCount": 1000, "f": "json"})
        feats = bsc._get(f"{bsc.LAYER}/query?{q}", timeout=180).get("features") or []
        read += len(feats)
        for f in feats:
            a = f.get("attributes") or {}
            api, la, lo = bsc._api(a.get("API")), bsc._num(a.get("GIS_LAT83")), bsc._num(a.get("GIS_LONG83"))
            if api and la and lo and TEXAS[0] <= la <= TEXAS[1] and TEXAS[2] <= lo <= TEXAS[3]:
                pts.setdefault(f"{api:08d}", (la, lo))
        if len(feats) < 1000:
            break
        off += 1000
        time.sleep(0.3)
    counted(read, count, f"{bsc.LAYER} (Horiz/Dir Surface Locations)")
    return pts, {"url": bsc.LAYER, "features": count, "wells": len(pts), "read": _dt.date.today().isoformat()}


def positions(surface_holes: dict | None = None) -> tuple[dict, dict]:
    """({api8: (lat, lon)} surface holes — layer 9's where given, then the casing store's —, {api8: (lat, lon)} bottom
    spots), degrees."""
    surface, bottom = dict(surface_holes or {}), {}
    if os.path.exists(CASING):
        with gzip.open(CASING, "rt", encoding="utf-8") as fh:
            c = json.load(fh)
        cs = float((c.get("meta") or {}).get("position_scale") or 1e5)   # 10^8 since round 9, step 80; 10^5 before
        for a, la, lo, sp in zip(c["api"], c["lat"], c["lon"], c.get("surface_point") or [0] * len(c["api"])):
            (surface if sp else bottom).setdefault(f"{int(a):08d}", (la / cs, lo / cs))
    if os.path.exists(WELLBORES):
        with gzip.open(WELLBORES, "rt", encoding="utf-8") as fh:
            w = json.load(fh)
        s = float((w.get("meta") or {}).get("position_scale") or 1e5)    # 10^8 since round 8, step 73; 10^5 before
        for a, la, lo in zip(w["api"], w["lat"], w["lon"]):
            if a and a > 0:
                bottom.setdefault(f"{int(a):08d}", (la / s, lo / s))
    return surface, bottom


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def listing(page: str) -> tuple[str, dict]:
    """(the form's ViewState, {file name: (row link id, date listed, size listed)}) from the link's page."""
    vs = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', page)
    rows = {}
    for m in re.finditer(r'<a id="(fileTable:\d+:\w+)"[^>]*>([^<]+)</a></td>\s*<td[^>]*class="ModifiedOnColumn"[^>]*>([^<]*)</td>'
                         r'\s*<td[^>]*class="SizeColumn"[^>]*>([^<]*)</td>', page):
        rows[html.unescape(m.group(2)).strip()] = (m.group(1), html.unescape(m.group(3)).strip(), html.unescape(m.group(4)).strip())
    return (html.unescape(vs.group(1)) if vs else ""), rows


def _listed(s: str) -> str | None:
    """The page's "11/7/26 6:01:09 AM" as 2026-11-07T06:01:09 (the server's clock, as listed); None if it does not read."""
    try:
        return _dt.datetime.strptime(s, "%m/%d/%y %I:%M:%S %p").isoformat()
    except ValueError:
        return None


def fetch(dest: str = RAW, opener=None, name: str = FILE, link: str = LINK, what: str = "RRC Full Wellbore") -> str:
    """Download the file through link (LINK, the Full Wellbore's, unless another RRC data set's link is given) into
    dest, with a sidecar of what the page listed; returns its path.

    The link's page gives a session and the form's state; posting the file's row answers with a redirect to the file.
    The body must be the file the row names, at its stated length, and a .gz file's gzip stream must read to its end (a
    file of any other name must come with a stated length, the only end it can be held to), or nothing replaces the last
    download. Under the network rule: a reset or a short body is tried again, a 403 or 407 never."""
    import http.cookiejar
    import urllib.parse
    import urllib.request
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from netrule import retry                                           # noqa: E402
    op = opener or urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, name)
    part = out + ".part"

    def once():
        with op.open(urllib.request.Request(link, headers={"User-Agent": UA}), timeout=120) as r:
            page = r.read().decode("utf-8", "replace")
        vs, rows = listing(page)
        if not vs or name not in rows:
            raise RuntimeError(f"{link}: the page lists no {name} (it lists {sorted(rows)}) or carries no form state; "
                               "nothing is downloaded")
        row, modified, size = rows[name]
        form = urllib.parse.urlencode({"fileList": "fileList", "fileList_SUBMIT": "1", "fileTable_selection": "",
                                       "javax.faces.ViewState": vs, row: row}).encode()
        req = urllib.request.Request(FORM, data=form, headers={"User-Agent": UA, "Referer": link,
                                                               "Content-Type": "application/x-www-form-urlencoded"})
        n = 0
        with op.open(req, timeout=900) as r:
            disp = r.headers.get("Content-Disposition") or ""
            if name not in disp:
                raise RuntimeError(f"{FORM}: the form answered {r.headers.get('Content-Type')!r}, not {name}; nothing is "
                                   "downloaded")
            want = r.headers.get("Content-Length")
            with open(part, "wb") as fh:
                for chunk in iter(lambda: r.read(1 << 20), b""):
                    fh.write(chunk)
                    n += len(chunk)
        if want is not None and n != int(want):
            raise ValueError(f"{name}: {n:,} of the {int(want):,} bytes stated")         # a cut body: tried again
        return modified, size, n, want

    try:
        modified, size, n, want = retry(once, f"{what} ({link})")
        if name.endswith(".gz"):
            try:
                with gzip.open(part, "rb") as fh:
                    while fh.read(1 << 24):
                        pass
            except (OSError, EOFError) as e:
                raise RuntimeError(f"{name}: the download does not read to the end of its gzip stream ({e}); the last "
                                   "download is kept") from e
        elif want is None:
            raise RuntimeError(f"{name}: an uncompressed file with no stated length cannot be held to its end; the last "
                               "download is kept")
    except BaseException:
        if os.path.exists(part):
            os.remove(part)
        raise
    os.replace(part, out)
    side = {"link": link, "name": name, "listed_modified": _listed(modified) or modified, "listed_size": size, "bytes": n,
            "downloaded": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    with open(out + ".json", "w", encoding="utf-8") as fh:
        json.dump(side, fh, indent=1)
    return out


def _sidecar(path: str) -> dict:
    """What --fetch recorded beside its download (the link, the date the page listed, the download's time), or {}."""
    try:
        with open(path + ".json", encoding="utf-8") as fh:
            return json.load(fh) or {}
    except (OSError, ValueError):
        return {}


def build(path: str, downloaded: str | None = None, surface_holes: tuple[dict, dict] | None = None) -> dict:
    """The store from the file; surface_holes is (points, what was read) from layer9(), read here when not given."""
    side = _sidecar(path)
    got = (downloaded or (side.get("downloaded") or "")[:10]
           or _dt.datetime.fromtimestamp(os.path.getmtime(path), _dt.timezone.utc).date().isoformat())
    plugged: dict = {}
    own: dict = {}
    h15raw: dict = {}
    wells, counts = read(path, got, plugged, own, h15raw)
    gone(path, plugged, counts)
    holes, layer = surface_holes if surface_holes is not None else layer9()
    surface, bottom = positions(holes)

    beyond: set = set()

    def place(api: str, far: set | None = None):
        """((lat, lon), surface_point) or None: the surface hole, else the file's own position where no bottom spot on
        file lies more than OWN_REACH_MI from it, else the bottom spot."""
        if api in surface:
            return surface[api], AT_SURFACE_HOLE
        p, b = own.get(api), bottom.get(api)
        if p is not None and (b is None or _mi(p, b) <= OWN_REACH_MI):
            return p, AT_OWN_POSITION
        if b is None:
            return None
        if p is not None:
            (beyond if far is None else far).add(api)
        return b, AT_BOTTOM_SPOT

    pcols: dict = {"api": [], "lat": [], "lon": [], "surface_point": [], "record": []}
    p_unplaced = 0
    for api in sorted(plugged):
        got_at = place(api)
        if got_at is None:
            p_unplaced += 1
            continue
        (la, lo), sp = got_at
        pcols["api"].append(int(api))
        pcols["lat"].append(round(la * SCALE))
        pcols["lon"].append(round(lo * SCALE))
        pcols["surface_point"].append(sp)
        pcols["record"].append(plugged[api])
    cols = {"api": [], "lat": [], "lon": [], "surface_point": [], "intervals": []}
    unplaced = 0
    for api in sorted(wells):
        got_at = place(api)
        if got_at is None:
            unplaced += 1
            continue
        (la, lo), sp = got_at
        cols["api"].append(int(api))
        cols["lat"].append(round(la * SCALE))
        cols["lon"].append(round(lo * SCALE))
        cols["surface_point"].append(sp)
        cols["intervals"].append(wells[api])
    dates = sorted(d for iv in cols["intervals"] for _t, _b, d, _f in iv if d)
    # the H-15s: each bore's most current report that gives a base no deeper than any letter in the file goes
    cap = max((iv[1] for v in wells.values() for iv in v), default=0)
    hcols: dict = {"api": [], "lat": [], "lon": [], "surface_point": [], "record": []}
    h_unplaced = h_deeper = h_only_deeper = 0
    h_far: set = set()
    for api in sorted(h15raw):
        rs = [r for r in h15raw[api] if r[1] <= cap]
        h_deeper += len(h15raw[api]) - len(rs)
        if not rs:
            h_only_deeper += 1
            continue
        got_at = place(api, h_far)
        if got_at is None:
            h_unplaced += 1
            continue
        (la, lo), sp = got_at
        hcols["api"].append(int(api))
        hcols["lat"].append(round(la * SCALE))
        hcols["lon"].append(round(lo * SCALE))
        hcols["surface_point"].append(sp)
        hcols["record"].append(rs[0])
    meta = {
        "version": VERSION,
        "source": ("Railroad Commission of Texas: the Full Wellbore data set, segment 11 (WBFRESH), well by well; "
                   "segments 14 (WBPLUG) and 16 (WBPLREC), each well bore's latest W-3 plugging record and its plugs; "
                   "segment 13 (WBNEWLOC), the well bore's own WGS84 position; and segment 23 (WBH15), each well "
                   "bore's most current H-15 report that gives a base of usable water"),
        "source_page": SOURCE_PAGE, "manual": MANUAL,
        "file": {"name": os.path.basename(path), "bytes": os.path.getsize(path), "sha256": _sha(path),
                 **({k: side[k] for k in ("link", "listed_modified", "downloaded") if side.get(k)})},
        "retrieved": got, "built": _dt.date.today().isoformat(),
        # the file's own date, as the link's page lists it (--fetch's note); the freshness page's "published"
        **({"published": side["listed_modified"][:10]} if _date(str(side.get("listed_modified") or "")[:10].replace("-", ""),
                                                                 got, Counter()) else {}),
        "counts": {**dict(counts), "wells_with_an_interval": len(wells), "placed": len(cols["api"]), "unplaced": unplaced,
                   "placed_at_a_surface_hole": cols["surface_point"].count(AT_SURFACE_HOLE),
                   "placed_at_its_own_position": cols["surface_point"].count(AT_OWN_POSITION),
                   "placed_at_a_bottom_spot": cols["surface_point"].count(AT_BOTTOM_SPOT),
                   "intervals": sum(len(v) for v in cols["intervals"]),
                   "plugged_placed": len(pcols["api"]), "plugged_unplaced": p_unplaced,
                   "plugged_placed_at_a_surface_hole": pcols["surface_point"].count(AT_SURFACE_HOLE),
                   "plugged_placed_at_its_own_position": pcols["surface_point"].count(AT_OWN_POSITION),
                   "plugged_placed_at_a_bottom_spot": pcols["surface_point"].count(AT_BOTTOM_SPOT),
                   "own_positions": len(own), "own_positions_beyond_reach_of_the_bottom_spot": len(beyond),
                   "plugged_with_a_usable_water_depth": sum(1 for r in pcols["record"] if r[1]),
                   "plugs": sum(len(r[3]) for r in pcols["record"]),
                   "plugged_state_funded": sum(1 for r in pcols["record"] if len(r) > 4 and r[4] & STATE_FUNDED),
                   "plugged_material_left": sum(1 for r in pcols["record"] if len(r) > 4 and r[4] & MATERIAL_LEFT),
                   "plugged_with_usable_water_zones": sum(1 for r in pcols["record"] if len(r) > 5),
                   "plugged_usable_water_zones": sum(len(r[5]) for r in pcols["record"] if len(r) > 5),
                   "plugged_with_zones_and_no_usable_water_depth": sum(1 for r in pcols["record"]
                                                                       if len(r) > 5 and not r[1]),
                   "h15_placed": len(hcols["api"]), "h15_unplaced": h_unplaced,
                   "h15_placed_at_a_surface_hole": hcols["surface_point"].count(AT_SURFACE_HOLE),
                   "h15_placed_at_its_own_position": hcols["surface_point"].count(AT_OWN_POSITION),
                   "h15_placed_at_a_bottom_spot": hcols["surface_point"].count(AT_BOTTOM_SPOT),
                   "h15_base_cap_ft": cap, "h15_bases_deeper_than_any_letter": h_deeper,
                   "h15_bores_with_only_bases_deeper_than_any_letter": h_only_deeper,
                   "h15_without_a_letter": sum(1 for a in hcols["api"] if f"{a:08d}" not in wells),
                   "h15_with_a_top_of_fluid": sum(1 for r in hcols["record"] if r[3]),
                   "h15_top_of_fluid_above_the_base": sum(1 for r in hcols["record"] if r[3] and r[3] < r[1])},
        "surface_holes": layer,
        "letter_dates": [dates[0], dates[-1]] if dates else None,
        "letter_dates_read": {"from": EARLIEST_LETTER, "to": got, "why": "no letter for a Railroad Commission well file "
                              "predates the Commission's first oil and gas conservation rules (1919) or its download"},
        "position_scale": SCALE,
        "layout": ("columns, one position per well: api (8-digit), lat and lon (degrees × position_scale: a horizontal or "
                   "directional well's surface hole from layer 9 of the RRC GIS viewer, else the well bore's own "
                   "position in the file, segment 13's WGS84 latitude and longitude, else the bottom spot from "
                   "rrc_wellbores.json.gz, NAD83), surface_point (1 at a surface hole, 2 at the file's own position, "
                   "0 at a bottom spot), "
                   "intervals ([top ft, bottom ft, letter date or null, field rule 1/0], as the file gives them, a "
                   "repeated record once and a bottom of 0 not kept)"),
        "plugged_layout": ("the second table, plugged: columns api, lat, lon and surface_point as above, one well bore "
                           "each that its own records say is gone (build_oil_production.gone_from: marked plugged, a date "
                           "plugged on file and no filing of its after that date) and whose latest W-3 plugging record "
                           "(segment 14, by its date plugged, else the date it reached RRC) reports plugs; record [that "
                           "date or null, the W-3's usable-water depth in ft "
                           "(WB-PLUG-FRESH-WATER-DEPTH, 'THE MAXIMUM DEPTH OF USABLE WATER IN THE BORE') or null, the "
                           "bore's total depth in ft (WB-PLUG-TOTAL-DEPTH, 'THE MAXIMUM DEPTH OF THE PLUGGED BORE') or "
                           "null, plugs [[top ft, bottom ft], ...] in the file's order (segment 16: the measured top "
                           "where given, else the calculated one; the bottom; a depth of 0 as null), and, where either "
                           "holds, flags: the sum of 1 where a state-funded plugging number is given "
                           "(WB-STATE-FUNDED-PLUG-NUMBER, 'THIS 7 DIGIT NUMBER IS ASSIGNED TO EACH LEASE THAT IS PLUGGED "
                           "WITH STATE FUNDS', the number not kept) and 2 where non-drillable material was left in the "
                           "hole (WB-PLUG-MATERIAL-LEFT 'Y'), 0 where neither holds but zones follow; and, where "
                           "the W-3 lists any, its usable-water zones [[top ft, bottom ft or null], ...] in the file's "
                           "order (WB-PLUG-FROM-UWQP and WB-PLUG-TO-UWQP, four slots, 'THE DEPTH OF THE TOP OF USABLE "
                           "WATER ZONE' and 'THE DEPTH OF THE BOTTOM OF USABLE WATER ZONE'; a top of 0 kept as 0, the "
                           "surface)]"),
        "not_read": ("every segment but the root, WBFRESH, segments 14 and 16 for the fields named, segment 13 for "
                     "its WGS84 latitude and longitude alone and segment 23 for its test date, base of usable water, "
                     "test type, top of fluid and fluid test kind alone: no operator, lease or well name, no lease or "
                     "gas well "
                     "number, no cementing company, no remarks, no abstract, survey name, block or section; the "
                     "state-funded plugging number only for whether one is given"),
        "is_not": ("where usable-quality water must be protected at that well, as the letter of that date found it: not "
                   "today's determination, which can deepen, not the base of fresh water, not a measurement of the aquifer"),
        "h15_layout": ("the third table, h15 (protection-depths-8): columns api, lat, lon and surface_point as "
                       "above, one well bore each whose H-15 reports (segment 23, WBH15) give a base of usable "
                       "water no deeper than the deepest bottom any WBFRESH interval in the file gives "
                       "(h15_base_cap_ft); record [the test date (WB-H15-TEST-DATE) or null, the base in ft "
                       "(WB-H15-BASE-USABLE-WATER, 'The bottom of the deepest usable water in the bore area. This "
                       "is determined by the Texas Water Commission.'), the test type (WB-H15-TYPE-TEST-FLAG: F "
                       "'Fluid Level Test', M 'Mechanical Integrity Test') or null, the top of fluid in ft "
                       "(WB-H15-TOP-OF-FLUID, 'Top of fluid in the wellbore if fluid level test conducted.') or "
                       "null, and the fluid test's kind (WB-H15-FLUID-TEST-FLAG: W 'Wire Line Test', S 'Sonic "
                       "Survey', V 'Visual Test', O 'Other') or null], from the bore's most current such report, "
                       "the file giving the most current first"),
    }
    return {"meta": meta, **cols, "plugged": pcols, "h15": hcols}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true", help=f"download this week's {FILE} through RRC's public link first")
    ap.add_argument("--file", help="the Full Wellbore download (default: the newest file under data/water/raw/rrc_wellbore/)")
    ap.add_argument("--downloaded", help="the date it was downloaded, YYYY-MM-DD (default: the file's modification date)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    if a.fetch:
        a.file = fetch()
    path = a.file or max((f for f in glob.glob(os.path.join(RAW, "*")) if not f.endswith((".json", ".part"))),
                         key=os.path.getmtime, default=None)
    if not path or not os.path.exists(path):
        print(f"no Full Wellbore file under {os.path.relpath(RAW, ROOT)}/: download it from {SOURCE_PAGE} (Full Wellbore, ASCII) "
              "and place it there")
        return 1
    whole(path)
    doc = build(path, a.downloaded)
    tmp = a.out + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, a.out)
    c = doc["meta"]["counts"]
    print(f"{c.get('records', 0):,} records, {c.get('roots', 0):,} well bores; {c['wells_with_an_interval']:,} with a WBFRESH "
          f"interval ({c['intervals']:,} intervals, letters {doc['meta']['letter_dates']}), {c['placed']:,} placed, "
          f"{c['unplaced']:,} not; {c['plugged_placed']:,} plugged well bores with plugs placed, {c['plugged_unplaced']:,} "
          f"not → {os.path.relpath(a.out, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
