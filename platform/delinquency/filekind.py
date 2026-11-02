#!/usr/bin/env python3
"""
filekind — say what a county's published file IS, from what the county calls it.

THE PROBLEM THIS SOLVES. The statewide sweep collected 1,338 candidate files
across 127 counties and classified every one of those counties DISCOVERY_MEDIUM,
meaning "a person must read these". But 1,232 of the 1,338 carry the word
"certified" and 878 carry "appraisal": they are appraisal-district VALUE rolls,
and an appraisal roll is not a delinquency source. It says what property is
worth, not what is owed and unpaid. Reading 127 counties by hand to rediscover
that 127 times is the kind of work this layer exists to avoid.

WHAT IT IS NOT. This does not decide that a county has no delinquency data. It
decides what a NAMED FILE is, and only where the name is unambiguous. A file it
cannot place comes back UNKNOWN and its county stays in the review queue. The
asymmetry is deliberate: calling an appraisal roll "not delinquency" is safe
because the county titled it; calling an unrecognised file "not delinquency"
would be a guess.
"""
from __future__ import annotations
import re
from urllib.parse import unquote_plus

# A value roll published by an appraisal district. Certified, preliminary,
# supplemental, mineral, BPP — all of them are what property is WORTH.
APPRAISAL = re.compile(
    r"certified[-_ ]?(real|personal|mineral|bpp|apprais|adjusted|roll)|"
    r"apprais(al|ed)[-_ ]?(roll|data|export|info|header)|"
    r"(mineral|bpp|personal[-_ ]propert|real[-_ ]propert)[-_ ]?(roll|appraisal|data)|"
    r"prelim(inary)?[-_ ]?(value|roll|data|real|bpp|mineral|record|total)|"
    r"cert[-_ ]?roll|cert_roll|certified[-_ ]?roll|"
    r"mass[-_ ]?appraisal|appraisal[-_ ]?notice|notices|"
    r"parcel[-_ ]?cama|shapefile|gis[-_ ]?data|\bplat\b|"
    # Second pass, from the 277 files the first pass could not place. These are
    # the same appraisal exports under the names their districts happen to use.
    r"certified[-_ ]?export|public[-_ ]?download|as[-_ ]?of[-_ ]?certification|"
    r"(real|personal)[-_ ]?property[-_ ]?extract|top[-_ ]?ten[-_ ]?taxpayer|"
    r"export[-_ ]?layout|property[-_ ]?list|open[-_ ]?records|arb[-_ ]?|"
    r"certified[-_ ]?report|value[-_ ]?export|ownership|certified[-_ ]?values?|"
    # Wise labels one "Pacs Layout Update" under "Data Downloads" — the
    # record layout for the appraisal export, not a roll and not delinquency.
    r"pacs[-_ ]?layout|layout[-_ ]?(update|change)|"
    # Fourth pass. Every one of these is a phrase a county wrote beside the
    # file itself, recovered by relabel: Brazos "Download 2024 Certified Data",
    # Scurry "2026 Certified Complete Roll", Titus "2025 Certified as of Last
    # Supp", Garza "2026 Certified", Bastrop "2024 DATA EXPORT FILES",
    # Shelby "Supplemental Roll #23 - 2025" and "(Appraisal Transfer Layout)".
    r"certified[-_ ]?(data|complete|as[-_ ]?of)|certified[-_ ]?\w*[-_ ]?roll|"
    r"\b\d{4}\s+certified\s*$|data[-_ ]?export|suppl?(emental)?[-_ ]?roll|"
    r"appraisal[-_ ]?transfer|last[-_ ]?supp", re.I)

# The collector's own delinquency product.
DELINQUENT = re.compile(
    r"delinq|past[-_ ]?due|unpaid[-_ ]?(balance|account|tax)|"
    r"tax[-_ ]?suit|attorney[-_ ]?file|trwfile|wkldel|txtrwt", re.I)

# The foreclosure tail. A tax-sale notice, sheriff's or constable's sale list,
# resale list or struck-off inventory IS delinquency — it is the small end of it
# that reached judgment and sale, and it is never countywide coverage. It needs
# its own name for two reasons. Calling it DELINQUENT would promise a
# countywide roll that it is not. Letting it fall through dismisses it wrongly:
# San Saba's six sale notices were reading as APPRAISAL off "Notice_of_Sale"
# matching that pattern's "notices", and Morris' "Tax Sale - August 4, 2026"
# was unplaceable. Three counties publish this and none of them was named right.
SALE = re.compile(r"tax[-_ ]?sale|struck[-_ ]?off|sheriff'?s?[-_ ]?sale|"
                  r"constable'?s?[-_ ]?sale|notice[-_ ]?of[-_ ]?(re)?sale|"
                  r"\bresale\b|foreclos", re.I)

# The COLLECTOR's own product: the collection-transfer pair, a levy or tax
# roll, an "original tax amounts" export. Every one of these carries what was
# BILLED, and some of them also carry what is still owed — which is the only
# thing that makes a delinquency source. None of them can be settled from a
# filename, so each one sends its county to a person. This pattern therefore
# never closes a county; it opens one.
#
# Found by reading the sweep's own unplaced filenames: Midland publishes
# "2026-MIDLAND-CERTIFIED-COLLECTORS-3.zip" and "2023-COLLECTOR-FILE.zip",
# Callahan "2025-CALLAHAN-TAXROLL_TAXROLL_A03_1475.zip", Morris "Morris CAD
# 2025 Tax Roll.csv", Ector "ORIGINAL_TAX_AMOUNTS_RE-BPP-2025-10-25.ZIP".
# "assessor-collector" is the officer's statutory title, not a description of
# a file. Lipscomb's file list sits under a banner reading "ALL PUBLIC
# INFORMATION REQUESTS SHOULD BE SUBMITTED TO OUR COUNTY TAX ASSESSOR-COLLECTOR
# BY MAIL OR EMAILED", and that one word placed all twenty-two of its
# truth-in-taxation rate worksheets as collector products, which held the
# county in the review queue on the strength of a mailing address. The
# collector's PRODUCT still matches: Midland's "2023-COLLECTOR-FILE.zip" and
# "CERTIFIED-COLLECTORS-3.zip" have no "assessor" in front of them.
COLLECTION = re.compile(r"col{1,2}_dat|col{1,2}_tot|collection[-_ ]?(transfer|data)|"
                        r"colldata|coll[-_ ]?data|"
                        # ...and "collector" must be the product, not the office. King
                        # publishes "2024 Adopted Tax Rates with Collector Information" —
                        # the rate sheet with each unit's collector's contact details.
                        r"(?<!assessor)(?<!assessor[-_/ ])collector(?![-_ ]?(contact|info))|"
                        r"tax[-_ ]?roll|taxroll|levy[-_ ]?roll|"
                        r"orig(inal)?[-_ ]?tax|origtax|"
                        r"tax[-_ ]?statement|mineral[-_ ]?statement", re.I)

# Administrative noise: rates, budgets, forms, minutes.
ADMIN = re.compile(r"tax[-_ ]?rate|rate[-_ ]?history|exemption|budget|\bforms?\b|agenda|minutes|"
                   r"calendar|salary|policy|report[-_ ]?card|annual[-_ ]?report|"
                   r"hearing|notice[-_ ]?of[-_ ]?meeting|reappraisal[-_ ]?plan|"
    r"holiday|schedule|gis[-_ ]?map|tax[-_ ]?calc|effective[-_ ]?rate|"
    # Third pass, from the sweep's unplaced list: county finance
    # publishing that has nothing to do with the tax roll.
    r"check[-_ ]?register|debt[-_ ]?report|report[-_ ]?of[-_ ]?debt|"
    r"local[-_ ]?debt|transparency|contact[-_ ]?list|\bjobs\b|"
    r"employment|rendition|depreciation[-_ ]?table|\bdepbp\b|"
    r"year[-_ ]?rates|rates[-_ ]?for[-_ ]?all|supporting[-_ ]?documentation|"
    r"electric[-_ ]?water|water[-_ ]?usage|partial[-_ ]?exemption|"
    # Terry publishes "2025 HB 2338 Required Posting" — downloaded and
    # read: the statutory truth-in-taxation table of adopted, NNR, M&O,
    # debt and VAR rates by taxing entity. Administrative, not a roll.
    r"hb[-_ ]?\d{3,4}|required[-_ ]?posting|"
    # Houston labels one "2026 Download" under the heading "TNT
    # Calculation Data" — TNT is Truth in Taxation, the rate worksheet.
    r"\bTNT\b|rate[-_ ]?calculation|calculation[-_ ]?(data|work)|"
    r"truth[-_ ]?in[-_ ]?taxation|worksheet|newsletter|depreciation|"
    # Loving and Wilbarger each publish a "Location Code Jurisdiction
    # Information" CSV beside their appraisal rolls: the table of taxing-unit
    # codes, reference data for reading the roll. It was being placed only
    # because "INFORMATION" contains "form", which is not a reason; named for
    # what it is, it is administrative.
    r"jurisdiction|location[-_ ]?code|"
                   r"utilit|staxfull|mtrffull|petrofull|iftafull|all-reports", re.I)

# Mapping layers. A county that publishes its parcel boundaries, roads, plats
# and flood zones has published geography, not money owed. Tyler publishes
# twenty-five of these and not one of them is a tax file.
GIS = re.compile(r"parcels?[-_. ]|[-_. ]parcels?\b|^parcels?\b|boundar|"
                 r"abstracts?[-_. ]?plat|subdivision[-_ ]?plat|city[-_ ]?(limits|blocks)|"
                 r"original[-_ ]?(township|city)[-_ ]?plat|"
                 r"\broads?\b|streams?|pipelines?|elevations?|voter[-_ ]?precinct|"
                 r"school[-_ ]?district|commissioner|oil[-_ ]?gas[-_ ]?unit|"
                 r"flood[-_ ]?(zone|data)|fema|maps?[-_ ]?(file|book)|\.gdb|\bshp\b|"
                 r"shape[-_ ]?files?|mapping[-_ ]?shape|"
                 r"\babstracts?\s*$|\bESD[S0-9]?\b|water[-_ ]?district|school[-_ ]?lines|"
                 r"gis[-_ ]?file", re.I)

ORDER = ("DELINQUENT", "SALE", "COLLECTION", "APPRAISAL", "GIS", "ADMIN", "UNKNOWN")


# Vendor download endpoints carry the real filename in a query parameter and a
# meaningless verb in the path: chamberscad.org/Forms/ZipFileDownload?subPath=
# Data Records&fileName=2026+Certified+Values.zip. Matching the whole URL let
# the path decide — every file on that platform matched ADMIN's "form" from
# "/Forms/", which quietly turned files this module cannot place into files it
# had placed, and closed counties that should have stayed in review.
_FILENAME_PARAM = re.compile(r"(?:^|[?&])(?:file_?name|file|f|name|doc)=([^&]+)", re.I)


def _called(url: str) -> str:
    """What the county calls this file: the fileName parameter if the host uses
    one, else the last path segment. Never the directory path.

    The name arrives URL-encoded, so "2025+Certified+Appraisal+Roll.csv" has to
    become "2025 Certified Appraisal Roll.csv" before any pattern sees it —
    otherwise every word boundary in the name is a "+" that no pattern matches,
    and a plainly-titled appraisal roll comes back unplaceable."""
    m = _FILENAME_PARAM.search(url or "")
    raw = m.group(1) if m else (url or "").split("?")[0].rstrip("/").rsplit("/", 1)[-1]
    return unquote_plus(raw)


def kind(url: str, text: str = "") -> str:
    """What this file is. DELINQUENT wins over everything: a file naming
    delinquency is the one thing we must never explain away."""
    text = text or ""
    # A delinquency signal counts wherever it appears, path included — a file
    # under /delinquent/ is a lead even when its own name is data.zip.
    if DELINQUENT.search(f"{url} {text}"):
        return "DELINQUENT"
    # Everything that DISMISSES a file must read only the file's own name and
    # the county's own link text, so a directory name can never dismiss it.
    label = f"{_called(url)} {text}"
    if SALE.search(label):
        return "SALE"
    if COLLECTION.search(label):
        return "COLLECTION"
    if APPRAISAL.search(label):
        return "APPRAISAL"
    if GIS.search(label):
        return "GIS"
    if ADMIN.search(label):
        return "ADMIN"
    return "UNKNOWN"


# A label of the shape "<what it is> - <whose it is>" describes on the left and
# names on the right, and the name is a government body, so it reads like a
# subject: Lipscomb's "2023 Tax Rate Calculation Worksheet - Farm Market Road"
# and "- North Plains Water District" were placed as mapping layers off "Road"
# and "Water District" while the words that say what the file IS sat in front
# of the dash. So the description is read on its own first. A head that says
# nothing ("2024 - Certified Appraisal Roll") places nothing and the whole
# label is read as before, and DELINQUENT is already settled before any of
# this, so nothing here can dismiss a delinquency signal.
_DESCRIBES = re.compile(r"^(.{4,}?)\s+[-\u2013\u2014]\s*\S")


def words(f: dict) -> str:
    """Everything the county wrote about this file: the link's own text and the
    heading it sits under. A label of "2024" says nothing; the same link under
    a heading reading "Delinquent Tax Roll Reports" says everything, and the
    heading is as much the county's own description as the anchor is."""
    return f"{f.get('text') or ''} {f.get('section') or ''}".strip()


def kind_of(f: dict) -> str:
    """What the county SAYS beats what the file happens to be called.

    Delta publishes `...APPRAISAL_ABSTRACT_SUBDV-2024-Certified-Tax-Roll.zip`
    under a heading reading "Certified Appraisal Rolls". The filename contains
    "Tax-Roll", which is collector vocabulary, so the filename alone sends the
    county to a person; the district's own heading says plainly that it is an
    appraisal roll. Between the two, the county's words are the better
    evidence — they are a description, and a filename is a filename.

    So the county's own words are read first, on their own. Only if they place
    nothing does the filename get a say. DELINQUENT still wins over everything
    at both stages, so nothing here can explain away a delinquency signal."""
    url, said = f.get("url", ""), words(f)
    # DELINQUENT first, against EVERYTHING. Reading the county's words before
    # the filename is only safe if it cannot dismiss a delinquency signal: a
    # file at /delinquent/data.zip sitting under a heading that reads
    # "Certified Appraisal Rolls" must still come back DELINQUENT, and without
    # this line the words-first stage places it as an appraisal roll and the
    # path is never read. That is exactly the failure this module exists to
    # prevent, and it survived one test run before being caught.
    if DELINQUENT.search(f"{url} {said}"):
        return "DELINQUENT"
    if said:
        head = _DESCRIBES.match(f.get("text") or "")
        if head:
            by_head = kind("", head.group(1))
            if by_head != "UNKNOWN":
                return by_head
        by_words = kind("", said)
        if by_words != "UNKNOWN":
            return by_words
    return kind(url, said)


def summarise(files: list) -> dict:
    """{kind: [urls]} for a county's candidate files."""
    out = {}
    for f in files or []:
        out.setdefault(kind_of(f), []).append(f.get("url", ""))
    return out


def verdict(files: list) -> tuple:
    """(resolution, why). resolution is 'no_delinquency_file' when every file
    is accounted for and none of them is delinquency or an unread collection
    export; 'review' otherwise."""
    s = summarise(files)
    if s.get("DELINQUENT"):
        return "delinquency_file_present", (
            f"{len(s['DELINQUENT'])} file(s) whose own published name states delinquency")
    if s.get("SALE") and not s.get("COLLECTION") and not s.get("UNKNOWN"):
        return "sale_list_only", (
            f"the only delinquency material published is {len(s['SALE'])} foreclosure sale "
            f"notice(s) — the tail of delinquency that reached judgment and sale, never a "
            f"countywide roll")
    if s.get("COLLECTION"):
        return "review", (
            f"{len(s['COLLECTION'])} collector-side file(s) — a collection-transfer export, levy "
            f"roll or tax roll carries what was billed and may or may not carry what is still "
            f"owed; a person reads the county's own description of it")
    if s.get("UNKNOWN"):
        return "review", f"{len(s['UNKNOWN'])} file(s) this cannot place from their names"
    if not files:
        return "no_files", "the probe found no downloadable file at all"
    bits = ", ".join(f"{len(v)} {k.lower()}" for k, v in sorted(s.items()))
    return "no_delinquency_file", (
        f"every downloadable file the probe found is identified by its own published name as "
        f"something other than delinquency ({bits})")


# What each kind MEANS, in words an auditor can check against the file itself.
MEANS = {
    "DELINQUENT": "the collector's delinquent / unpaid-account product",
    "SALE": "a foreclosure sale notice or struck-off list — delinquency that reached judgment "
            "and sale, never countywide coverage",
    "COLLECTION": "a vendor collection-transfer export, which carries bills and may or may not "
                  "separate delinquent ones",
    "APPRAISAL": "an appraisal district value roll — what property is worth, not what is owed",
    "GIS": "a mapping layer — parcel boundaries, roads, plats, flood zones",
    "ADMIN": "administrative material (tax rates, exemptions, budgets, forms, notices)",
    "UNKNOWN": "a file whose published name does not say what it contains",
}
