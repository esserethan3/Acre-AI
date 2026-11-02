# Operator actions — the four things only you can do

Everything a machine could do about these has been done (2026-08-26): the
documents are parsed, the polygons pulled, the feeds that answer are live.
These four need a person — three are under an hour combined. Ordered by value.

---

## 1. The Blanco call  (~10 min · unblocks the last lot-size gap)

Full script and numbers: [`county-call-sheet.md`](county-call-sheet.md).
The short version — call the **County Clerk** (830) 868-7357, not Development
Services, and ask:

> "Which document and revision date are the county's currently adopted
> subdivision regulations? The website serves a 1/23/2024 document marked
> *Draft pending Commissioners' Court approval* — is anything newer adopted,
> or does the March 1, 2016 version still govern? And in the adopted version,
> is the well-lot rule still a 5-acre minimum with total lots capped at
> acreage ÷ 6 (§300.180)?"

**Write-back:** in `county_rules.yaml` → Blanco → `lot_size_rules`, move
`candidate_value` into `value`, set `status: VERIFIED`, `source_type:
phone_confirmation` with the staffer's name/title/date and the section cited,
and file a records request for the adopted PDF as the backing document. Then
`python3 landspec.py` — Blanco should derive ready.

## 2. HTGCD re-verify  (~5 min · un-gates all of western Hays)

The Hays Trinity moratorium facts are past their 30-day TTL, and the district
site blocks non-browser clients — so this is a browser check, not a scrape:

1. Open https://haysgroundwater.com/ (their drought banner) and, if posted,
   the monthly Aquifer Health Assessment PDF.
2. Confirm: current stage (was **Emergency**), and whether the district is
   still refusing new production / non-exempt well permits.
3. **Write-back:** in `county_rules.yaml` → Hays → `groundwater_districts[0]`
   → `live_feed`, update the three `as_of` dates (`current_stage`,
   `new_permit_moratorium`, `curtailment_pct`) and `gates[0]`'s `as_of` to
   today, changing values only if the district changed them.
4. `python3 landspec.py` — the stale lines disappear; Hays derives ready the
   moment the facts are current (the gate itself still excludes well-strategy
   parcels while the moratorium HOLDS — that is correct, and now district-
   scoped, so eastern Hays parcels in BSEACD/EAA territory score regardless).

Same procedure, same visit for **Medina GCD** (https://medinagwcd.org/, also
browser-walled): update `counties → Medina → groundwater_districts[1] →
live_feed.current_stage`'s `as_of`. That is Medina's only remaining blocker.

## 3. The Travis email  (~5 min to send · up to 25% of western Travis yield)

Send to Travis County TNR (Development Services intake), in writing so the
interpretation is on file. Ready to paste:

> Subject: Interpretation request — single-family subdivision minimum lot
> size over the Trinity/Edwards, individual wells
>
> I'm evaluating unplatted acreage in western Travis County for a possible
> subdivision application and need to confirm how the county applies its
> minimum-lot-size standard for lots served by individual water wells over
> the Trinity/Edwards aquifers.
>
> The standard is stated as a 3-acre minimum lot size on centralized
> groundwater, with total lots not exceeding total acreage divided by four.
> For a 40-acre tract on individual wells: is the controlling read
> (a) BOTH conditions — 3-acre minimum AND at most 10 lots — or
> (b) EITHER condition?
>
> Could you point me to the section of the current standards this comes
> from, and confirm which reading the county applies at plat review? A
> written reply is appreciated so I can keep it in the project file.

**Write-back:** `county_rules.yaml` → Travis → the `conjunctive-vs-disjunctive`
item in `completeness.blocking_unverified`, plus the lot rule's note — cite
the reply's author, date, and section. Keep the email in `sources/travis/`.

## 4. Broker calibration  (~1 hr of a broker's time · validates everything)

The tooling exists and is blind by design:

    cd platform
    python3 etl/calibration_packet.py --county Burnet --n 10 --raw <parcels.json>

Hand `contacts/Burnet_calibration_packet.md` to a broker who prices Hill
Country land; they write a 0–100 read per parcel; then

    python3 etl/calibration_packet.py --score-responses <their answers>
    python3 landbacktest.py        # calibration section fills in

**Band coverage is the metric, not mean error** — high error inside honest
bands is an engine saying it's unsure; low coverage is a lying band. Two
hand-keyed reference parcels are also still waiting for `verified: true`
verdicts (landbacktest reminds on every run).

---

*When 1 and 2 are done, every county in the spec scores on verified rules
with fresh water facts — the ±40-band era ends entirely.*
