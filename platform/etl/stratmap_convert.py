#!/usr/bin/env python3
"""
stratmap_convert — StratMap parcel ZIP -> cad_local/<County>.json, pure Python.

    python3 platform/etl/stratmap_convert.py <county> <stratmap zip>

THE ONE CONVERTER. It reads the shapefiles inside the ZIP with pyshp (pure
Python) and never touches GDAL, which has no wheels on the operator's Python
3.14 box: the wall documented in platform/docs/texas-map.md. The FGDB copy in
the same ZIP is ignored. txgio_pull.py read that copy through fiona, in a way of
its own, until 2026-12-28; it downloads the archive and calls this now.

  * ACRES ARE MEASURED on each outline (landingest.outline_acres), not taken
    from GIS_AREA: in the State's 2026 files that field is right in 220 of 253
    counties, and in the others empty, or square metres, square feet or Mercator
    acres under another unit's name. The roll's LEGAL_AREA stands in only where a
    row has no outline.
  * EVERY SHAPEFILE of the archive is read. Harris is filed in two, and by the
    first alone it was short of two thirds of its rows.
  * A TRACT OF OUTLINE_ACRES OR MORE KEEPS ITS OUTLINE (`rings`), thinned to
    within OUTLINE_M of the State's drawing. Until 2026-12-30 every outline was
    measured and thrown away, and the passes over a county read a square of the
    tract's acres about its centroid instead: on 2,020 tracts of 500 acres and
    more a fifth of that square is somebody else's land. The flood, flood zone
    and Base Level Engineering shares, the share inside a water or sewer
    certificate and the wells on the tract are read inside the outline where a
    record holds one. A smaller parcel's can be fetched by bulk/rings_bulk.py.
  * The centroid is the shape's bbox midpoint, not a true centroid — off by yards
    on an irregular tract, which is inside the error of every box-estimating
    connector that consumes it; noted in the record confidence, not hidden.
  * parcel.land_value rides along (LAND_VALUE), because the NO_ATTRIBUTE_DATA
    gate and the financial sub-score read it. A value filed as text is read too:
    twenty-five counties file their market values so, and all of them the year a
    building was put up.
  * NO TENURE. The State's schema calls DATE_ACQ "the date TxGIO acquired this
    data" (www.geographic.texas.gov/_uploads/TxGIO-land-parcel-schema.pdf): one
    day for every row of a county. Until 2026-12-28 it was read as the deed's
    wherever a file held it as digits, 20250301, and every parcel of such a
    county was "held 1.6 years". (The 2026 files hold a date.)

THE COUNTY NAME IS AN ARGUMENT, AND THAT IS WHERE MISFILING BEGINS.

`county` comes from the caller — whoever downloaded the ZIP typed it. The
shapefile's own FIPS and COUNTY columns cannot check it: they are file-level
constants, identical on all 17,581 rows of Comanche's file and on all 709,541
of Bexar's, so they say which file this is and nothing about which county any
individual row belongs to. Measured on Comanche's real StratMap download: 458
of its rows carry geometry that lies in Erath or Eastland, every one of them
stamped FIPS=48093 COUNTY=COMANCHE, and 398 of those have no GEO_ID, no owner,
no legal description and no situs at all.

So the only evidence available per record is where its geometry is, and this
function now reads it. It does not reassign anything — a coordinate is evidence
about a coordinate, and a parcel's county is a legal fact the geometry alone
cannot settle. What it does is refuse to stay silent:

IDENTITY FIELDS, written by the (source key, published geometry) rule below:

    parcel.source_apn  the county's own GEO_ID, or its Prop_ID where the row
                       carries no GEO_ID — verbatim, on every record, whatever
                       the record is keyed by. Where one key covers several
                       pieces of ground the extra ones are keyed `<apn>~<k>`,
                       and this is how the district's number stays recoverable.
    parcel.source_row_count  how many source rows described this one tract.
                       Texas districts open an account per undivided interest,
                       so a tract can carry ten; absent where it carries one.
    parcel.identity_note  why this record's identity is less than certain —
                       a placeholder source key, a row with no geometry to
                       compare, or the fields several accounts disagreed about
                       and which are therefore left unknown.

  parcel.county_offset_m  metres the centroid lies outside `county`, after
                     the boundary layer's own simplification and the parcel's
                     bounding-box slack are subtracted (county_shapes). Dotted,
                     so it reaches the statewide index and the launch gate can
                     check that a misfiled parcel is MARKED as one — a proxy
                     built from land value and key shape flagged 231 real
                     parcels when it was tried.
  parcel.county_geom the county that does contain the centroid, "" for none
  _quarantine        "county_shell" when the record ALSO carries no identity
                     of any kind — no owner, no legal description, no situs,
                     no land value, and a bare Prop_ID rather than a GEO_ID.
                     A geometry with no identity, filed under a county that
                     does not contain it, is not a parcel anyone can screen;
                     build_index keeps it out of the statewide index and says
                     how many it kept out. The record itself is never dropped,
                     never edited, and never given data it did not have.
"""

from __future__ import annotations
import bisect, hashlib, io, json, os, re, sys, zipfile
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from landingest import (STRATMAP_ACRE_FIX, _looks_entity, money,   # noqa: E402
                        normalise_lonlat, outline_acres, ring_size, shape_rings, shapefiles, unit_acres)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from regrid_pull import PLACEHOLDER_APNS      # noqa: E402  (one list, two converters)
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
import county_shapes                          # noqa: E402
from tx_geom import M_PER_DEG, _dp            # noqa: E402

# What is read of a row. The tables are read as streams, and of each row these alone.
COLUMNS = frozenset({"GEO_ID", "PROP_ID", "OWNER_NAME", "SITUS_ADDR", "LEGAL_DESC", "LEGAL_AREA", "LGL_AREA_U",
                     "LAND_VALUE", "MKT_VALUE", "YEAR_BUILT", "MAIL_STAT"})


def archive_rows(z: zipfile.ZipFile, columns):
    """Every row of a county's archive, as (the shapefile's reader, the row's number there, {column: what it says}).

    ALL ITS SHAPEFILES. Harris County comes in two, east and west, and until
    2026-12-28 the first alone was read: 542,330 of its 1,546,774 rows. The
    tables are read as streams, of each row the `columns` alone, named in
    capitals (Hood's 2019 file says PROP_ID where Denton's says Prop_ID, and a
    lookup that missed the first converted 47,758 records to nothing). A row
    deleted in the table is passed over and its number stays its own, so
    `reader.shape(number)` is the outline of the row it came with."""
    import shapefile
    stems = shapefiles(z.namelist())
    if not stems:
        raise ValueError(f"no shapefile inside {os.path.basename(z.filename or 'the archive')}")
    for stem in stems:
        r = shapefile.Reader(shp=io.BytesIO(z.read(stem + ".shp")), shx=io.BytesIO(z.read(stem + ".shx")),
                             dbf=z.open(stem + ".dbf"))
        try:
            read = [f[0] for f in r.fields[1:] if f[0].upper() in columns]
            for rec in r.iterRecords(fields=read):
                assert rec is not None                          # what pyshp says of a deleted row where it is asked to
                yield r, rec.oid, {name.upper(): v.strip() if isinstance(v, str) else v for name, v in zip(read, rec)}
        finally:
            r.close()
            _forget_readers(shapefile)


def source_apn(said: dict) -> str:
    """A row's number: its GEO_ID, or its PROP_ID where it carries none; "" where it has neither. Tarrant files GEO_ID
    as blank padding, so what is asked is whether anything stands in it."""
    return str(said.get("GEO_ID") or "").strip() or str(said.get("PROP_ID") or "").strip()


def year_built(v) -> int | None:
    """The year of a parcel's building, or None where none is filed: a number in the older files, text since ("1985",
    "1985,2003" for two buildings, "0" for none). Of several, the first that is a year."""
    years = map(int, re.findall(r"(?<!\d)\d{4}(?!\d)", str(v or "")))
    return next((y for y in years if 1500 < y <= date.today().year + 1), None)


def legal_acres(v, unit=None) -> float | None:
    """LEGAL_AREA is a CHARACTER field in the older editions ('68.691 a', not 68.691) and a number in the 2026 one.

    Only a fallback, for a row without an outline to measure (none of the
    14,396,934 rows of 2026 is); taking it as a number without parsing silently
    yields a string, which every downstream isinstance check then rejects. The
    `unit` is what the row names in LGL_AREA_UNIT.
    """
    if isinstance(v, (int, float)):
        return unit_acres(float(v), unit)
    m = re.match(r"\s*([0-9]*\.?[0-9]+)", str(v or "").replace(",", ""))
    return unit_acres(float(m.group(1)), unit) if m else None


def geom_id(shape) -> str | None:
    """A deterministic identity for the shape as the district published it.

    A hash of the part offsets and the points, at the source's own precision —
    not a tolerance, not a distance, and not a judgement. Two rows carry the
    same geom_id exactly when they carry the same drawing; two different
    drawings can never collide into one parcel because their hashes differ.

    Stable across rebuilds of the same file, because it reads only the file.
    Returns None for a row with no geometry, which is an absence of evidence
    rather than an identity, and is handled as such by the caller.
    """
    if shape is None or getattr(shape, "shapeTypeName", "NULL") == "NULL":
        return None
    pts = getattr(shape, "points", None)
    if not pts:
        return None
    h = hashlib.sha1()
    h.update(repr(list(shape.parts)).encode())
    for x, y in pts:
        h.update(f"{x:.7f},{y:.7f};".encode())
    return h.hexdigest()[:16]


OUTLINE_ACRES = 40.0        # a tract of so many acres keeps its outline in the county's file, and in the index
OUTLINE_M = 2.0             # thinned to within so many metres of the State's drawing
ROUND = 5                   # its corners' decimals of a degree: about a metre


def rings_from(shape) -> list[list[list[float]]] | None:
    """A shapefile's outline as rings of [lon, lat], the ones with land and the ones around a hole in one list, each as
    the file runs it. None where there is nothing to draw.

    Coordinates are normalised individually rather than by bounding box: 51 of
    253 counties arrive in Web Mercator, and a ring half converted is worse
    than one not converted at all, because nothing downstream rejects it.
    """
    if not getattr(shape, "points", None):
        return None
    out = []
    for ring in shape_rings(shape):
        placed = []
        for x, y in ring:
            lon, lat = normalise_lonlat(x, y)
            if lon is None or lat is None:
                return None                 # refuse a partly-converted ring
            placed.append([round(lon, ROUND), round(lat, ROUND)])
        if len(placed) >= 4:
            out.append(placed)
    return out or None


def thinned(rings: list) -> list:
    """An outline without the corners that lie within OUTLINE_M of the line between the ones that stay: a third of the
    points draws the same tract. A ring that comes to nothing goes. The largest is put first: it has land in it, and a
    reader that takes the first ring for the land and the others for its holes reads the tract right."""
    out = [few for few in (_dp(ring, OUTLINE_M / M_PER_DEG) for ring in rings) if len(few) >= 4]
    return sorted(out, key=ring_size, reverse=True)


LEDGER = os.path.join(ROOT, "cad_local", "conversion.json")


def _ledger(county: str, entry: dict, dest: str) -> None:
    """What the conversion did to this county, written where a later run can
    check it. cad_local is gitignored; this keys nothing but a county name and
    counts. The launch gate reads it to ask whether any stage lost rows.

    It lives BESIDE THE FILE THE CONVERSION WROTE, not at a fixed path. A
    conversion into a scratch directory — a roll diff comparing vintages, a
    test — is not a fact about production, and the first version of this
    wrote one there anyway: the ETL suite's fixture counties turned up in the
    real ledger and the gate counted fourteen conversions where two had
    happened."""
    path = os.path.join(os.path.dirname(os.path.abspath(dest)), "conversion.json")
    try:
        with open(path, encoding="utf-8") as fh:
            led = json.load(fh)
    except (OSError, ValueError):
        led = {}
    led.setdefault("counties", {})[county] = entry
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(led, fh, indent=1)
    except OSError:
        pass                        # a ledger that cannot be written must not lose a conversion


def _assemble(rows: list, seen_apn: dict, begins: list | None = None) -> tuple[dict, int, int]:
    """Collected source rows -> keyed parcels. Returns (out, merged, split).
    `begins`: of a county filed in several shapefiles, where among the rows
    each of them begins.

    THE IDENTITY MODEL, in one line: a parcel is one piece of GROUND under one
    SOURCE KEY, and the district's account is not the same thing as the land.

      source identifier   the county's GEO_ID, or its Prop_ID where the row
                          carries no GEO_ID. Kept verbatim on every record as
                          parcel.source_apn, whatever the record is keyed by.
      ground              the shape exactly as the district published it,
                          identified by geom_id — a hash of the points, not a
                          tolerance and not a distance. Two rows are the same
                          ground when they carry the same drawing.
      duplicate           same key, same ground. These are ACCOUNTS on one
                          tract — co-tenancy, undivided interests, a surface
                          account beside a mineral account — and Texas
                          districts open one per interest. Merged into a single
                          parcel carrying parcel.source_row_count, because the
                          land is one tract: keeping them apart would count the
                          same acres twice, which is the defect acreage_audit
                          already reports in the oil counties.
      distinct ground     same key, different drawing. Two pieces of land the
                          district numbered alike — on Comanche's real file,
                          1,565 keys cover more than one ground. These are
                          separate parcels and both survive.
      ambiguous           a row whose geometry could not be read at all. It
                          cannot be proven the same ground as anything, so it
                          is never merged with anything; it keeps its own
                          record and says so in parcel.identity_note.

    KEYS. The ground that last-write-wins would have kept — the LAST source row
    for that key — keeps the bare APN, so no parcel already in cad_local, in an
    enrichment file, in a tax-roll join, in a saved search or in a customer's
    project changes identity because of this fix. Every other ground under that
    key is keyed `<apn>~<k>`, where k is that ground's position in the sorted
    list of the key's other geom_ids: an internal, non-semantic record id that
    is deterministic for a given source file and independent of row order. The
    county's own number is never altered and never inferred — it is on every
    record as parcel.source_apn. Harris County comes in two shapefiles, and its
    files made before 2026-12-28 hold the first alone: a key stays with the
    first shapefile that holds it, and the grounds of a later one are numbered
    behind that one's, so that no parcel of such a file is keyed anew.

    COLLISIONS. Two different grounds cannot share a key, because their
    geom_ids differ and the suffix is drawn from the geom_id. Two rows sharing
    a key and a geom_id are the same ground by construction.
    """
    by_ground: dict = {}
    order: dict = {}
    for idx, (apn, gid, row) in enumerate(rows):
        # No geometry is not an identity. Such a row gets a ground of its own
        # rather than joining the first one that happens to share its key.
        key = (apn, gid if gid is not None else f"_norow:{idx}")
        if key not in by_ground:
            by_ground[key] = []
            order.setdefault(apn, []).append(key[1])
        by_ground[key].append((idx, row))

    out: dict = {}
    merged = split = 0
    for apn, grounds in order.items():
        last = seen_apn.get(apn)
        primary = next((g for g in grounds
                        if any(i == last for i, _ in by_ground[(apn, g)])), grounds[-1])
        others = sorted((g for g in grounds if g != primary),
                        key=lambda g: (bisect.bisect(begins or [0], by_ground[(apn, g)][0][0]), g))
        if others:
            split += 1
        for g in grounds:
            group = by_ground[(apn, g)]
            # A MERGED TRACT ASSERTS ONLY WHAT ITS ROWS AGREE ON.
            #
            # Several accounts on one tract are several OWNERS on one tract:
            # Bexar's real file has a 10.84-acre tract carried under ten
            # accounts with ten different owner names. The last row's owner is
            # not "the owner", and "is the owner an entity", "is the owner out
            # of state" and "how long have they held it" are not answerable
            # about a tract held in ten undivided interests. So a field the
            # rows disagree about is dropped rather than picked from, and the
            # record says how many accounts disagreed. A field they all agree
            # on — the legal description, the acreage, the geometry — is the
            # tract's and survives.
            #
            # For a ground carried by a single row this is a no-op, which is
            # every parcel but a handful, and their records stay byte-identical
            # to what the old code wrote.
            row = dict(group[-1][1])
            if len(group) > 1:
                # Each against the first. Every pair was compared until 2026-12-27: 2,000 accounts took half a minute.
                first = group[0][1]
                disputed = sorted({k for _, a in group for k in {*a, *first} if a.get(k) != first.get(k)})
                for k in disputed:
                    row.pop(k, None)
                if disputed:
                    row["parcel.identity_note"] = (
                        f"{len(group)} accounts share this tract and disagree on "
                        f"{len(disputed)} field(s); those are left unknown rather "
                        f"than taken from one of them")
            row["parcel.source_apn"] = apn
            if g == primary:
                key = apn
            else:
                # `~` and not `#`. The key travels in a URL PATH segment
                # (/api/site/{county}/{apn}) and the portal does not
                # percent-encode it, so a `#` would be read as a fragment
                # delimiter and the server would never see the suffix. It is
                # also already ambiguous: four counties publish real APNs
                # containing `#` ("ABND ORDINANCE #10-32", "PID#136612") and
                # two more contain `?`. Measured across all 12,117,131 indexed
                # parcels, `~` appears in none of them, and RFC 3986 lists it
                # unreserved, so it needs no encoding anywhere.
                key = f"{apn}~{others.index(g) + 1}"
            if isinstance(g, str) and g.startswith("_norow:"):
                row["parcel.identity_note"] = "no geometry: not merged with any other row"
            else:
                row["_geom_id"] = g
            if placeholder_key(apn):
                # A key that is the ABSENCE of a district number. The geometry
                # rule already stops these from collapsing into one another;
                # what it cannot do is make them identifiable. One with an
                # owner or a legal description is a real parcel the district
                # failed to number, and is kept and labelled. One with neither,
                # nor a situs, nor a value, has no identity from any direction
                # — the same evidentiary state as a county shell — and is held
                # out of the index rather than shipped as 99 nameless parcels
                # where there used to be one.
                row["parcel.identity_note"] = "placeholder source key"
                if _no_identity(row, apn):
                    row["_quarantine"] = "placeholder_key_shell"
            if len(group) > 1:
                row["parcel.source_row_count"] = len(group)
                merged += len(group) - 1
            out[key] = row
    return out, merged, split


def placeholder_key(apn: str) -> bool:
    """Is this the absence of a district number rather than a number?

    regrid_pull already keeps this list, for the same reason and against the
    same failure: Burnet ships 619 parcels numbered '0', and keyed on that they
    collapse into one another. It is imported rather than restated so the two
    converters cannot disagree about what counts as an identifier.

    Bexar's real StratMap file carries 99 rows keyed '0'. They span the county
    — the furthest pair is 70,606 m apart — and every one of them has no owner,
    no legal description and no land value. Under `out[apn] = row` all 99
    became one record.
    """
    s = str(apn).strip()
    return s.lower() in PLACEHOLDER_APNS or (bool(s) and set(s) == {"0"})


def _no_identity(row: dict, apn: str) -> bool:
    """True when nothing in this record identifies a property.

    Four attribute fields and the key. `_situs` needs the alphanumeric test
    rather than a truthiness test: 371 of Comanche's shells carry a situs three
    characters long made entirely of the punctuation left over when street
    number, name and city are all absent, and read as truthy that placeholder
    dressed every shell in the county as an addressed parcel.

    The key matters as much as the fields. A GEO_ID is a district-issued
    account number; a bare short integer is stratmap_convert's own fallback to
    Prop_ID having fired, which happens when the row reached the shapefile with
    no appraisal-roll account attached to it.
    """
    if any(any(c.isalnum() for c in str(row.get(k) or ""))
           for k in ("_owner", "_legal", "_situs")):
        return False
    if isinstance(row.get("parcel.land_value"), (int, float)) and row["parcel.land_value"] > 0:
        return False
    s = str(apn)
    return s.startswith("_row:") or (s.isdigit() and len(s) <= 8)


def convert(county: str, zip_path: str, dest: str | None = None, keep_unkeyed: bool = False,
            outlines: bool = True) -> str:
    """The county's parcels in the dotted cad_local shape, written to `dest`
    (default cad_local/<County>.json — a roll diff passes a scratch path so an
    older vintage never lands on the enriched file). `outlines`: whether the
    large tracts keep theirs (a roll diff asks for none).

    A row with neither GEO_ID nor PROP_ID is dropped from a county file —
    nothing downstream can address it — but kept as `_row:N` when `keep_unkeyed`
    is set, for the roll diff: Denton's 2022 vintage carries no id on any of its
    327,632 rows and still matches today's roll parcel by parcel on centroid and
    acreage."""
    with zipfile.ZipFile(zip_path) as z:
        # Rows are COLLECTED, not assigned. `out[apn] = row` kept whichever row
        # happened to come last and deleted the rest without a trace; on
        # Comanche's real download that is 3,025 of 17,354 keyed rows — 17% —
        # and 2,844 of them are distinct ground, not duplicates. Measured
        # against the county's own published area, the collapse cost Comanche
        # 15% of its land: the surviving parcels sum to 0.850x the county,
        # where grouping by (APN, published geometry) sums to 1.014x.
        rows: list[tuple] = []
        seen_apn: dict[str, int] = {}     # apn -> index of its LAST row in the first shapefile that holds it
        begins: list[int] = []            # where among the rows each shapefile begins
        n, bad_geom, unkeyed = 0, 0, 0
        misfiled, shells = 0, 0
        reader = None
        for i, (r, oid, said) in enumerate(archive_rows(z, COLUMNS)):
            if r is not reader:
                reader = r
                begins.append(len(rows))
            g = said.get
            apn = source_apn(said)
            if not apn:
                unkeyed += 1
                if not keep_unkeyed:
                    continue
                apn = f"_row:{i}"
            row: dict = {"_owner": g("OWNER_NAME"), "_situs": g("SITUS_ADDR"),
                   "_legal": g("LEGAL_DESC")}
            # Four of the fourteen county files carry records whose polygon is
            # written with no points at all; pyshp raises mid-iteration and one
            # bad shape used to cost the whole county. The RECORD is still good —
            # keep the attributes, skip only the centroid.
            try:
                shp_i = r.shape(oid)
                assert shp_i is not None                        # no bounding box is asked for
                bb = shp_i.bbox if shp_i.shapeTypeName != "NULL" else None
                gid = geom_id(shp_i)
                acres = outline_acres(shape_rings(shp_i)) if bb else None
            except Exception:
                bb, gid, acres, bad_geom = None, None, None, bad_geom + 1
            # THE ACRES ARE THE OUTLINE'S OWN, MEASURED ON THE GROUND.
            #
            # They were GIS_AREA's until 2026-12-28, put right county by county
            # as each was found out: Travis and seven more in square feet over
            # square metres, 51 counties on the Mercator plane, Williamson with
            # nothing but 1e-11. The next edition made each list wrong: read that
            # way, the 2026 files give 2.83 million parcels in 37 counties acres
            # that are off by more than a tenth. The outline says it itself, and
            # where the field is right the two agree to a few parts in ten thousand.
            #
            # LEGAL_AREA is a different measurement, the district's own record, and
            # stands in only where there is no outline to measure.
            if outlines and acres and acres >= OUTLINE_ACRES and (drawn := thinned(rings_from(shp_i) or [])):
                row["rings"] = drawn
            if acres is None:
                acres = legal_acres(g("LEGAL_AREA"), g("LGL_AREA_U"))
            if acres and acres > 0.001:
                row["parcel.gross_acres"] = acres
            lv = money(g("LAND_VALUE"))
            if lv > 0:
                row["parcel.land_value"] = lv
            # Travis (and some others) publish ONLY total market value to StratMap —
            # LAND_VALUE and IMP_VALUE are all zero. Carry market value and the
            # improvement evidence as raw fields; consumers that want a land basis
            # must decide for themselves whether the parcel is vacant enough for
            # market to stand in for land. value_screen does exactly that.
            mv = money(g("MKT_VALUE"))
            if mv > 0:
                row["_mkt_value"] = mv
            yb = year_built(g("YEAR_BUILT"))
            if yb is not None:
                row["_year_built"] = yb
            owner = g("OWNER_NAME")
            if owner:
                row["ownership.owner_is_entity"] = _looks_entity(str(owner))
            st = str(g("MAIL_STAT") or "").strip().upper()
            if len(st) == 2:
                row["ownership.owner_out_of_state"] = st != "TX"
                if st != "TX":
                    row["ownership.owner_occupied"] = False
            if bb:
                # StratMap publishes 51 of 253 counties in Web Mercator rather
                # than degrees, and a Mercator "latitude" of 3,334,134 is rejected
                # by nothing downstream — it just makes every spatial pass find
                # nothing. Normalised at the boundary, once.
                _lon, _lat = normalise_lonlat((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2)
                if _lon is not None:
                    row["location.lon"] = round(_lon, 6)
                    row["location.lat"] = round(_lat, 6)
                    over = county_shapes.beyond_uncertainty(
                        county, _lon, _lat, row.get("parcel.gross_acres"))
                    if over is not None:
                        row["parcel.county_offset_m"] = over
                        row["parcel.county_geom"] = county_shapes.county_of(_lon, _lat) or ""
                        if _no_identity(row, apn):
                            row["_quarantine"] = "county_shell"
                            shells += 1
                        misfiled += 1
            rows.append((apn, gid, row))
            if seen_apn.get(apn, begins[-1]) >= begins[-1]:
                seen_apn[apn] = len(rows) - 1
            n += 1

        out, merged, split = _assemble(rows, seen_apn, begins)

        dest = dest or os.path.join(ROOT, "cad_local", f"{county}.json")
        # bulk/acres_repair.py divides the acres of these counties by 10.76 in a
        # file that does not say it was done. Measured acres are right as they are.
        mark = {"_area_unit_corrected": True} if county in STRATMAP_ACRE_FIX else {}
        with open(dest, "w", encoding="utf-8") as fh:
            json.dump({**out, **mark}, fh)
        geom_note = f", {bad_geom} empty-geometry record(s) kept without centroid" if bad_geom else ""
        if unkeyed:
            geom_note += (f", {unkeyed:,} row(s) without a GEO_ID or Prop_ID kept as _row:N" if keep_unkeyed
                          else f", {unkeyed:,} row(s) without a GEO_ID or Prop_ID dropped")
        if misfiled:
            geom_note += (f", {misfiled:,} record(s) whose geometry is outside "
                          f"{county} by more than the measurement can explain"
                          + (f" ({shells:,} of them carrying no identity at all, "
                             f"quarantined)" if shells else ""))
        if split:
            geom_note += (f", {split:,} key(s) cover more than one piece of ground "
                          f"and every one of them is kept")
        if merged:
            geom_note += (f", {merged:,} row(s) merged into a tract they share with "
                          f"another account (parcel.source_row_count says how many)")
        whole = shapefiles(z.namelist())
        if broken := [n for n in z.namelist() if n.endswith(".shp") and n[:-4] not in whole and "/._" not in "/" + n]:
            geom_note += f", {len(broken)} SHAPEFILE(S) WITHOUT THEIR TABLE NOT READ: is the download whole?"
        # EVERY ROW IS ACCOUNTED FOR, and the arithmetic is written down rather
        # than implied: rows in = unkeyed dropped + merged into a shared tract
        # + parcels out. A stage that cannot balance its own books is a stage
        # that can lose records without anybody noticing, which is exactly what
        # this function did for the whole of its life.
        # `n` counts KEYED rows: a row with no id never reaches it, which is
        # why the unkeyed count sits outside the equation and beside it.
        if merged + len(out) != n:
            raise ValueError(f"{county}: {n:,} keyed rows do not reconcile — "
                             f"{merged:,} merged into a shared tract + {len(out):,} "
                             f"parcels = {merged + len(out):,}")
        _ledger(county, {"source_rows": n + unkeyed, "keyed_rows": n,
                         "unkeyed_dropped": unkeyed,
                         "merged_into_shared_ground": merged, "parcels": len(out),
                         "keys_with_several_grounds": split,
                         "misfiled": misfiled, "quarantined_shells": shells,
                         "empty_geometry": bad_geom, "shapefiles": len(whole),
                         "source": os.path.basename(zip_path),
                         "converted": date.today().isoformat()}, dest)
        n = len(out)
        print(f"{county}: {n:,} parcels -> {dest} "
              f"({os.path.getsize(dest)/1e6:.0f} MB, converted {date.today().isoformat()}{geom_note})")
        return dest


def _forget_readers(shapefile) -> None:
    """pyshp 3.1 decorates Reader methods with functools.cache, a class-level
    cache keyed by the instance: every Reader ever opened stays alive with
    its shapefile bytes — about 20 MB a county, 12 GB after ninety, the
    growth that restarted the box twice. Cleared after every shapefile."""
    for cls_name, meth in (("Reader", "_get_shp_reader"), ("Reader", "_get_shx_reader"), ("Reader", "_get_dbf_reader"),
                           ("Reader", "_set_encoding"), ("ShxReader", "_read_shxRecords")):
        fn = getattr(getattr(shapefile, cls_name, None), meth, None)
        if fn is not None and hasattr(fn, "cache_clear"):
            fn.cache_clear()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    convert(sys.argv[1], sys.argv[2])
