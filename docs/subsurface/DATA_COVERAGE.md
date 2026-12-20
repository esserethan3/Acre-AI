# Data coverage

Statewide on this machine (the wells store, oil-wells-12, built 2026-11-17, production to 2026-08): 1,214,063 well
bores; 149,998 horizontal; 116,873 with a FracFocus job; 1,013,858 with a position (200,205 without). Any place can be
opened as a scene by its coordinates (`/api/v1/subsurface/scene/point`).

| What | Section 70, Block B, Abstract 346, Martin County (1.5-mile scene) |
|---|---|
| Well bores | 112: 98 class B, 7 class C, 7 class D, none class A |
| Horizontal | 64; 15 drilled horizontals and 3 permits pass under the section; 9 surface locations on it |
| Survey stations | none held (surveys on file at the Commission for many; not retrievable here) |
| Commission's drawn lines | 322 in the 6-mile box, 194 matched to an API; within 0-10 ft of the store's ends |
| Formation surfaces | 8 (San Andres to Mississippian), 1,501 tops from 365 wells, errors 17-57 ft |
| Monthly production | 98 of the 112 bores have months held (30 a lease of their own, 68 shared); 18 fitted |
| Allocated (modelled) | 40 shared-lease horizontals, by three rules, each reconciled to the lease |
| Operators | the P-5 numbers of the leases reporting now: 12 in the 1.5-mile scene |
| Completion water | every completed horizontal with a disclosure |
| Water wells | 27 drillers' reports with depths, screens, levels |
| Land | the survey polygon (639.6 acres), the roll (625.0 acres, 4 accounts), the parcel drawing (638.1 acres) |

Elsewhere the same holds where the wells store holds wells; formation surfaces need six or more read tops per unit
in the 8-mile box; the survey polygon needs a map-service read of the area (`rrcgis.py`).
