# Hard questions the group may ask — and the answers we can stand behind

Prepared 2026-09-23. Each answer is short on purpose; the evidence register carries the numbers and the
reproduction commands.

**"Is this statewide?"** The parcel index covers 253 of 254 counties (Donley's parcel geometry is not
public by either route we tried). The water estate is a county matrix of 111 datasets: some are statewide
by construction (TWDB's well database, NOAA's county rainfall, FEMA's flood layers), others cover only the
districts that publish them (29 districts' registers, 16 districts' level histories, 12 districts' production
reports, 5 districts' DFC tracking). We do not extrapolate a district's dataset to the counties it does not
cover; the coverage page says, county by county, what is held.

**"Where does the score come from?"** Six component scores (power, water, development, transportation,
commercial, land fit), each built from measured public-record inputs the page lists as VERIFIED FACT, ACRE
ESTIMATE or REQUIRES CONFIRMATION, combined with the weights of the stated use. The weights are printed on
every tile. "Inputs measured" is reported separately and is not part of the score, so a well-covered 56 and a
thinly-covered 76 cannot be confused.

**"What does a 76 mean?"** LIKELY GO: every measured component is at 45 or better and the weighted mean is
76. It is a screen, not a diligence finding: the memo's "Outstanding diligence" and "Next actions" say what
still has to be asked and of whom.

**"Is that well on the property?"** The page distinguishes a well on the tract (from the roll and the
drillers' reports keyed to it), the nearest well within a search radius (distance printed), and a district's
monitor well (district and id printed). A nearby well is context, never an on-site measurement.

**"Does a water level tell me my supply?"** No, and the page says so: a level is a depth at one well on one
day; supply is the district's permit, a hydrogeologist's yield estimate and a test well. The water section
lists all three as confirmations still to obtain.

**"The district pumped 1,513 acre-feet against 4,378 permitted — so there is water to spare?"** No. That
figure is Cow Creek GCD's own fiscal-year report of production at its permitted wells (exempt wells are not
in it; the metering basis is not stated). It is a fact about permits and reports, not about unused water,
and it is district-wide, not any parcel's allocation.

**"What is MAG versus DFC versus production?"** The desired future condition (DFC) is the adopted target
for the aquifer; the modeled available groundwater (MAG) is TWDB's estimate of what can be produced while
meeting it; production is what the district reports was pumped; permitted is what the district has
authorized. The pages keep the four apart and say which one each number is; they are compared only when the
district itself compares them.

**"You show no floodplain — is the parcel safe?"** "0% in the 1% floodplain (FEMA NFHL)" is a measured
share of the mapped flood zones on the map's date. Where the flood layer was not checked the page says "not
measured", not 0%; where it was checked and no floodway is mapped it says "none mapped". An absent hazard on
a map is not an absence of hazard on the ground.

**"Is this legal access?"** No. The road line is the distance from the parcel centroid to the nearest mapped
public road centreline. Frontage and legal access are title questions and the page labels them so.

**"Do you have title or ownership history?"** The roll's owner-of-record signals (entity or individual,
out-of-state address, tenure bracket from roll vintages) and, for some districts, the deed reference the roll
carries. That is not a chain of title and the pages do not call it one. Owner names and legal descriptions
are licensed fields and are not printed.

**"Where is the data from and can we use it?"** Public records and agency downloads, each named on the line
that uses it with its observation date; the data-rights matrix lists licence and attribution per dataset.
Nothing was bought and no agreement was entered for this release.

**"Is the platform secure? Certified?"** No certification is claimed. What exists: per-workspace tenancy
enforced on every route and covered by a tenancy test suite; scrypt passwords with optional TOTP; session
tokens with expiry and a sessions page; share links that are unguessable tokens an admin can revoke; an
audit log. The security review is in `platform/docs/portal-security.md`.

**"Why was the first parcel slow?"** A fresh process loads the water stores into memory. Since the
2026-09-23 warm-up change, the portal reports ready only once they are loaded. The first Comal parcel then
opens in 1.9–2.5 s and later ones in 0.2–0.4 s (`evidence-register.md` § E). The runbook's warm-up opens each
demonstration parcel once before the room fills.

**"What is 'Research 0 of 21 verified'?"** The investigation plan lists the questions the engine could not
answer from public records (21 for the first property). None has yet been put to an authority, so none is
verified. It counts questions, not data quality.

**"What happens when a search finds nothing?"** The page says nothing qualified and shows the chips it read,
so a loosened criterion is one edit away. The three chips it did not read are listed as ignored, never
silently dropped.

**"Can we test our own property?"** Yes: type an address or a coordinate pair into the search box (Find a
parcel), or a county, an acreage band and a use, and open the parcel; the brief, the compare table and the
export work the same way on any of the 12.46 million accounts.

**"What does it cost / what is the ROI?"** Not answered here: no sourced figure exists for this group and
the evaluation plan says so. The pilot terms in the pilot packet are the starting point for that
conversation.
