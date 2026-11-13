# A reporting entity's dossier, and Martin County's five cases (2026-11-11)

The oil-and-gas roadmap Ethan supplied makes a well-and-acreage dossier the first product and Martin County the
first county. Its first stage ends when "Representative single-well, multi-well, inactive, horizontal and
transferred cases reconcile to source records without double counting." It says of the demonstration: "A strong
first demonstration would show a complete Martin County dossier with uncertain points clearly exposed."

`platform/etl/oildossier.py` assembles a dossier from the statewide layers: production by reporting entity
(`oil-production.md`), where it went (`oil-dispositions.md`), the operators by number (`oil-operators.md`), the
counties (`oil-counties.md`), EIA's prices (`oil-prices.md`), the well bores (`data/oil/wells/`) and the oilfield
lens around them. `platform/bulk/build_dossier_cases.py` chooses five Martin County entities by rule and holds each
to RRC's own rows a second time.

## The unit is the reporting entity

Texas reports oil by lease and gas by gas well. A dossier is of one reporting entity, keyed as the production store
keys it (`O-10-045664`: an oil lease, the dump's district number, RRC's lease number). Its production is never
divided among its wells, because no report divides it. A well bore that has also reported on another entity is named
with that entity, whose production stays its own.

`oildossier.for_wells(apis)` takes a tract's well bores and returns one dossier for each entity they report on, each
entity once however many of the wells are on it. That is the path from a tract to its production, and the roadmap's
first check, "A lease's production is counted once when portfolios or counties are totaled.", is the rule it keeps.

## From a tract to its well bores

`oildossier.wells_on(tract)` takes a tract's polygon and lists the well bores that touch it, in three ways:

| how a bore is listed | basis | what is tested |
|---|---|---|
| its surface location lies in the tract | reported | RRC's surface location, from the Full Wellbore file (WGS84), against the polygon as given |
| its bottom spot lies in the tract | reported | RRC's bottom spot, from its Well Bottom Location table (NAD83), the same way |
| the straight line between the two crosses the tract | estimate | a horizontal with both points outside the tract; the line is drawn here, not surveyed |

Each bore listed carries the distance from each of its points to the tract's boundary, in feet, whichever side the
point is on. A bore listed by its line carries the length of that line inside the tract. A point a few feet from a
boundary could in truth be on either side of it. No accuracy is read here for RRC's positions or for the polygon, so
the distance is given and nothing is rounded into a yes.

The third way is an estimate and is labelled one. No directional survey is read. A lateral is drilled along a
planned path, not along the straight line between its ends, so a bore that bends round the tract is listed and one
that reaches it off the line is not. The roadmap asks for the distinction, "Distinguish surface, surveyed
trajectory, bottom hole, inferred line and unit polygon.", and sets the check a line cannot pass alone: "Horizontal
relations survive a manual comparison with actual survey and unit documents."

Only the bores whose surface location is within 5 mi of the tract are looked at. In the wells store as built
(1,013,858 well bores, 149,998 of them horizontal) 147,109 horizontals have both points, and 21 of those have
points more than 5 mi apart, the farthest 625 mi, farther than any hole is drilled, so one of its two positions is
wrong. Ten bores have no surface location on RRC's file; the wells store keeps each at its bottom spot, and each is
listed by that and said so. 28 horizontals have no bottom spot, and can be listed only by their surface location.

`oildossier.for_tract(tract)` returns those bores, the entities they report on with the tract's bores on each, the
bores that report on no entity, one dossier for each entity, and what a polygon cannot say. A well bore on a tract
is not a well on its minerals: the lease or unit that joins a tract to a well is in RRC's plats and the county's
records, and none is read here.

## Ten questions, each answered in statements

The sections are the roadmap's ten questions, in its order and its words:

1. What exactly is the asset or interest being evaluated?
2. Which wells, underground paths and documented units relate to it?
3. What production is actually reported, for which entity, through which month?
4. How does it compare with genuinely similar wells?
5. What do geology and completion evidence support, and what is missing?
6. Which rights and fractions are documented, and what title questions remain?
7. What water, disposal, power and transport options have evidence behind them?
8. Which permits, operating issues or closure obligations need investigation?
9. What cash-flow range follows from the disclosed ownership, price and cost assumptions?
10. Which three unanswered questions could most change the decision?

A section is a list of statements and a list of what is not known. A statement is a sentence, the kind of fact it
is, and the stores it opens to with the date each was read:

| basis | what it means |
|---|---|
| reported | as an operator or an agency filed or published it, and its source holds it |
| estimate | the source's own estimate, or a rough figure a store derives and labels as one |
| calculated | arithmetic here on reported figures, the arithmetic stated in the sentence |
| context | a published benchmark, or what the stores hold around the wells: not a fact about this entity |

A sentence labelled reported carries a figure a store derives only where the sentence says how: a landing formation
"by the formation tops filed for it and around it", a water figure "an estimate, not a measurement". What a
question asks that no store holds goes in the section's `unknown` list, in words. Nothing is guessed, and an unknown
is never filled in from a neighbour.

## What each section reads

- **1, the asset.** The entity's kind, number and RRC district; the county or counties RRC's county table puts its
  wells in, a split between counties said as RRC's estimate; the operator number on its reports, RRC's P-5 status
  for that number in RRC's words, and how many leases and gas wells that number reported on in twelve months; every
  operator number that has reported it, with the month each took over. The interest being evaluated, its size, the
  acreage and RRC's names for the lease and its operator are not known here, and the section says so.
- **2, the wells.** The well bores on file for it, by API number, from the production store's index, which joins the
  dump's completion table to the Full Wellbore file's filings; how many are horizontal, marked plugged or carry a
  shut-in date; any that also reported on another entity; any that carry RRC's allocation or production sharing
  agreement flag; for how many of them RRC's Full Wellbore file marks a directional survey as filed; where every other
  bore on file was plugged before its first month on file with production, whose its months are; where they were all
  plugged by a later month, from when its months are one bore's; and each bore's dates in date order, by the rule
  below. The path of a bore and the unit behind a horizontal are not known here: the mark says a survey is on file at
  RRC, and no survey is read.
- **3, the production.** The months of its cycle in three states (filed with a volume, filed with nothing, not
  filed), its sums over the filed months, its last twelve months, the twelve months to its last filed month against
  the twelve before (by the rule below), any month flagged not filed that carries a figure, any closed month a later
  dump changed, and where its oil and gas went in the latest full calendar year, by RRC's disposition codes.
- **4, similar wells.** By the rule below.
- **5, geology and completion.** For each well bore, what the wells store holds: depth (true vertical for a
  horizontal), completion date, lateral length, the formation it landed in by the formation tops filed, casing, the
  frac job disclosed to FracFocus, its parent or child class, and its latest test.
- **6, rights.** RRC's records name an operator by number and say nothing of ownership. No recorded document is
  read into a dossier yet, so every item of title is listed as not known.
- **7, water, disposal, power, transport.** The oilfield lens at the mean of the wells' surface points: each of its
  rows with its own reach and its stores' dates. The rows were written for a parcel and speak of that point as the
  centroid; the section's first statement says so. Beside the lens, five site lines are read at that point (since
  2026-11-11) from fields `pointsite.py` measures there by the bulk passes' own rules, from layers held here: the
  retail electric territories over the point; the nearest active rail line with its class, its owner's reporting mark
  and its subdivision; TxDOT's count at the nearest station within 3 km; the nearest state highway, the nearest
  interstate and the nearest freeway exit within 25 miles; and the nearest posted or closed bridge and the nearest
  coded clearance within 5 miles, from the National Bridge Inventory. They say there what they say of a parcel: a
  territory is not a rate or a capacity, a distance to a line is not a spur, a count is the road's at the station, a
  centreline distance is not access, and a structure is a point near and not a route a truck must take. The highway
  layer is new: `build_highways.py` pulls the interstate, US, state highway, loop, spur, toll and business systems of
  TxDOT's Roadway Inventory for the whole state, with the generalisation `highway_bulk.py` pulls a county's at, and
  writes nothing unless the segments read are the segments the service counts (208,178 on 2026-11-11, 987 highways,
  TxDOT's data last edited 2026-10-30). A point is boxed by its own reach in every direction, so its figure is the
  nearest within that reach; a parcel's can stop at its county's box. The distance to a transmission line or a
  substation is not measured at a point, since no statewide layer of them is held, and the section lists it as not
  known with that reason, as it does the roads between the point and the highway. A row that searched its stores and
  found nothing is a statement too: it says nothing is on record and what was searched, and it opens to the stores
  searched and their dates. The section then lists what such an absence leaves open, the roadmap's limit being "No
  matching record is not a clean bill of health." A row whose store is not built yet was not searched, and is listed
  as not known.
- **8, permits and obligations.** The shut-in dates on its well bores and, for each bore marked plugged, the dates
  on its plugging record; its plugged bores' latest W-3s, their plugs against the depth of usable water each gives;
  its operator's standing where the P-5 status is not the active one; the operator number's
  financial assurance option; and the lens's rows on
  drilling permits, inspection violations, loss reports, orphan wells and seismicity, a row with nothing on record
  said as in section 7 and with the same caution. Its own well bores' drilling permits stand before the rows around
  it: the permits RRC's Drilling Permit Master holds for each bore by API number, each with its permit number, its
  issue date, its type of application in the words of RRC's manual, its horizontal or directional flag, the total
  depth on the permit and its spud date. The store keeps the permits issued, or with a well spudded under them, in
  the ten years to its file's date, so a lease drilled before then has none there; the sentence gives the window, and
  the bores with no permit in the store are listed as not known. A permit with no spud date that had not expired on
  the file's date is said apart. The sentence ends by saying that a permit is leave to drill, not a well drilled;
  the roadmap's limit is "A permit is not a drilling commitment." After the permits come the bores' own records
  from the Full Wellbore file, by the rule below.
- **9, cash flow.** Its last twelve months' gross volumes, and EIA's Texas first purchase price for those months
  as a range. The price is never multiplied by the volume. The roadmap's limit is the reason: "Market benchmark
  price is not realized net price. Reported production is not profit." A cash-flow range needs the interest's
  decimal, the realized price, taxes and costs, and the section lists them as not known.
- **10, three open questions.** By the rule below.

## Similar wells, by rule

A comparison is made only for an entity that is one horizontal well's own: the only well bore on file for it, or the
one left when every other bore on file was plugged before its first month on file with production (the production
index's `sole_producer`, from 2026-11-12), on no other entity. A bore left alone only from a later month (`sole_from`)
is not: its entity's first year was its lease's. Its like are the horizontals within the design read's 3 mi that are
each their own entity's alone in the same way, with a first year and a lateral length on file; whose first year is on
file as a year; that landed in the same formation by the formation tops filed for each; and that first produced within
24 months of it. Five are needed. The figure compared is the first twelve months in barrels of oil equivalent per
1,000 ft of lateral, gas at 6 mcf to the barrel.

Texas reports oil by lease, so most horizontals share a lease and have no first year of their own. The sentence
counts them out loud at each step, so a reader sees how few wells a like-for-like comparison rests on. Where fewer
than five are left, no comparison is made and the counts are given as the reason.

A first year is on file as a year where its twelve months are all filed in the production store, with production in at
least nine of them: the design read's test (`oilfield-water.md`, 2026-11-11), asked here of the well and of each of
its like, each from the months of the one entity it is alone on. A month not filed is not a zero, and a year mostly
shut in is not what a well makes. Until 2026-11-11 the comparison took a first year as the wells store sums it, and
that sum is of whatever months are on file. Round API 42-317-43150, 7 of the 43 wells with a first year of their own
had begun within the dump's last eleven months, the newest in its last month with one month on file, and each passed
for a year. Round API 42-389-35661 at Orla the test sets aside 19 of 158: 12 so begun, and 7 with all twelve filed and
production in fewer than nine. Where the well's own first year fails the test no comparison is made, and its months
filed and producing are given as the reason: 11 of twelve filed for the first of those two wells, seven of twelve
producing for the second.

Of Martin County's 2,095 entities that are one horizontal well's own, a comparison was made for 1,614 and is made for
1,444. For 167 of the 170 the well itself began within the dump's last eleven months, and the sentence had said a
first twelve months of what it had made so far. One has a month of its twelve not filed, and two are left with fewer
than five wells like them. Of the 1,444, 380 are said from another count of wells or with another median: it rose in
298 and fell in 51, by 1.5% at the middle and by as much as 71%, for `O-10-062027`, where 13 of the 26 wells like it
are set aside and the median reads 23,431 BOE per 1,000 ft where 13,664.

The test of "the only well bore of its own entity" is made on the production store's index for both the well and its
like, so a lease that another bore's filings also name is not taken for one well's own. Since 2026-11-11 the wells
store counts a lease's wells the same way, and every well it gives production of its own is the only well bore of an
entity in that index (`oilfield-water.md`). Since 2026-11-12 both take a lease whose other bores were all plugged
before its first month on file with production as the one bore left's own, by one function, and a well the wells store
gives production of its own is the only bore of an entity in the index or the sole producer it names. Where one of a
well's like is such a bore, the sentence says how many of them are.

## Three open questions, by rule

Title is always the first: who owns what, and whether the title is clear. The other two are the first two that
apply, in a fixed order.

- For an entity that produced in its last twelve months: its months not filed; its operator's standing, where the
  P-5 status is not the active one; what a well bore that also reported elsewhere made on each entity; which of
  several wells make the production; what the oil and gas sold for and what the lease costs to run; the cost to
  plug its wells.
- For one that made nothing in them: its months not filed; its operator's standing; the cost to plug its wells;
  whether anything would bring it back.

## A well bore's dates, and one year against the one before

Section 2 says each well bore's dates as its records give them, in date order: a drilling permit's issue and the
spud date under it, from the permits store; the dates the wells store keeps from RRC's Full Wellbore file, which
are its original completion, the three dates of each completion filing and the two of each plugging record; the
end of its frac job as disclosed to FracFocus; its latest test; and its shut-in date. Each date opens to the store
it came from. Four bores are said in full and the rest are in the statement's detail, and an entity of more than
four says first the span of its bores' spud dates and completion dates. The roadmap's first module collects "status
changes; drilling, completion, recompletion and plugging events", and its limits shape the sentence.

- "A known event date is different from the date ACRE first saw its filing." Every date said is the event's, as
  reported, or, for the form received, the day it reached RRC's district office. No first-seen date is kept for a
  filing, and the section lists that as not known.
- "Do not label a well “drilled but uncompleted” solely because no completion has yet been found." A bore with a
  spud date and no completion date is said to have none on file, and the sentence adds that this is not a finding
  that it is uncompleted.
- The dates are each record's own and are not reconciled with one another. A bore's current completion filing is
  the latest with perforations, else the latest. Where a bore has more than one filing, the others' dates are said
  too, each by its place among them ("completion filing 2 of 7"), and a date another filing shares with the current
  one is said once. Of the 114,889 well bores statewide with both a frac job's end date and a drilling-completed
  date on their current filing, 44,486 have the drilling-completed date the later of the two (35,076 of the 84,425
  horizontals among them), and 18,425 of 578,651 have it later than the completion date on the same filing. A bore
  whose dates run so says it in words, and no date is moved or dropped.
- A plugging is two dates, the day the W-3 reports the bore plugged and the day the W-3 reached RRC's district
  office, and the first is said with the type of well at the time.

Two things are listed as not known. What work each completion filing reports, a recompletion among them: the wells
store keeps a filing's dates and not its kind. And, for a bore marked plugged with no date plugged on file, when it
was plugged.

Section 3 sets the twelve months to the entity's last filed month against the twelve before. The window ends at the
last filed month and not at the store's latest, because reports reach RRC after the month they are of, and the
months of cycle since are counted in the sentence. All twenty-four must be filed: a year with a month not filed is
not compared, and fewer than twenty-four months is no comparison, each listed as not known with its reason. A fall
or a rise is a percent, and a year more than double the one before is said as so many times as much. The sentence
ends by saying that it is arithmetic on two years of reports and not a decline curve, and names what moves it: an
outage, a workover, a late report and, for an oil lease, a well put on the lease or taken off it. The roadmap's
glossary gives the reason, a decline curve being "A model of how production changes over time. ACRE must
distinguish natural decline from outages, reporting gaps and interventions." No model is fitted here.

Of Martin County's 6,461 entities as the stores stood on 2026-11-11, every one has a well bore with a date (6,457
before the wells store kept each filing's and each plugging's dates), 5,115 are compared year on year and 1,346 are
not: 760 with fewer than twenty-four months to the last filed one, 371 with no filed month and 215 with a month not
filed among the twenty-four. Another filing's date is said for 6,181 of the 14,751 bores dated, and a plugging date
for 3,995.

## A well bore's own records

Section 8 says what RRC's Full Wellbore file holds on the entity's own well bores that bears on closing them, each
as the file gives it and in the words of RRC's guide to the file. Four bores are spelled out in a sentence and the
rest are in its detail. The roadmap's ninth module collects "inactive/plugged status; relevant casing/cement and
integrity evidence", and its limit is "An inactive or orphan status does not itself determine a particular buyer's
legal liability." No sentence here says what a record means for a buyer.

- **Plugging.** A bore marked plugged is said with the date its W-3 reports, the date the W-3 reached RRC's
  district office and the type of well at the time. A bore with a plugging record and no plugged mark is said
  apart, with the words "Nothing read here says why."
- **Plugs against the usable-water depth (2026-11-12).** The bores whose latest W-3 the protection-depths store holds
  with the depth of usable water in the bore (`oilfield-water.md`: each one gone by its own records, by the
  production index's rule) are said in one sentence after the plugging dates: how many report a plug across that
  depth, the bores that report none across it with that depth and each plug as reported, how many have a plug with a
  depth not given, or given out of order, that could lie across it, and apart how many give a usable-water depth
  below the bore's own total depth on the same W-3. Where none reports a plug across, no count across is said, and
  where the only depth given lies below the bore, the sentence gives both depths, as for Martin County's oil lease
  O-10-026705: "API 42-317-32306: usable water to 25,000 ft, a total depth of 8,750 ft". The sentence ends "A W-3 is
  the operator's report of the plugs set, not a test of them, and its usable-water depth is its own, which can differ
  from a protection letter's", and its detail holds each bore's class and record. Of the 1,941 Martin County leases
  and gas wells that a bore in the store reports on, 1,903 carry it: at 1,282 every bore that gives the depth within
  the bore reports a plug across it, at 118 one or more report none across it, at 499 one or more others could have
  one across it, and at 4 the only depth given lies below the bore. At 38 no W-3 gives the depth. Martin County's five
  cases have no such bore and carry none.
- **Plugs against the letters' depth (2026-11-12).** The bores among them that RRC's protection letters give a depth to
  which usable-quality water must be protected (the WBFRESH table, each bore's latest dated letter, as the usable-water
  line reads it) are said in a sentence after the W-3's, whatever depth their W-3 gives or none: how many report a plug
  across that depth, the bores that report none across it with that depth and each plug as reported, how many could have
  one across it, and how many have it below the bore's own total depth. It ends "A letter's depth is what the letter of
  its date found for that well, not today's determination, and a W-3 is the operator's report of the plugs set, not a
  test of them." Of the 1,941 Martin County leases and gas wells that a plugged bore reports on, 1,658 carry it: at
  1,088 every bore it reads reports a plug across the letters' depth, at 83 one or more report none across it, at 512
  one or more could have one across it, and at 2 every bore it reads has that depth below its own total depth.
- **Plugged with state funds, and material left in the hole (2026-11-12).** From the same store, the bores whose latest
  W-3 gives a state-funded plugging number, which RRC's guide says "IS ASSIGNED TO EACH LEASE THAT IS PLUGGED WITH STATE
  FUNDS", are said in one sentence, and the bores whose W-3 marks non-drillable material left in the hole in another,
  each with its bores and their dates plugged, whatever depth of usable water the W-3 gives. The first ends "What follows
  from that for this lease is not in the records read here", and the second gives the guide's words for the field and
  says that what was left is not in the file. Of Martin County's 1,941 leases and gas wells with a bore in the store, 2
  carry the first (O-10-023589: "API 42-317-31227: plugged 2004-03-09") and 268 the second.
- **Plugs against the usable-water zones (2026-11-13).** From the same store, the zones of usable water each bore's
  latest W-3 lists, up to four, a top and a bottom each (segment 14's `WB-PLUG-UWQP`), whatever depth of usable water
  the W-3 gives or none: of the zones that can be read, how many have a plug across their base, the bores with a zone
  none lies across with their zones and plugs, how many could have one across and how many lie below the bore's own
  total depth, and apart how many cannot be read. It ends "A W-3 is the operator's report of the plugs set, not a test
  of them." Of the 1,941 Martin County leases and gas wells that a plugged bore reports on, 54 carry it: at 11 a plug
  lies across every zone's base read and at 29 a zone has none across, as at O-10-016463: "API 42-317-00039: usable
  water at 100–5,600 ft, plugs at 5,197, 3,730–3,790, 317–417 and 1 ft".
- **A Rule 14(b)(2) extension.** The record's status, the dates it was approved, was denied and is scheduled to
  expire, its flags by the guide's names and its options. The sentence gives the guide's account of what the
  record, a flag and an option are. Where the approval date is later than the scheduled expiry date the sentence
  says so and leaves both as filed. Statewide 83,684 of the 106,120 records with both dates run that way, so an
  expiry date in the past is not read here as a lapse.
- **H-15.** The most current record, which the file gives first, with its status in the guide's own words in
  quotation marks; and the latest record with a test date where that is another, with the test's date and kind
  and the month the next is due.
- **The H-15's base of usable water (2026-11-13).** From the protection-depths store, for each of the entity's bores
  whose H-15s give one, the base of usable water on the most current that gives it (segment 23's
  `WB-H15-BASE-USABLE-WATER`, "The bottom of the deepest usable water in the bore area. This is determined by the Texas
  Water Commission."), with that report's test date and type and, for a fluid level test, the top of fluid and how it
  was found; then how many of those tests found the top of fluid above the base. 754 Martin County leases and gas wells
  carry it, 198 of them with such a test, as at G-10-109808: "API 42-317-32842: 300 ft, tested 2017-03-16, a fluid level
  test, the top of fluid at 27 ft by sonic survey".
- **A permit number with nothing behind it.** For a bore the permits store holds no permit for, the drilling permit
  numbers the Full Wellbore file lists, with the words that a number is all the file gives of it.

Of Martin County's 6,461 entities, 1,932 have a bore marked plugged, and each of those sentences gives a plugging
date; 51 have a bore with a plugging record and no plugged mark; 954 have an extension record (on 1,798 bores:
1,714 approved, 81 denied, 3 expired; 84 with a flag); 865 have H-15 records (on 1,313 bores); and 2,958 have a
bore whose permit number comes from the file alone (7,308 bores). The file marks a directional survey as filed for
a bore of 3,339 entities, for every bore of 3,161 of them, and for no bore of 3,122.

## A well bore's elevation

Section 2 gives the elevation the wells store keeps for each of the entity's bores, the latest completion filing's
that gives one: feet above mean sea level (`WB-ELEVATION`, "MEASUREMENT OF FEET ABOVE MEAN SEA LEVEL OF WELL" in
RRC's guide) and the point it was measured from (`WB-ELEVATION-CODE`), by the guide's names for its values: ground
level (`GL`), the derrick floor (`DF`), the kelly bushing (`KB`), the rotary table (`RT`) and the ground (`GR`). One
bore is said with its point, several by their range and how many were measured from each, and a bore whose filing
gives no point is counted apart. Martin County's five cases each say one (2026-11-12).

## The codes' meanings

Each comes from RRC's own document, never from memory.

- **Shut-in date.** RRC's Oil and Gas Well Bore System user's guide (last updated May 20, 2019), `WB-SHUT-IN-DATE`:
  "THIS DATA ITEM REFLECTS THE DATE THAT ALL WELLS IN A WELLBORE HAVE BEEN INACTIVE."
- **Plugged.** The same guide, `WB-PLUG-FLAG`: "INDICATES WHETHER OR NOT WELL BORE HAS BEEN PLUGGED." Its plugging
  segment has `WB-DATE-WELL-BORE-PLUGGED`, "THE DATE REPORTED ON W-3 FORM BY OPERATOR.", and `WB-DATE-W3-FILED`,
  "THE DATE STAMPED ON FORM WHEN IT IS RECEIVED IN THE RRC DISTRICT OFFICE.", and `WB-PLUG-TYPE-WELL`, "THE TYPE
  OF WELL AT TIME OF PLUGGING.": 'O' = OIL, 'G' = GAS, 'D' = DRY HOLE, 'S' = SERVICE. The wells store keeps all
  three.
- **A well bore's four dates.** The same guide. `WB-ORIG-COMPL-DATE`: "DATE REPORTED ON W-2 OR G-1 WHEN WELL WAS
  ORIGINALLY COMPLETED." And of a completion filing, `WB-DRL-COMPL-DATE`: "DATE THAT DRILLING WAS COMPLETED.";
  `WB-COMPL-DATE`: "DATE IN SHICH THE WELL WAS COMPLETED." (the guide's spelling); `WB-W2-G1-DATE`: "DATE FORM WAS
  RECEIVED BY DISTRICT OFFICE."
- **Allocation and production sharing agreement.** The same guide: "'Y' = WELL IS AN ALLOCATION WELL", and of the
  other flag, "PERTAINS TO HORIZONTAL WELLS (PRODUCTION SHARING AGREEMENT)."
- **Directional survey.** The same guide, `WB-DIR-SURVEY`: "INDICATES WHETHER OR NOT A DIRECTIONAL SURVEY HAS BEEN
  FILED."
- **Drilling permit number.** The same guide, `WB-PERMIT-NUMBER`: "IDENTIFYING NUMBER ASSIGNED TO PERMIT TO DRILL."
- **Rule 14(b)(2) extension.** The same guide, of its segment: "THIS SEGMENT EXISTS ONLY WHEN A WELL IS SUBJECT TO
  RULE 14B2 AND HAS AN EXTENSION ON FILE." Its status is "THE CURRENT STATUS OF THE 14B2 EXTENSION APPLIED FOR",
  which the guide names approved (A), cancelled (C), denied (D) and expired (E). Of the approved date: "ONCE SET
  IT REMAINS EVEN IF THE STATUS IS LATER CHANGED." Of the expiry date: "THE DATE THE WB14B2 EXTENSION IS SCHEDULED
  TO EXPIRE." The guide's text for the denied date repeats the approved date's words, and the item's name,
  `WB14B2-EXT-DENIED-DATE`, is what is relied on. Of the flags: "THESE DATA ITEMS ARE ONE BYTE VIOLATION CODES THAT
  WOULD CAUSE AN 14B2 EXTENSION TO BE DENIED." The guide names each flag (`OPER-DELQ`, `H15-NOT-FILED` and the
  rest) and describes none, and its letters for four of them differ between its layout and its text, so a flag is
  read by its place in the record and said by the guide's name for that place. Of the options: "THIS GROUP OF DATA
  ITEMS REFLECT THE OPTIONS, OF WHICH THE OPERATOR MUST MEET AT LEAST ONE TO FULFILL THE HB2259 REQUIREMENTS."; of
  `BONDING`, for one, "A BOND WAS FILED FOR THIS WELL COVERING THE PLUGGING COST CALCULATION." An R in the place of
  four of the options is named in the guide's layout as that option rejected (`WB14B2-HB2259-MIT-REJECTED`).
- **H-15.** The same guide, `WB-H15-STATUS`: "This is a flag used to indicate the status of the 25+ year old
  inactive wellbore relative to H-15 test requirements." Its statuses, as the guide prints them: A "H15 filed was
  APPROVED", C "Wellbore status has changed and bore is now COMPLIANT", D "H15 is DELINQUENT", N "H15 was filed but
  not APPROVED", P "H15 APPROVAL is PENDING", W "A W3A plugging extension was filed for the wellbore", U "UIC H5
  Violation", E "H15 no test proj ext", X "Denied W1X application due to invalid H5 Test." `WB-H15-TEST-DATE`:
  "Date the test on the wellbore was conducted." `WB-H15-TYPE-TEST-FLAG`: "F - Fluid Level Test", "M - Mechanical
  Integrity Test". `WB-H15-NEXT-TEST-DUE-DATE`: "The date the next H-15 is due for the wellbore."
  `WB-H15-STATUS-DATE`: "Date the current status of the H-15 was assigned." The file gives a bore's H-15 records
  with the "most current segment in the first position encountered".
- **P-5 status and financial assurance option.** The operators store's code tables (`oil-operators.md`).
- **Disposition codes.** The dispositions store's table (`oil-dispositions.md`).

## Martin County's five cases

`build_dossier_cases.py 317` chooses them, and nobody else does. The pool is the 6,389 entities RRC's county table
puts first in Martin County that the production store holds. Each case has a test; among the entities that pass it,
the one in the middle is taken when they are sorted by their oil and condensate plus gas at 6 mcf to the barrel over
their filed months, then by key. That is a typical lease, never the best or the worst. An entity already chosen is
not chosen again.

| case | its test | passing | chosen | well bores |
|---|---|---|---|---|
| single-well | an oil lease with one well bore on file, not horizontal, that has reported on no other entity, with at least ten of its last twelve months filed and production in them | 503 | `O-10-045664` | 1 |
| multi-well | an oil lease with five or more well bores on file, at least ten of its last twelve months filed and production in them | 373 | `O-10-063353` | 11 |
| inactive | an entity that has produced, whose cycle reaches the store's latest month, with nothing produced in its last twelve months and at least three of them not filed | 72 | `O-10-037347` | 2 |
| horizontal | an entity with one well bore on file, a horizontal that has reported on no other entity, first reported in 2016 or later, with twelve months or more and production in its last twelve | 1,768 | `O-10-057362` | 1 |
| transferred | an entity three or more operator numbers have reported, the latest taking over in the last five years, with at least ten of its last twelve months filed | 779 | `O-10-045039` | 1 |

The record is `data/oil/dossier_cases/317.json`, built 2026-11-11 from the dump listed 2026-10-27, with reports through
2026-08.

At their wells' points (2026-11-11) all five lie where the layer of retail electric territories maps two, a
cooperative's and a delivery company's. Four are 10 to 22 miles from an active line of the railroad whose reporting
mark is UP, a branch line for the horizontal case and a main line for three others; the inactive case has no active
line within the pass's 25 miles. Two have a TxDOT count station within 3 km, the same one, on a farm-to-market road
counted at 528 vehicles a day in 2025; for the other three traffic is unmeasured. All five are 1 to 5 miles from the
centreline of a US or state highway (US 87 for two, SH 137, SH 115 and SH 349). Four are 11 to 22 miles from an
interstate's; the inactive case has none within 25 miles. The nearest freeway exit is 6 to 19 miles off. None has a
posted, closed or low-clearance structure of the National Bridge Inventory within 5 miles. None of this is service or
a route: a spur is a switch agreement, a territory is not a rate, and a centreline is not a driveway.

## Held to RRC's rows, a second time

The stores' own builds hold every entity to RRC's tables statewide. This holds the five to them one row at a time,
by a reading that shares no code with the builders. It reads the dump's lease table (79,374,069 rows), disposition
table (48,872,690 rows) and county table (77,212,240 rows), keeps the rows of the five (671, 554 and
670), and splits each line only as far as its first name column, so no lease, operator, field or county name
is read.

| case | months in the dump | filed | not filed | equal to the store | disposition code-years, all equal | counties |
|---|---|---|---|---|---|---|
| single-well | 151 | 150 | 1 | 151 | 42 | Martin, as the store has it |
| multi-well | 21 | 21 | 0 | 21 | 11 | Martin, as the store has it |
| inactive | 271 | 265 | 6 | 271 | 51 | Martin, as the store has it |
| horizontal | 60 | 53 | 7 | 60 | 17 | Martin, as the store has it |
| transferred | 153 | 151 | 2 | 153 | 35 | Martin, as the store has it |

All 656 months are equal: the filed flag, the four volumes and the operator number of each. All 156
disposition code-years are equal, and each entity's county is the one the store gives. No row was duplicated. The
dump also holds rows past the store's latest month for each entity, which the store does not count and this does
not either.

## Counted once

The five entities have 16 well bores between them. 16 report on one entity alone, and none on
more than one. An entity's months are its own, so a total over entities counts each month once however many well
bores report on it, and a well bore's production is never added from the well.

## What it is not

- **Not a title opinion, an appraisal, a reserve estimate, a forecast or a statement of anyone's revenue.** RRC's
  records do not say who owns what. A price beside a volume is context.
- **Five entities are not the county, and a typical lease is not a sample.** The record says what was held to the
  source. For everything else the stores' own builds answer.
- **The rows around the wells were written for a parcel.** They are read at one point, the mean of the wells'
  surface points, which for a long lateral or a scattered lease is not where every well is.
- **A well bore on a tract is not a well on its minerals,** and a straight line is not a lateral's path. The tract
  step says which bores touch a polygon and how each is known to.
- **No name.** RRC's names for a lease, an operator and a field are not kept; the numbers find them in RRC's own
  records.

## Still open

- Whether the product shows WTI and Henry Hub beside EIA's Texas first purchase price is Ethan's to decide; the
  dossier shows the Texas price alone until then.
- Title. Nothing recorded is read into a dossier, and the county records work is a separate track.
- The figure compared is still the wells store's sum of a well's first twelve months. Where all twelve are filed, as
  the comparison requires since 2026-11-11, that sum is the twelve months' own: it was so for each of the 205 wells
  kept round those two wells and Martin County's horizontal case, read stream by stream from the production store.
  Since later that day the store sums only months flagged filed, and keeps beside a first twelve months how many of
  them are filed and how many produced (`oilfield-water.md`). The comparison still reads those months from the
  production store, and the two agree for each of the 184,240 well bores statewide that are alone on one entity. The
  `oil_wells` line says the months where they are fewer than twelve, and sets no well aside.
- The path of a lateral. A horizontal is tied to a tract by its two points and the straight line between them. No
  directional survey is read, and the roadmap's check on horizontal relations waits on one. The Full Wellbore file
  marks a survey as filed for 116,406 of the state's 149,998 horizontals; the survey itself is in no file read
  here.
- Whether a permit with no spud date belongs among the three open questions. The rule does not name it yet. Nor
  does it name a denied extension, a delinquent H-15 or a plugging record with no plugged mark.
- What a completion filing reports. The wells store keeps each filing's dates and not its kind, so a recompletion
  is not told from a first completion.
- A first-seen date for a filing. The production store logs a month a later dump changed, and nothing does the same
  for a well bore's filings.
- Power at the wells' point, the rest of it. The distance to a transmission line and to a substation is not measured
  there: `grid_bulk.py` reads two live services county by county and keeps no statewide layer. Holding one needs its
  source chosen first, and that is a choice of terms and of age before it is one of code. The transmission layer the
  pass reads is titled an archive ("It will no longer be updated or maintained", its data current to 09/30/2024) and
  its item page puts it under "the Esri Master License Agreement". The substation layer it reads is an item an
  individual account published on 2022-02-14 and has not edited since (both read 2026-11-11). OpenStreetMap's power
  lines and substations, under the licence the freeway exits are already held under, are the candidate; they would not
  be the layer a parcel's own distance is measured against. The nearest power plant and the county's interconnection
  queue are built layers, not held ones, and are not read at a point either.
- Transport at the wells' point, the rest of it. The highway layer holds the interstate, US and state systems and no
  farm-to-market, ranch or county road, so the road a truck would take from the wells to the highway is not known, nor
  the time the drive takes, nor a load limit posted on a road and not on a bridge. Nothing here routes a truck from a
  bare point: `drivetime_bulk.py` routes parcels.

## Checked

The ETL suite holds the ten questions to the roadmap's words; the three open questions to the rule on made-up
leases; the dossiers of four Martin County entities chosen by rule (an oil lease of one well bore, one of three or
more, a gas well, an entity in more than one county) to their form, with every statement's stores existing and
dated and the production equal to the sum of the entity's filed months; a well bore on more than one entity to one
dossier for each, their production adding up to the total that counts each entity once; the comparison to a store
against rows made from it, and to a single barrel changed; the second reading to keeping no name; and the Martin
County record to the stores, where the rule must pick the same five today.

It holds the rows around the wells to their sorting on a made-up part: a row that speaks, a row with nothing on
record as a statement with the stores searched, a row whose store is not built as not known, and the caution listed
wherever such a statement stands. It holds the tract step to made-up bores round a 1,000 ft square, one for each
way a bore is listed and each way it is not, with the distances to the foot; then to a 200 ft square on a Martin
County vertical's surface location, where every bore listed is on an entity named or among those on none, and to
one midway along a horizontal, which is listed by its line as an estimate and whose distances agree with the wells
store's figure between its points to within half a percent; and to a square in the Chisos Mountains, which has
none.

It holds an entity's own permits to the permits store's columns for one Martin County bore, number by number and
date by date; to made-up leases, one with a permit in the store and a bore without, one with none; and to the
dossier of the entity that bore reports on, where every bore named is the entity's.

It holds a bore's dates to a made-up bore with every date the stores can hold, in date order, each with the store
it opens to and a date given only to the month after the days of that month; and to made-up leases, where a
drilling-completed date later than the frac job's end is said, a bore with a spud date and no completion date is
not called uncompleted, and a lease of six says four bores in full and two in the detail. It holds the change to
made-up months: a fall as a percent, a year more than doubled as so many times as much, the months since the last
filed one set aside, and twenty-three months or a month not filed as no comparison. And it holds both to Martin
County's five cases, where each year's sum is the store's own months, every bore dated is the entity's and every
completion date is the wells store's.

It holds a bore's own records to made-up bores: every completion filing by its place among them and each plugging
in date order, a date shared with the current filing said once; a bore marked plugged with a date not listed as
undated, and one with the mark alone listed; a plugging record with no plugged mark; an extension with its status,
dates, flag and options, and an approval date later than its expiry said and left as filed; an H-15 with its most
current record and its latest test, in the guide's words and with nothing said of what follows for a buyer; and the
permit numbers the file lists for a bore the permits store holds none for. And it holds them to Martin County's
five cases, where every record a dossier gives of a bore is the wells store's own and the survey, extension and
H-15 sentences name exactly the bores that carry one.

It holds the plugs sentence to a made-up protection-depths store of six plugged bores: a plug across, none across
said with its depth and plugs, one that could lie across, a depth below the bore said with both depths, and a W-3
with no depth and a bore of another entity, neither counted; one bore said as one, and no count across where none
reports a plug across. On the stores as built it holds the sentence of every Martin County lease and gas well that a
bore in the store reports on (1,941) to the store's own records: said exactly where the store holds a W-3 with the
depth for one of its bores, with its count across.

It holds the two flags' sentences to made-up W-3s: a state-funded plugging number, material left, both, a number of
zeros and neither, and a bore not in the store, each named or not by its flag; one bore said as one. On the stores as
built, the dossiers of the first 150 leases and gas wells with a bore plugged with state funds name exactly their
flagged bores.

It holds the letters' sentence to a made-up store of seven plugged bores beside their letters: a plug across, none
across said with its letters' depth and plugs, a depth below the bore, two dated letters where the later stands and two
undated where the deeper stands, and a bore with no letter, not counted. On the stores as built it holds the sentence of
every Martin County lease and gas well that a plugged bore reports on (1,941) to the table's own records: said exactly
where the table holds a letter for one of its bores, each bore's class and letters' depth the table's own, with its
count across.

It holds the comparison's first-year test to made-up wells round one horizontal: of twelve others, ten alone on an
entity with a first year and a lateral, eight of those with the year on file as a year, seven in its formation and six
within 24 months, each count said; and to the well's own year, where eleven months filed, seven producing or no entity
to read are each no comparison, with the reason. On the stores as built it reads each well's months again from the
production store apart from the dossier: for Martin County's horizontal case, where the dossier counts the same wells
and the wells store's sum for each well kept is its twelve months' own, and for an entity whose well the design read's
rule set aside, where no comparison is made and none of the wells kept began within the dump's last eleven months.

It holds the point's fields to made-up layers: the nearest active line measured as the facilities pass measures it,
with an abandoned line beside the point left out; both certificated territories named; the nearest count station
within 3 km with the changes the traffic pass keeps; the nearest highway, interstate and freeway exit as the highway
pass measures them, against the stretch of a long highway that touches the point's box; the posted, closed and low
structures within 5 miles as the services pass measures them; a line, a highway and a station due east and just inside
their reaches found, where a box of reach / 100000 degrees would miss them; an absence said past each pass's reach, by
the highway and bridges lines only on a record that carries the reach searched, which no parcel's does; and a layer
that is not on disk giving no field. It holds the highway layer's builder to made-up answers, with no request leaving
the suite: paging by OBJECTID, one feature per highway with its pieces joined and none lost, the day the layer says
its data was last edited, and nothing written when the read comes up short of the service's count. It holds the layer
as held to that count and to the systems the highway pass measures. And on the layers held, to Martin County's
horizontal case, whose dossier says the utility, rail, the nearest counted road, the highway and the bridges at its
wells' point, each opening to its layer and the day it was read, and lists the distance to a line or a substation and
the roads between the point and the highway as not known, with the reason.
