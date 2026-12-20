# Blockers and what would clear each

Each item says what is blocked, why, and what would clear it.

- **Class A (surveyed) paths for every well.** Directional surveys are filed inside completion packets on
  `webapps.rrc.texas.gov`, whose robots.txt bars automated retrieval. Cleared well by well: a workspace member who
  holds a survey uploads its stations (the Surveys tab), the module checks them against the records, and an
  administrator other than the uploader accepts them; the well is then class A in that workspace. What would clear
  it for every well: a licensed data vendor's survey file, or the operators'.
- **Reading scanned surveys, plats, logs.** Installing an OCR engine was declined in this session. What would clear
  it: a person keys or uploads the stations; text-based PDFs can be read without OCR once a person supplies them.
- **Produced water volumes.** Texas production reports carry no water; a well's water cut is read from its latest
  filed test only. What would clear it: an operator's own volumes, or the Commission's disposal and injection
  reports matched to a lease (not built). The H-10 volumes each disposal well reported in the store's window are
  shown per well (`uic.py`), not matched to the leases whose water they took.
- **Monthly production outside the extracted areas.** Each area needs one run of `prodmonthly.py` against the held
  dump (two minutes). What would clear it: running it per area, or a county-wide extract kept out of git.
- **Appraisal parcel outline in 3D.** None is cached on this machine; the survey polygon is drawn instead. What
  would clear it: open the account's site page in the portal once (the portal caches the outline).
- **Terrain.** USGS elevation services are on this work's do-not-ask list; no DEM is held. What would clear it: a
  held DEM tile for the county.
- **Renovo's own laterals, allocations, permit pads.** Renovo needs its PostGIS, which is not on this machine. What
  would clear it: run Renovo with its database; the integration's adapter reaches it.
- **County and basin scale in 3D.** A scene is one answer for up to a 3-mile radius. What would clear it: tiled,
  aggregated answers with level of detail (planned).
- **Server-side saved scenes and shared stories.** Saved views are kept in the browser today. What would clear it:
  Two tables in the portal's database, behind the flag.
- **Pushing this branch.** The brief says nothing is pushed without authorization. What would clear it: Ethan's
  go-ahead.
