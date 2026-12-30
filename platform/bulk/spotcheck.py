#!/usr/bin/env python3
"""
spotcheck — read a handful of random parcels the way a buyer would.
    python3 platform/bulk/spotcheck.py                # 5 parcels from 5 finished counties
    python3 platform/bulk/spotcheck.py --n 8 --seed 3
    python3 platform/bulk/spotcheck.py --county Wise --n 3
    python3 platform/bulk/spotcheck.py --markers      # every absence marker vs the layer it speaks for
    python3 platform/bulk/spotcheck.py --redaction    # no real owner or legal description reaches a memo
    python3 platform/bulk/spotcheck.py --prose        # every sentence the product shows, scanned for defects
    python3 platform/bulk/spotcheck.py --index        # every screening column, typed against its own values
    python3 platform/bulk/spotcheck.py --ranges       # every numeric column against what its own name promises
    python3 platform/bulk/spotcheck.py --exports      # the built map products against the roll they came from
Picks counties whose intake ledger is complete, one random parcel with a
centroid from each, and prints explain_parcel's report — every gate, every
site line, the screen verdict — so a run's output can be eyeballed end to
end before it is called done. Reads only; writes nothing.

--markers audits the absence markers instead. A row that says "no X within
five kilometres" is making a claim about a query that ran, and it knows the
query ran because the pass wrote a marker on every parcel it touched. That
holds until a pass gains a NEW layer: the old marker is still on disk from
the last run, the new layer's fields are not, and the row reads a measured
absence out of a query nobody made. The enforcement row did exactly this on
all 254 counties. This mode reads each county and, for every marker a
siteline gates on, reports what share of parcels carry the marker against
what share carry any of the fields that row actually reports. A marker at
100% whose layer is at 0% is the signature; it exits 1 when it finds one.
A layer genuinely absent from a county looks the same, so the flag is a
question, not a verdict — but it is the question worth asking after a pass
grows. It reads finished counties when there are any and an even sample of
thirty otherwise: it once demanded a county with EVERY pass done, which is a
state the roll is essentially never in, so the audit printed "no county has
every pass yet" and exited — inside a chain step ending in `|| true`, where
checking nothing and passing look exactly alike.

--redaction checks the memo against the REAL owner name, legal description
and situs address of the parcel it was written for. The suite already tests
this, but with a fixture owner called JANE Q PUBLIC — and a fixture cannot
tell you whether a real district's legal description survives a real
rendering. Reading it out of cad_local can.

--prose renders every sentence the product shows a buyer — the 34 site rows,
the memo, the readiness components, the persona line, the price card — over
real parcels and scans them for the defects a fixture cannot produce. This
found, in one night: a parcel the roll records as 0.014 acres reading "0 acres
on the roll"; a gas pipeline 0.2 m from the centroid reading "0 m"; a hospital
fifty metres away reading "0 mi"; "`ossf_program` = None" in ninety of 180
memos; "1 lots under 2 ac"; and NBI's own "BNSF RR  SW 1ST  NW 1ST" reading as
ACRE's formatting.

--index audits the statewide screening index against its own contents. Every
column is typed by a rule in build_index.kind, and a field the rule does not
recognise falls through to TEXT — which renders perfectly, sorts "10" below
"9", and makes a numeric screen return the wrong tracts without erroring. The
rule named three radii ("1mi", "500m", "1km") and not the others, so five
counts of things-within-a-radius indexed as text; it named three fields that
no pass has ever stamped ("parcel.traffic_aadt" for the real "parcel.aadt"),
which read as coverage while the real column stayed text on 1.4M parcels; and
it listed a COUNT among the booleans, which would have collapsed "seven wells
on the tract" to true. This mode reads the parquet, and for every string
column reports the share of its values that parse as a number.

--ranges asks a different question of the same index: not whether a column is
TYPED as a number but whether the number is inside the range its own name
promises. It reads PARQUET FOOTER STATISTICS ONLY — 253 counties in two seconds,
no data scan, no memory — so it can run beside a statewide pass. It found
HIFLD's -999999 "voltage unknown" sentinel stamped as a real kV on 23,033
parcels; an ERCOT wind repower, whose capacity column is the NET CHANGE in
nameplate, summed into a county's queued megawatts until the signed-agreement
subtotal read -27 MW; and a traffic growth of 164,000% computed off a base of
nine vehicles a day.

Its bounds are deliberately loose, because it exists to catch a SENTINEL or a
unit error and not to police plausibility. Four of its first nine hits were the
RULE being wrong rather than the data, and each correction is written into the
rules: a change percentage goes negative and can pass 100; slope in percent
passes 100 above 45 degrees; elevation is signed on the coast; and acreage has
no useful ceiling, because Bastrop's largest "district" is the Brazos River
Authority at 27.3 million acres. The one bound that is a real invariant is
location.lat/lon against the Texas envelope — a centroid outside it is a
swapped axis or a wrong CRS, and neither announces itself.

It names every numeric column it had NO RULE FOR. A range audit that silently
skips a third of the schema and prints "all clear" is the failure this file
keeps finding in other checks.

--exports reads the BUILT map products — app/leads_*.geojson — against the
county roll they were made from. --redaction covers the memo, which is rendered
on demand; these files are written once and served, and nothing was reading
them back. Three exporters were writing rec["_legal"] into a property the map
popup renders as the lead's title: the appraisal district's whole legal
description, byte for byte, on 142,647 features across 471 files.

The subtraction that makes it usable is the same shape as --redaction's, with
one addition. A plat name IS published on purpose — the popup names a parcel by
its subdivision and falls back to its APN — so this parcel's own parsed
subdivision is subtracted too, along with the county's public vocabulary, a
DIFFERENT county's public vocabulary as the control, and the county name.
Matching is on word boundaries. Measured on the re-exported Llano file, that
takes 78 candidate words to zero while still catching a verbatim description.

It also reads the two products that are built from an explicit column list —
the statewide index and parcels.pmtiles — because "it can only carry what the
list names" is exactly the argument that held for the exporters right up until
it did not. Those are name checks and cost milliseconds. They match column
names EXACTLY: the first version asked whether "_owner" was IN the name and
flagged parcel.roll_owner_changed, a boolean that carries no name.

AND A HALF-REBUILT INDEX READS AS THE OLD ONE. DuckDB unions the county files
by widening, so a column that is DOUBLE in the counties already rebuilt and
VARCHAR in the rest resolves to VARCHAR for the whole state: correcting a type
changes nothing at all until the LAST county carries it, and the window in
between is silent. Measured with Llano alone rebuilt, typeof("parcel.aadt")
over the statewide read was VARCHAR across all 12,122,481 rows. So this mode
also reports any column whose parquet type differs between counties.

IT MUST NOT SIMPLY DEMAND NUMBERS. A census GEOID, a block id and a CCN number
are all digits and none of them has a magnitude worth screening on, so
build_index.STRING_NAMES declares them and this mode honours the declaration —
an identifier flagged here is the declaration missing, not the type. The
opposite trap is sharper: "_year" looks like the obvious suffix to add, and
adding it would have emptied parcel.school_year, because TEA's accountability
year is "2024-25".

THE DETECTOR IS THE PART THAT NEEDS THE CARE. Three of its first nine classes
were its own false positives, and each is now written into the pattern rather
than left for the next reader to rediscover: a run of spaces matches markdown
list indentation unless the line is stripped first; "\b0 acres" matches inside
"5.0 acres" and "\b0 mi" inside "50 mi", so a digit or a decimal point before
the zero disqualifies it; and "\b1 acres" matches inside "18.1 acres" for the
same reason. A sweep that cries wolf is a sweep nobody runs twice.
"""
from __future__ import annotations
import argparse, json, os, random, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
import cadio                                                       # noqa: E402
import intake_chain as ic                                          # noqa: E402
from explain_parcel import explain                                 # noqa: E402
import leadfile                                                    # noqa: E402


def finished_counties() -> list[str]:
    ledger, grid_led = ic._load(ic.LEDGER), ic._load(ic.GRID_LEDGER)
    return [c for c in ic.counties_on_disk() if not ic.wanted(c, ic.ORDER, ledger, grid_led)]


def marker_families() -> dict:
    """{marker field: (where it is read, the fields read beside it)}.

    The pairing that matters is the READER's, not the pass's: environment_bulk
    writes env_checked_m and the enforce_* fields in one tuple, and it was the
    ROW pairing env_checked_m with enforce_m that made the false claim.

    Read from the site rows AND from the scoring engines. Fourteen markers are
    written and every one is now gated on by a row. Three of them —
    wells_checked_m, live_well_checked_m and cleanup_checked_m — had no row at
    all until the oil_gas row was added: they were read only by energyscore,
    whose card says "no well within 400 m — no offset control", and a row now
    says the same thing where a reader will actually see it. Rows are tried
    first, so those three name row:oil_gas rather than the engine.

    The engine readers stay in the list. They are the fallback for any marker a
    future pass writes before a row renders it, which is exactly the state those
    three RRC markers were in, and dropping the fallback would return this audit
    to reporting a clean bill of health over markers nobody reads.
    """
    import inspect, re
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    sys.path.insert(0, ROOT)
    import sitelines
    readers: list = [(f"row:{name}", fn) for name, fn in sitelines.LINES.items()]
    for mod_name in ("energyscore", "industrialscore", "solarscore", "readiness"):
        try:
            mod = __import__(mod_name)
        except Exception:
            continue
        for fname, fn in vars(mod).items():
            if fname.startswith("score") and callable(fn) and getattr(fn, "__module__", "") == mod_name:
                readers.append((f"{mod_name}.{fname}", fn))
    out = {}
    for name, fn in readers:
        try:
            src = inspect.getsource(inspect.unwrap(fn))
        except (OSError, TypeError):
            continue
        reads = set(re.findall(r"parcel\.[A-Za-z0-9_]+", src))
        for mk in (f for f in reads if f.endswith("_checked_m")):
            fam = tuple(sorted(f for f in reads if not f.endswith("_checked_m")))
            if fam and mk not in out:          # the first reader found wins the name
                out[mk] = (name, fam)
    return out


SAMPLE_COUNTIES = 30


def markers(county: str | None) -> int:
    fams = marker_families()
    # A COUNTY NEED NOT HAVE RUN EVERY PASS FOR THIS AUDIT TO MEAN SOMETHING.
    # The counting below is per marker: a county that has not run a family's
    # pass carries none of its markers and is simply not evidence about it.
    # Insisting on a fully finished county meant the audit ran only when the
    # whole state was idle — and it never is. It printed "no county has every
    # pass yet" and exited, inside a chain step that ends in `|| true`, so an
    # audit that checked nothing was indistinguishable from one that passed.
    if county:
        counties, why, note = [county], county, ""
    elif (finished := finished_counties()):
        counties, why = finished, f"{len(finished)} finished counties"
        note = ""
    else:
        # deterministic, bounded: the audit streams every record it is given and
        # shares a memory cgroup with whatever else the chain is running
        every = sorted(ic.counties_on_disk())
        counties = every[::max(1, len(every) // SAMPLE_COUNTIES)][:SAMPLE_COUNTIES]
        why = f"{len(counties)} of {len(every)} counties"
        note = " (no county has every pass yet, so they were sampled evenly by name)"
    if not counties:
        raise SystemExit("no county files on disk")
    fields = tuple(sorted({f for mk, (_, fam) in fams.items() for f in (mk,) + fam}))
    print(f"{len(fams)} markers over {why}{note}\n")
    # A CHECK THAT FOUND NOTHING TO CHECK MUST NOT READ AS A PASS. The pairings
    # are read from each row's SOURCE, and wrapping the rows to tidy their
    # whitespace made every row's source one comprehension line with no
    # parcel.* names in it. This found zero markers and printed "every marker
    # is backed by the layer its row reports" — a clean bill over nothing.
    if not fams:
        print("NO MARKER FAMILY WAS FOUND in sitelines — either no row gates on a "
              "marker, or the rows are wrapped in something inspect.getsource "
              "cannot see through. This proves nothing.")
        return 1
    flagged = {}
    totals = {mk: [0, 0, 0] for mk in fams}          # marker, family, parcels
    for c in counties:
        # COUNTED IN ONE STREAMING PASS. read_lite held a projected dict for
        # every parcel — 1.7 million of them on Harris, several gigabytes for
        # an answer that is four integers per marker. This audit runs at the
        # end of a chain, beside whatever is still working, in the same memory
        # cgroup; twice this session an unbounded read here or in a sibling
        # sweep was OOM-killed, once taking a statewide pass with it.
        per = {mk: [0, 0] for mk in fams}
        n_recs = 0
        try:
            for _apn, r in cadio.iter_records(os.path.join(ic.CAD, f"{c}.json")):
                if not isinstance(r, dict):
                    continue
                n_recs += 1
                for mk, (row, fam) in fams.items():
                    if r.get(mk) is not None:
                        per[mk][0] += 1
                    if any(r.get(f) is not None for f in fam):
                        per[mk][1] += 1
        except Exception as e:
            print(f"{c}: unreadable ({e})"); continue
        if not n_recs:
            continue
        for mk in fams:
            n_mk, n_fam = per[mk]
            t = totals[mk]
            t[0] += n_mk; t[1] += n_fam; t[2] += n_recs
            if n_mk and not n_fam:
                flagged.setdefault(mk, []).append(c)
    w = max([len(r) for r, _ in fams.values()] + [10])
    print(f"{'marker':30s} {'read by':{w}s} {'marker':>8s} {'layer':>8s}   counties with the marker and no layer")
    for mk, (row, fam) in sorted(fams.items()):
        n_mk, n_fam, n = totals[mk]
        bad = flagged.get(mk, [])
        note = f"{len(bad)}: {', '.join(bad[:4])}{' …' if len(bad) > 4 else ''}" if bad else "—"
        print(f"  {mk:28s} {row:{w}s} {100*n_mk/n if n else 0:7.1f}% {100*n_fam/n if n else 0:7.1f}%   {note}")
    if flagged:
        print(f"\n{sum(len(v) for v in flagged.values())} county-marker pairs carry a marker and none of "
              f"the layer it speaks for — either the layer is genuinely absent there, or the pass grew "
              f"a layer after that county was last stamped and the row is reporting an absence nobody measured")
        return 1
    print("\nevery marker is backed by the layer its row reports")
    return 0


SENSITIVE = ("_owner", "_legal", "_situs")
_WORD = re.compile(r"[A-Za-z]{6,}")
# THE RUN CHECK NEEDS THE WHOLE SEQUENCE, NOT THE DISTINCTIVE WORDS. _WORD keeps
# only words of six letters or more, which is right for "is this one word
# suspicious" and wrong for "did a phrase survive": in "SHALLOW WATER RANCH LLC"
# it keeps SHALLOW alone, so SHALLOW and WATER are not adjacent TOKENS however
# adjacent they are as WORDS, and a verbatim leak of the name could not form a
# run. A planted leak proved it before this line existed.
_ANYWORD = re.compile(r"[A-Za-z0-9']+")


def _phrases(value: object) -> list:
    """Consecutive word pairs and triples from a sensitive value, each holding at
    least one distinctive word — so "OF THE" cannot fire and "SHALLOW WATER" can."""
    ws = _ANYWORD.findall(str(value or ""))
    out = []
    for n in (3, 2):
        for i in range(len(ws) - n + 1):
            run = ws[i:i + n]
            if any(len(w) >= 6 for w in run):
                out.append([w.upper() for w in run])
    return out


def _template_words() -> set:
    """Every word the memo's own code can emit from a STRING LITERAL.

    A word the renderer can print with no owner input is not evidence that an
    owner name reached the page. The control memo was supposed to cancel these,
    and it cancels only the clauses the control parcel happens to render: a
    CONDITIONAL clause that fires for one parcel and not the control is
    indistinguishable from a leak. Upton's "SHALLOW" (industrialscore's
    "shallow rock or hardpan") and Hopkins's "ACTION" (sitelines' "formal
    action") were reported as findings for exactly that reason.

    String literals only, via ast — not the raw text. A word in a comment
    cannot reach a memo, and subtracting it could hide a real leak.
    """
    import ast, glob as _glob
    # ONLY THE MODULES THAT CAN RENDER A MEMO, reached from site_memo outward by
    # reading its IMPORT STATEMENTS.
    #
    # Two wrong versions preceded this one and each was caught by a planted leak.
    # Walking every loaded module under ROOT is far too wide: in the test process
    # that includes the TEST FILE, so a surname planted in a fixture became
    # "template vocabulary" and the detector went silent on the very leak the
    # fixture existed to catch. Walking runtime globals for module objects is too
    # NARROW: site_memo does `from sitelines import LINES`, and a dict carries no
    # __module__, so the file that writes most of a memo's sentences was missing
    # and every siteline template word would have been re-flagged.
    #
    # The import statements are the honest answer to "what code can write this
    # page", and they survive both a function-level import and a from-import of
    # a plain value.
    where = {}
    for d in ("platform/etl", "platform/bulk", "platform/portal", "."):
        for f in _glob.glob(os.path.join(ROOT, d, "*.py")):
            where.setdefault(os.path.basename(f)[:-3], f)
    seen, files = set(), []
    stack = ["site_memo"]
    while stack:
        name = stack.pop()
        f = where.get(name)
        if not f or f in seen:
            continue
        seen.add(f)
        files.append(f)
        try:
            with open(f, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                stack.extend(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                stack.append(node.module.split(".")[0])
    words = set()
    for f in files:
        try:
            with open(f, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                words.update(w.upper() for w in _WORD.findall(node.value))
    return words


def redaction(county: str | None, per_county: int, seed: int) -> int:
    """Render real memos and look for the parcel's own owner, legal and situs text.

    A distinctive word appearing in a memo is not proof by itself, and saying
    so honestly is what makes the check usable rather than a wall of noise.
    Three things explain a word innocently, and each is subtracted:

      the record's own public fields — La Salle parcels sit in COTULLA, on
      TRAVIS street, over the CARRIZO-Wilcox, and a situs address is a street
      in a town, so those words reach the memo from the city, road and aquifer
      fields it is entitled to print;

      the memo's own vocabulary — SURVEY, SUBDIVISION, DEVELOPMENT, Section
      and INTERSTATE are words a legal description and a memo template both
      use, which a control memo rendered for a DIFFERENT parcel in the same
      county cancels without a hand-kept stopword list;

      and the county's own name — Austin County legal descriptions say AUSTIN
      and so does any memo that names the market.

    What survives all three is a word that reached this memo from this
    parcel's owner, legal description or situs and from nowhere else.
    """
    counties = [county] if county else finished_counties() or ic.counties_on_disk()
    rnd = random.Random(seed)
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    import site_memo as sm
    leaks, weak, n, read = [], [], 0, 0
    TEMPLATE = _template_words()
    for c in counties:
        try:
            # Streamed, and the WHOLE record for the ones kept: the memo reads
            # every field, and the point is to check what a real one renders.
            # Loading the county whole to find them is what OOM-killed this
            # sweep and, once, the statewide pass running beside it.
            picks = _sample(os.path.join(ic.CAD, f"{c}.json"), per_county + 1, rnd,
                            lambda r: r.get("location.lon") is not None
                            and any(r.get(s) for s in SENSITIVE))
        except Exception as e:
            print(f"{c}: unreadable ({type(e).__name__} {e})")
            continue
        if len(picks) < 2:
            continue
        read += 1
        gates = sm.gates_for(c)
        c_apn, c_rec = picks[0]
        control = sm.memo(c, c_apn, c_rec, None, None, gates).upper()
        for apn, rec in picks[1:]:
            n += 1
            try:
                text = sm.memo(c, apn, rec, None, None, gates).upper()
            except Exception as e:
                leaks.append((c, "RAISED", f"{type(e).__name__} {e}"))
                continue
            public = " ".join(str(v) for k, v in rec.items()
                              if k not in SENSITIVE and isinstance(v, (str, int, float))).upper()
            for s in SENSITIVE:
                toks = [t.upper() for t in _WORD.findall(str(rec.get(s) or ""))]
                # WORD BOUNDARIES, NOT SUBSTRINGS. The tokens are extracted with
                # a word regex and were then tested with plain `in`, so a short
                # owner token matched inside any longer memo word: DESIGN inside
                # "designation" flagged Lubbock, INCORPORATED inside
                # "unincorporated" flagged Parker. The module's own docstring
                # already warns about this shape twice, for "0 acres" inside
                # "5.0 acres"; the same mistake was live here.
                hit = [T for T in toks
                       if re.search(rf"\b{re.escape(T)}\b", text)
                       and not re.search(rf"\b{re.escape(T)}\b", public)
                       and not re.search(rf"\b{re.escape(T)}\b", control)
                       and T != c.upper()]
                # A RUN OF ADJACENT OWNER WORDS, IN ORDER, IS THE REAL SIGNATURE
                # and outranks every excuse below. One common word can arrive
                # from the template; "SHALLOW WATER" arriving in that order,
                # from an owner reading "SHALLOW WATER RANCH LLC", cannot.
                run = any(re.search(r"\b" + r"\s+".join(re.escape(w) for w in ph) + r"\b", text)
                          for ph in _phrases(rec.get(s)))
                for T in hit:
                    if run or T not in TEMPLATE:
                        leaks.append((c, s, T))
                    else:
                        weak.append((c, s, T))
    print(f"{n} parcels across {read} counties, each memo checked against the parcel's own "
          f"owner, legal description and situs")
    # A privacy check that read nothing and reported "clean" is the worst
    # possible outcome: it looks like assurance and carries none.
    if not n:
        print("NO PARCEL WAS READ — this proves nothing; check that cad_local holds "
              "the county and that its records carry _owner/_legal/_situs")
        return 1
    # SHOWN, NOT SUPPRESSED. A word the renderer can emit on its own is a weak
    # signal, not a non-signal, and a check that silently drops its weak tier is
    # one nobody can audit. These do not fail the run.
    if weak:
        agg = {}
        for c_, f_, t_ in weak:
            agg.setdefault(t_, set()).add(c_)
        print(f"\n{len(weak)} word(s) matched but the memo's own templates can print them "
              f"without any owner input — reported, not counted:")
        for t_, cs in sorted(agg.items(), key=lambda kv: -len(kv[1]))[:12]:
            print(f"   {t_:22s} {len(cs)} county(ies)")
    if leaks:
        print(f"\n{len(leaks)} findings:")
        for x in leaks[:20]:
            print(f"   {x[0]}  {x[1]}  {x[2]}")
        return 1
    print("nothing from _owner, _legal or _situs reaches a memo that the record's own "
          "public fields, the memo's boilerplate, the memo's templates or the county's "
          "name do not explain")
    return 0


# Each pattern is anchored against the false positive that first fooled it.
# (?<![\d.,]) keeps "0 acres" out of "5.0 acres" and "0 mi" out of "50 mi";
# (?<![\d.]) keeps "1 acres" out of "18.1 acres" and (?<! and ) "1 feet" out
# of a rule's two figures, "2 and 1 feet"; the space check runs on a
# stripped line, because markdown list indentation is not a defect.
PROSE_CHECKS = (
    (re.compile(r"(?<![\d.,])0 (acres?|mi|km|m|ft|MW|kV|af|acre-ft)\b"),
     "a quantity rounded to zero"),
    (re.compile(r"\bNone\b"), "a Python literal"),
    (re.compile(r"\bnan\b|\bNaN\b|\binf\b"), "nan or inf"),
    (re.compile(r"(?<![\d.])(?<! and )1 (acres|miles|feet|years|days|lots|parcels|penalties|actions|quarters)\b"),
     "one of something, pluralised"),
    (re.compile(r"  +"), "a run of spaces from the source"),
    (re.compile(r"·\s*·|·\s*$|—\s*—"), "an empty separator"),
    (re.compile(r"\bundefined\b|\bnull\b", re.I), "a JavaScript placeholder"),
    (re.compile(r"\{|\}"), "an unformatted brace"),
)


def _engine_lines(county: str, rec: dict) -> list:
    """(where, sentence) for what the readiness engine says of this parcel, against each use. The lines stand in the
    answer's "detail": "components" holds each one's score and coverage alone, and read from there none of them was ever
    scanned (until 2026-12-30)."""
    sys.path.insert(0, ROOT)
    import readiness as rdy
    rec = dict(rec, **{"parcel.county": county})                                    # as the site page sets it
    out = []
    for use in rdy.TARGETS:
        try:
            r = rdy.readiness(rec, use)
        except Exception as e:
            out.append((f"readiness:{use}", f"RAISED {type(e).__name__} {e}"))
            continue
        for k, c in r["detail"].items():
            for key in ("facts", "estimates", "penalties", "confirm"):
                for line in c.get(key) or []:
                    out.append((f"readiness:{use}.{k}", str(line)))
    return out


def _surfaces(county: str, apn: str, rec: dict, gates: list) -> list:
    """(where, sentence) for everything this parcel would show a buyer."""
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    import sitelines, site_memo, personas
    rec = dict(rec, **{"parcel.county": county})
    out = []
    for name, fn in sitelines.LINES.items():
        try:
            v = fn(rec)
        except Exception as e:
            out.append((f"row:{name}", f"RAISED {type(e).__name__} {e}"))
            continue
        if v:
            out.append((f"row:{name}", v))
    try:
        for line in site_memo.memo(county, apn, rec, None, None, gates).splitlines():
            if line.strip():
                out.append(("memo", line.lstrip()))
    except Exception as e:
        out.append(("memo", f"RAISED {type(e).__name__} {e}"))
    out += _engine_lines(county, rec)
    try:
        pl = personas.fit_line(personas.fits(rec))
        if pl:
            out.append(("personas", pl))
    except Exception as e:
        out.append(("personas", f"RAISED {type(e).__name__} {e}"))
    # THE THREE ENGINES' OWN SENTENCES. Every sub-score carries drivers and
    # penalties, and those ARE the card a buyer reads on an industrial, energy
    # or solar lead. The sweep had never rendered them: it covered the site
    # rows, the memo, the readiness components and the persona line, which is
    # everything that renders in sitelines and readiness and nothing that
    # renders in the engines. The industrial card's own copy of the distance
    # bug was found by hand for exactly that reason.
    for mod_name in ("industrialscore", "energyscore", "solarscore"):
        try:
            eng = __import__(mod_name)
            sc = eng.score(rec)
        except Exception as e:
            out.append((mod_name, f"RAISED {type(e).__name__} {e}"))
            continue
        for key, sub in (sc.get("subscores") or {}).items():
            for line in list(getattr(sub, "drivers", []) or []) + list(getattr(sub, "penalties", []) or []):
                out.append((f"{mod_name}:{key}", str(line)))
    # And the price card's one sentence, which quotes acreage and dollars.
    try:
        import pricecard
        _ac = pricecard._num(rec.get("parcel.gross_acres"))
        card = pricecard.price_card({"acres": _ac,
                                     "land_value": rec.get("parcel.land_value") or rec.get("_mkt_value")},
                                    None, dev_score=70.0)
        pline = pricecard.price_line(card)
        if pline:
            out.append(("pricecard", pline))
    except Exception as e:
        out.append(("pricecard", f"RAISED {type(e).__name__} {e}"))
    return out


def _sample(path: str, k: int, rnd, want=lambda rec: True) -> list:
    """k random records from a county file, streamed.

    Reservoir sampling, because the alternative is what the first version did:
    load the county whole, list every candidate, then sample. That is fine for
    Llano and it is several gigabytes on Harris, and everything in this session
    shares one memory cgroup with whatever pass is running — the sweep was
    OOM-killed twice, and the first time it took a statewide pass down with it.
    The reservoir holds k records and reads each county once.
    """
    keep: list = []
    seen = 0
    for apn, rec in cadio.iter_records(path):
        if not isinstance(rec, dict) or not want(rec):
            continue
        seen += 1
        if len(keep) < k:
            keep.append((apn, rec))
        else:
            j = rnd.randrange(seen)
            if j < k:
                keep[j] = (apn, rec)
    return keep


def prose(county: str | None, per_county: int, seed: int) -> int:
    counties = [county] if county else finished_counties() or ic.counties_on_disk()
    rnd = random.Random(seed)
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    import site_memo as sm
    hits, examples, n, read = {}, {}, 0, 0
    for c in counties:
        try:
            picks = _sample(os.path.join(ic.CAD, f"{c}.json"), per_county, rnd,
                            lambda r: r.get("location.lon") is not None)
        except Exception as e:
            print(f"{c}: unreadable ({type(e).__name__} {e})")
            continue
        if not picks:
            continue
        read += 1
        gates = sm.gates_for(c)
        for apn, rec in picks:
            n += 1
            for where, text in _surfaces(c, apn, rec, gates):
                if text.startswith("RAISED"):
                    hits["a renderer that raised"] = hits.get("a renderer that raised", 0) + 1
                    examples.setdefault("a renderer that raised", (where, text))
                    continue
                for rx, why in PROSE_CHECKS:
                    if rx.search(text):
                        hits[why] = hits.get(why, 0) + 1
                        examples.setdefault(why, (where, text[:130]))
    print(f"{n} parcels across {read} counties, every sentence each would show")
    if not n:
        print("NO PARCEL WAS READ — this proves nothing")
        return 1
    if not hits:
        print("no defect found in any of them")
        return 0
    print()
    for why, c in sorted(hits.items(), key=lambda kv: -kv[1]):
        where, ex = examples[why]
        print(f"  {c:6d}  {why}")
        print(f"          {where}: {ex!r}")
    return 1


# A column has to hold enough values before "they all look numeric" means
# anything; one row that happens to read "12" is not a mistyped column.
INDEX_MIN_VALUES = 200
INDEX_SHARE = 0.95


# What a field's own name promises about the values under it. Bounds are
# generous on purpose: this mode exists to catch a SENTINEL or a unit error,
# not to police plausibility, and a sweep that cries wolf is a sweep nobody
# runs twice. Four of the first nine hits were the RULE being wrong, and each
# correction is written in rather than left for the next reader:
#   * a change percentage goes NEGATIVE and passes 100 — traffic falls, county
#     population shrinks, and a corridor can double
#   * slope in PERCENT passes 100 above 45 degrees; Bexar and Comal reach 212
#   * ELEVATION is signed: coastal Aransas and Brazoria dip below sea level
#   * acreage has no useful ceiling — Bastrop's biggest "district" is the
#     Brazos River Authority at 27.3 million acres, which is the Brazos basin
NUMERIC_PARQUET_TYPES = {"INT32", "INT64", "INT96", "FLOAT", "DOUBLE"}


def _range_rules():
    import re as _re
    rules = [
        (_re.compile(r"_fraction$"),                 0.0,    1.0,      "a share of one"),
        # SIGNED and generous, because a change percentage falls below zero and
        # a corridor's traffic can more than double. Skipping them outright
        # would have let a sentinel through in exactly the columns that carry
        # the widest real values.
        (_re.compile(r"_pct$"),                      -100.0, 1.0e5,    "a percentage"),
        (_re.compile(r"_(m|km|ft)$"),                0.0,    2.0e6,    "a distance"),
        (_re.compile(r"_\d+(?:mi|km|m|ft)$"),        0.0,    1.0e9,    "a count within a radius"),
        (_re.compile(r"_kv$"),                       0.0,    1000.0,   "kilovolts"),
        (_re.compile(r"_mw$"),                       0.0,    5.0e4,    "megawatts"),
        (_re.compile(r"_min$"),                      0.0,    1.0e4,    "minutes"),
        (_re.compile(r"_(years|yr)$"),               0.0,    300.0,    "years"),
        (_re.compile(r"_deg$"),                      -180.0, 360.0,    "degrees"),
        (_re.compile(r"_mag$"),                      -2.0,   10.0,     "an earthquake magnitude"),
        (_re.compile(r"_score$"),                    0.0,    100.0,    "a score"),
        (_re.compile(r"_(count|n)$"),                0.0,    1.0e9,    "a count"),
        (_re.compile(r"_per_1k$"),                   0.0,    1.0e5,    "a rate per thousand"),
        (_re.compile(r"_(sqft|m2|af|vpd|units)$"),   0.0,    1.0e12,   "a non-negative quantity"),
        # acreage has no useful ceiling in Texas: the Brazos River Authority is
        # a special district covering its whole basin, 27.3 million acres
        (_re.compile(r"_(acres|ac)$"),               0.0,    2.0e8,    "acreage"),
        (_re.compile(r"_(value|usd)$"),              0.0,    1.0e13,   "money"),
        (_re.compile(r"_(year|since|retire|created)$"), 1700.0, 2200.0, "a calendar year"),
        (_re.compile(r"_mbps$"),                     0.0,    1.0e7,    "megabits a second"),
        (_re.compile(r"_(actions|penalties|providers|qtrs_nc|xings|lots)$"),
                                                     0.0,    1.0e6,    "a count"),
        (_re.compile(r"_tons_us$"),                  0.0,    1.0e4,    "short tons"),
        # THE ONE BOUND THAT IS A REAL GEOGRAPHIC INVARIANT. Every parcel in
        # this index is in Texas; a centroid outside the state's envelope is a
        # swapped axis, a wrong CRS or a corrupt row, and none of those announce
        # themselves. Texas spans roughly 25.8-36.6 N and 106.7-93.5 W.
        (_re.compile(r"^location\.lat$"),            25.0,   37.0,     "a Texas latitude"),
        (_re.compile(r"^location\.lon$"),            -107.0, -93.0,    "a Texas longitude"),
        (_re.compile(r"^parcel\.(aadt|county_pop_2024|area_income|tract_jobs)$"),
                                                     0.0,    1.0e9,    "a non-negative quantity"),
        (_re.compile(r"^parcel\.wells_"),            0.0,    1.0e5,    "a well count"),
        (_re.compile(r"_per_acre$"),                 0.0,    1.0e9,    "money an acre"),
        (_re.compile(r"_per_sqmi$"),                 0.0,    1.0e7,    "a density a square mile"),
        (_re.compile(r"_cm$"),                       0.0,    1.0e4,    "centimetres"),
        (_re.compile(r"_est$"),                      0.0,    1.0e13,   "an estimate in money"),
        (_re.compile(r"_acres_prev$"),               0.0,    2.0e8,    "acreage on the previous roll"),
        (_re.compile(r"^parcel\.zoning_read$"),      0.0,    1.0e4,    "a count of cities read"),
        (_re.compile(r"_trains_day$"),               0.0,    1.0e4,    "trains a day"),
    ]
    # elev_m is a distance by suffix and signed in fact; it is excluded rather
    # than given a floor nobody can defend for the whole state
    return rules, {"parcel.elev_m"}


def ranges(county: str | None) -> int:
    """Check every numeric index column against what its own name promises.

    Reads PARQUET FOOTER STATISTICS ONLY — no data scan, so it costs no memory
    and can run beside a statewide pass. It found HIFLD's -999999 voltage
    sentinel stamped as a real kV on 23,033 parcels, and an ERCOT wind-repower
    row whose capacity is a NET CHANGE summed into "MW queued" until a county
    reported -27 MW under a signed agreement.

    It reports the columns it had NO RULE FOR by name. A range audit that
    silently skips two thirds of the schema and prints "all clear" is the
    failure this file keeps finding in other checks.
    """
    try:
        import duckdb
    except ImportError:
        print("duckdb is not installed; the range audit needs it")
        return 0
    import glob
    import build_index as bi
    rules, skip = _range_rules()
    con = duckdb.connect(config={"memory_limit": "600MB", "threads": 2})
    files = sorted(glob.glob(os.path.join(bi.INDEX, f"{county}.parquet" if county else "*.parquet")))
    if not files:
        print(f"NO INDEX FILE WAS READ from {bi.INDEX} — this proves nothing")
        return 1
    def rule(f):
        for rx, lo, hi, what in rules:
            if rx.search(f):
                return lo, hi, what
        return None
    bad: dict = {}
    checked, unruled = set(), set()
    for f in files:
        cty = os.path.basename(f)[:-8]
        for col, kind, mn, mx in con.execute(
                "select path_in_schema, any_value(type), min(try_cast(stats_min_value as double)), "
                "max(try_cast(stats_max_value as double)) from parquet_metadata(?) "
                "group by 1", [f]).fetchall():
            if col in skip:
                continue
            r = rule(col)
            if not r:
                # only a column the file actually stores as a number is a column
                # this mode could have checked; naming the strings as "unchecked"
                # would bury the ones that matter
                if str(kind).upper() in NUMERIC_PARQUET_TYPES:
                    unruled.add(col)
                continue
            checked.add(col)
            if mn is None or mx is None:
                continue
            lo, hi, what = r
            if mn < lo or mx > hi:
                e = bad.setdefault(col, {"what": what, "bound": (lo, hi), "lo": mn, "hi": mx, "counties": []})
                e["lo"] = min(e["lo"], mn); e["hi"] = max(e["hi"], mx)
                e["counties"].append(cty)
    print(f"{len(checked)} columns checked over {len(files)} county file(s), from footer statistics\n")
    for col, e in sorted(bad.items(), key=lambda z: -len(z[1]["counties"])):
        lo, hi = e["bound"]
        cs = sorted(e["counties"])
        print(f"{col}")
        print(f"   its name promises {e['what']} in [{lo:g}, {hi:g}]; the files hold "
              f"[{e['lo']:,.4g}, {e['hi']:,.4g}] in {len(cs)}/{len(files)} — {', '.join(cs[:5])}"
              f"{' …' if len(cs) > 5 else ''}")
    if not bad:
        print("every column with a rule sits inside the range its own name promises")
    # NAMING WHAT WAS NOT CHECKED IS THE POINT. A clean bill over a third of
    # the schema reads exactly like a clean bill over all of it.
    if unruled:
        print(f"\n{len(unruled)} numeric columns have no rule here and were NOT checked:")
        for n in sorted(unruled)[:40]:
            print(f"   {n}")
        if len(unruled) > 40:
            print(f"   … and {len(unruled) - 40} more")
    return 1 if bad else 0


def index_types(county: str | None) -> int:
    """Read the built index and report every string column whose values are
    numbers. Returns 1 when a column is mistyped or a name in the type rule
    names nothing."""
    try:
        import pyarrow.parquet as pq
    except ImportError:
        print("pyarrow is not installed; the index audit needs it")
        return 0
    import glob
    import build_index as bi
    bad = 0

    # 1. Names in the type rule that the schema never contains. A name that
    #    matches nothing is invisible: it reads as though the question had
    #    already been asked.
    declared = set(bi.field_set())
    dead = sorted(n for n in (set(bi.NUMERIC_NAMES) | set(bi.BOOL_NAMES) | set(bi.STRING_NAMES))
                  if n.startswith("parcel.") and n not in declared)
    if dead:
        bad = 1
        print(f"{len(dead)} name(s) in the type rule that no pass stamps and the schema never carries:")
        for n in dead:
            print(f"   {n}")
    else:
        print("type rule: every name it carries is a field the schema has")

    files = sorted(glob.glob(os.path.join(bi.INDEX, f"{county}.parquet" if county else "*.parquet")))
    if not files:
        print(f"NO INDEX FILE WAS READ from {bi.INDEX} — this proves nothing")
        return 1
    tot: dict = {}
    seen_types: dict = {}       # column -> {parquet type: [county, ...]}
    for f in files:
        # Batched, and only the string columns. Reading a whole county table at
        # once costs gigabytes on a giant — Harris is 350 MB of JSON across 320
        # columns — and this runs at the end of a chain, beside whatever else is
        # still working; it took the ETL suite down with it the first time.
        # One batch of the columns in question answers the same question.
        pf = pq.ParquetFile(f)
        for n in pf.schema_arrow.names:
            seen_types.setdefault(n, {}).setdefault(
                str(pf.schema_arrow.field(n).type), []).append(os.path.basename(f)[:-8])
        names = [n for n in pf.schema_arrow.names
                 if str(pf.schema_arrow.field(n).type) == "string"]
        if not names:
            continue
        for batch in pf.iter_batches(batch_size=50_000, columns=names):
            for name in names:
                e = tot.setdefault(name, [0, 0, []])
                for v in batch.column(name).to_pylist():
                    if v in (None, ""):
                        continue
                    e[0] += 1
                    try:
                        float(v)
                        e[1] += 1
                    except (TypeError, ValueError):
                        if len(e[2]) < 3:
                            e[2].append(v[:40])
    print(f"\n{len(files)} county index files, {len(tot)} string columns carrying values")

    # A HALF-REBUILT INDEX READS AS THE OLD ONE, silently. DuckDB unions the
    # county files by widening, so a column that is DOUBLE in the counties
    # already rebuilt and VARCHAR in the rest resolves to VARCHAR for the whole
    # state — a corrected type does nothing at all until the LAST county
    # carries it. Measured: with Llano alone rebuilt, typeof("parcel.aadt")
    # over the statewide read was VARCHAR across all 12,122,481 rows.
    mixed = {n: t for n, t in seen_types.items() if len(t) > 1}
    if mixed:
        bad = 1
        print(f"\n{len(mixed)} column(s) carry DIFFERENT types in different counties. DuckDB widens")
        print("on union, so the whole statewide read takes the older type until the rebuild finishes:")
        for n, t in sorted(mixed.items()):
            parts = ", ".join(f"{k} in {len(v)} ({v[0]}…)" for k, v in sorted(t.items()))
            print(f"   {n:44s} {parts}")
        print("Run build_index.py --stale to finish it.")
    flagged = []
    for name, (n, num, ex) in sorted(tot.items()):
        if n < INDEX_MIN_VALUES or num / n < INDEX_SHARE:
            continue
        if name in bi.STRING_NAMES:                   # declared an identifier, and it is
            continue
        flagged.append((name, n, num / n, ex))
    if flagged:
        bad = 1
        print(f"\n{len(flagged)} column(s) hold numbers and are typed as TEXT — a numeric screen over")
        print("these sorts them as strings and returns the wrong tracts without erroring:")
        for name, n, share, ex in sorted(flagged, key=lambda r: -r[1]):
            # Never round a share with exceptions up to 100%: a column that is
            # 99.997% numeric is a column with an answer in the 0.003%.
            pct = f"{share:6.1%}" if not ex else f"{min(share, 0.9994):6.1%}"
            tail = f"  {n - round(n * share):,} that are not: {ex}" if ex else ""
            print(f"   {name:44s} {n:9,d} values  {pct} numeric{tail}")
        print("\nEither type it in build_index (a suffix or a name) or, if it is an")
        print("identifier, declare it in build_index.STRING_NAMES so it stays text on purpose.")
    else:
        print("no string column holds numbers: every screening column is typed as what it is")
    return bad


# The map products, and the county whose public words act as the control.
LEAD_KINDS = ("", "industrial_", "energy_", "solar_")


def exports(county: str | None, control: str = "Bell") -> int:
    """Read the built lead exports and look for the roll's owner, legal and
    situs text in them. Returns 1 when a word survives every subtraction."""
    TEMPLATE = _template_words()
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    from export_leads import slug
    from enrich_legal import subdivision_of
    APP = os.path.join(ROOT, "platform", "app")

    def vocab(c: str, keep: set | None = None) -> tuple[dict, set]:
        """(the sensitive text of the parcels in `keep`, the county's public
        vocabulary) — streamed. Loading a county whole to build this was fine
        for Llano and killed the process on the giants: Harris is 350 MB of
        JSON and several gigabytes of Python. The public words are a set, and
        the only records worth holding are the ones an export actually names —
        about a thousand per county, not half a million."""
        v = {c.upper()}
        held: dict = {}
        for apn, rec in cadio.iter_records(os.path.join(ic.CAD, f"{c}.json")):
            if not isinstance(rec, dict):
                continue
            for k, val in rec.items():
                if k in SENSITIVE or not isinstance(val, (str, int, float)):
                    continue
                v.update(w.upper() for w in _WORD.findall(str(val)))
            if keep is not None and apn in keep:
                held[apn] = {k: rec.get(k) for k in SENSITIVE}
        return held, v

    counties = [county] if county else finished_counties() or ic.counties_on_disk()
    try:
        _, control_words = vocab(control)          # words only; no record is held
    except Exception as e:
        print(f"control county {control} unreadable ({type(e).__name__} {e}) — "
              f"without it every shared word reads as a leak")
        return 1
    leaks, files, feats = [], 0, 0
    for c in counties:
        paths = [leadfile.path_for(APP, f"leads_{k}{slug(c)}") for k in LEAD_KINDS]
        paths = [p for p in paths if p]
        if not paths:
            continue
        # The APNs the exports actually name, so the roll read holds only those.
        wanted: set = set()
        docs: dict = {}
        for path in paths:
            try:
                docs[path] = leadfile.load(path)
            except (OSError, ValueError, EOFError) as e:
                print(f"{os.path.basename(path)}: unreadable ({type(e).__name__} {e})")
                continue
            for ft in docs[path].get("features") or []:
                a = (ft.get("properties") or {}).get("apn")
                if a:
                    wanted.add(a)
        try:
            data, innocent = vocab(c, wanted)
        except Exception as e:
            print(f"{c}: roll unreadable ({type(e).__name__} {e})")
            continue
        allowed_county = innocent | control_words
        for path, doc in docs.items():
            files += 1
            rows = []
            for ft in doc.get("features") or []:
                props = ft.get("properties") or {}
                rec = data.get(props.get("apn"))
                if not isinstance(rec, dict):
                    continue
                feats += 1
                mine = set()
                for sfield in SENSITIVE:
                    mine.update(w.upper() for w in _WORD.findall(str(rec.get(sfield) or "")))
                # The one thing published on purpose: this parcel's plat name.
                mine -= (allowed_county | {w.upper() for w in
                                           _WORD.findall(str(subdivision_of(rec.get("_legal")) or ""))})
                # the raw word runs, for the promotion below
                phr = [ph for f_ in SENSITIVE for ph in _phrases(rec.get(f_))]
                rows.append((props, mine, phr))
            # THE PROPERTY'S OWN VOCABULARY, learned from the file rather than
            # kept in a list. The incentives line is a fixed sentence with one
            # variable in it — "designation", "deferral", "qualified" — and an
            # owner called OPPORTUNITY LAND LLC makes one of those words look
            # like a leak. A word is this property's vocabulary when it appears
            # there on at least two OTHER parcels that do not carry it in their
            # own owner, legal or situs text. A real description leaking into
            # one parcel's row is not subtracted by that.
            spoken: dict = {}
            for props, mine, _ in rows:
                for key, val in props.items():
                    if not isinstance(val, str):
                        continue
                    for w in set(_WORD.findall(val.upper())):
                        if w not in mine:
                            spoken[(key, w)] = spoken.get((key, w), 0) + 1
            # AND THE SAME TEMPLATE SUBTRACTION THE MEMO CHECK USES. The peer
            # test above needs a word to appear on two OTHER parcels in the same
            # property, which a RARE CONDITIONAL property never supplies:
            # "cotenancy", "habitat" and the lead notes fire on a handful of
            # features in a file, so a common word in one owner's name had
            # nothing to be cancelled against and was reported as a leak. A word
            # the exporter's own code can print is not evidence that an owner
            # name reached the map — and a RUN of adjacent owner words still
            # outranks the excuse, exactly as it does in the memo check.
            for props, mine, phr in rows:
                if not mine:
                    continue
                for key, val in props.items():
                    if not isinstance(val, str):
                        continue
                    V = val.upper()
                    run = any(re.search(r"\b" + r"\s+".join(re.escape(w) for w in ph) + r"\b", V)
                              for ph in phr)
                    for t in mine:
                        if not re.search(rf"\b{re.escape(t)}\b", V):
                            continue
                        if run or (spoken.get((key, t), 0) < 2 and t not in TEMPLATE):
                            leaks.append((os.path.basename(path), key))
    # THE OTHER TWO PRODUCTS ARE CHEAP TO CHECK AND WERE NEVER CHECKED. Both
    # are built from an explicit column list, which is exactly the argument
    # that held for the exporters right up until it did not.
    bad_cols = []
    try:
        import build_index as bi
        import pyarrow.parquet as pq
        import glob as _glob
        for f in sorted(_glob.glob(os.path.join(bi.INDEX, "*.parquet"))):
            # EXACT NAMES, not substrings. The first version of this line asked
            # whether "_owner" was IN the column name and flagged
            # parcel.roll_owner_changed — a boolean saying the owner on the roll
            # changed, which carries no name — for the same reason "\b0 acres"
            # once matched inside "5.0 acres". The roll's own text lives under
            # exactly these keys and nowhere else; a new one is declared in
            # SENSITIVE, which is where the rest of the code reasons about it.
            for n in pq.read_schema(f).names:
                if n in SENSITIVE:
                    bad_cols.append((os.path.basename(f), n))
            break                          # the schema is the union; one file states it
    except Exception as e:
        print(f"index columns not read ({type(e).__name__} {e})")
    try:
        from pmtiles.reader import Reader, MmapSource
        tiles = os.path.join(ROOT, "cad_local", "tiles", "parcels.pmtiles")
        if os.path.exists(tiles):
            with open(tiles, "rb") as fh:
                md = Reader(MmapSource(fh)).metadata()
            fields = sorted(k for lay in (md.get("vector_layers") or [])
                            for k in (lay.get("fields") or {}))
            leaked = [k for k in fields
                      if k.lower() in ("owner", "situs", "legal", "owner_name")
                      or k in SENSITIVE]
            print(f"parcels.pmtiles carries {len(fields)} fields: {', '.join(fields)}")
            if leaked:
                bad_cols += [("parcels.pmtiles", k) for k in leaked]
    except Exception as e:
        print(f"tiles not read ({type(e).__name__} {e})")
    if bad_cols:
        print("\nan owner, situs or legal column reached a built product:")
        for f, n in bad_cols:
            print(f"   {f}  column {n!r}")

    if not feats:
        print("NO EXPORTED FEATURE WAS READ — this proves nothing")
        return 1
    print(f"{files} lead export(s), {feats:,} features matched to their roll record, "
          f"control county {control}")
    if leaks:
        seen: dict = {}
        for f, k in leaks:
            seen.setdefault((f, k), 0)
            seen[(f, k)] += 1
        print(f"\n{len(leaks)} word(s) from a parcel's owner, legal description or situs "
              f"reached its own exported feature:")
        for (f, k), n in sorted(seen.items(), key=lambda r: -r[1])[:20]:
            print(f"   {f}  property {k!r}  {n} feature(s)")
        print("\nValues are withheld here on purpose — the file names the property to fix.")
        return 1
    if bad_cols:
        return 1
    print("no owner, legal description or situs text reached any exported feature, "
          "and no such column exists in the index or the tiles")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--county")
    ap.add_argument("--markers", action="store_true",
                    help="audit absence markers against the layers they speak for")
    ap.add_argument("--redaction", action="store_true",
                    help="check memos against the real owner, legal and situs values")
    ap.add_argument("--prose", action="store_true",
                    help="scan every sentence the product shows for defects")
    ap.add_argument("--index", action="store_true",
                    help="type every screening column against the values it actually holds")
    ap.add_argument("--ranges", action="store_true",
                    help="check every numeric index column against what its own name promises")
    ap.add_argument("--exports", action="store_true",
                    help="read the built map products against the roll they came from")
    a = ap.parse_args()
    if a.ranges:
        raise SystemExit(ranges(a.county))
    if a.index:
        raise SystemExit(index_types(a.county))
    if a.exports:
        raise SystemExit(exports(a.county))
    if a.markers:
        raise SystemExit(markers(a.county))
    if a.redaction:
        raise SystemExit(redaction(a.county, a.n, a.seed))
    if a.prose:
        raise SystemExit(prose(a.county, a.n, a.seed))
    rnd = random.Random(a.seed)
    if a.county:
        counties = [a.county] * a.n
    else:
        done = finished_counties()
        if not done:
            raise SystemExit("no county has every pass yet")
        counties = [rnd.choice(done) for _ in range(a.n)]
        print(f"{len(done)} counties have every pass; sampling {a.n}")
    for c in counties:
        # Streamed: centroids and acreage are all the pick needs; a giant loaded whole is eight gigabytes.
        data, _ = cadio.read_lite(os.path.join(ic.CAD, f"{c}.json"), ("location.lon", "parcel.gross_acres"))
        apns = [k for k, v in data.items() if isinstance(v, dict) and v.get("location.lon") is not None
                and (v.get("parcel.gross_acres") or 0) >= 2.0]
        if not apns:
            print(f"\n{c}: no parcel with a centroid and 2+ acres"); continue
        apn = rnd.choice(apns)
        print("\n" + "=" * 100)
        print("\n".join(explain(c, apn)))


if __name__ == "__main__":
    main()
