# Land records snapshots

The public record behind the land records desk for the two tracts in the
2026-10-08 film. It was written by:

```sh
python3 platform/portal/landrecords.py snapshot --county <County> --apn <account> --out data/records/<file>.json
```

Each file holds:

- the original surveys under the tract (RRC public map service, Surveys layer);
- every RRC-located well on the tract and within 2 miles, with each one's RRC
  Drilling Permit (W-1) detail: operator, lease, profile, total depth, spud and
  completion dates, and the fields completed with their permitted depths;
- the pay-zone table the portal draws from them.

No appraisal roll fields are in these files: no owner, no address, no legal
text. Railroad Commission of Texas and Texas GLO data are public.

| File | Tract | Wells located | With RRC detail |
|---|---|---|---|
| `midland_00004110.013.1000_wells.json` | Section 13, Block 41 T1S, T&P RR Co., A-334 (641 ac) | 629 (32 on the tract) | 620; 9 are located with no API number |
| `travis_0456180304_wells.json` | H. M. Dowman Survey No. 536, A-218 (1,012 ac) | 3 (1 on the tract) | 0; all three are located with no API number |

A tract's view in the portal reads the live services and the cache under
`cad_local/records`. These files are the record of what the film showed.
