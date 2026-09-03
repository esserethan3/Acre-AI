# Terrain at ten metres — the twenty priority counties

The slope pass reads the USGS 3DEP DEM at 30 m statewide. On 2026-09-03 it was re-run at 10 m (`slope_bulk.py --county X --res 10`, tiled at 1,500 px with the adaptive fallback) over the twenty counties in `priority-counties.md`, and each parcel there now carries `parcel.dem_res_m = 10`. The numbers below are the two runs' own summaries: the median of every parcel's mean slope over its parcel-sized window, and the count of parcels whose mean slope exceeds 8% and 15% grade.

| county | parcels | median slope 30 m | 10 m | over 8% grade 30 m | 10 m | over 15% grade 30 m | 10 m |
|---|--:|--:|--:|--:|--:|--:|--:|
| Harris | 536,511 | 0.4% | 1.1% | 210 | 3,399 | 3 | 282 |
| Collin | 387,673 | 1.8% | 2.4% | 2,060 | 7,674 | 4 | 207 |
| Denton | 350,167 | 1.8% | 2.5% | 3,091 | 10,680 | 72 | 810 |
| Fort Bend | 367,022 | 0.5% | 1.4% | 134 | 1,884 | 4 | 188 |
| Montgomery | 316,269 | 1.4% | 1.9% | 736 | 4,739 | 2 | 129 |
| Tarrant | 689,838 | 2.1% | 2.9% | 12,975 | 32,297 | 1,031 | 4,043 |
| Bexar | 703,258 | 2.5% | 2.9% | 28,327 | 49,289 | 3,518 | 7,088 |
| Williamson | 282,570 | 2.2% | 2.5% | 4,748 | 9,383 | 309 | 980 |
| Travis | 380,872 | 3.3% | 3.8% | 61,602 | 76,212 | 17,704 | 28,022 |
| Kaufman | 93,289 | 1.4% | 1.7% | 224 | 1,051 | 1 | 31 |
| Hays | 116,421 | 3.2% | 3.6% | 8,434 | 13,139 | 954 | 2,008 |
| Dallas | 693,556 | 1.7% | 2.5% | 8,134 | 29,920 | 351 | 2,786 |
| Hidalgo | 325,950 | 0.3% | 1.0% | 23 | 754 | 0 | 39 |
| Brazoria | 171,222 | 0.4% | 1.0% | 97 | 792 | 3 | 72 |
| Ellis | 98,047 | 1.8% | 2.4% | 619 | 2,628 | 36 | 125 |
| Comal | 103,186 | 4.5% | 5.0% | 22,620 | 27,549 | 4,401 | 7,469 |
| Parker | 92,956 | 3.6% | 4.4% | 4,971 | 11,702 | 256 | 1,070 |
| Johnson | 100,602 | 2.2% | 2.7% | 2,500 | 4,087 | 487 | 800 |
| Rockwall | 52,407 | 2.1% | 2.9% | 1,127 | 2,809 | 0 | 90 |
| Bell | 165,572 | 2.6% | 3.1% | 6,196 | 8,973 | 1,631 | 2,268 |

counties with both: parcels 6,027,388  over 8%: 30 m 168,828 → 10 m 298,961 (×1.8)  over 15%: 30,767 → 58,507 (×1.9)

Reading it: the medians barely move, the tails do. Horn's method over a 30 m cell averages a small lot's grade with its neighbours', so a lot on a creek bank or a cut slope reads flat; at 10 m the same lot keeps its own relief. Statewide the pass is a screen, and in these twenty counties it is close to a survey-grade first look — still "not a survey", still the centroid window, now at the resolution 3DEP's lidar-derived tiles actually carry. The buildable ladder's confidence, the terrain row and the vet all name the resolution they read from `parcel.dem_res_m` rather than assuming 30 m.

Run time was 3 h 47 min for the twenty (Harris 5 min at 30 tiles; Fort Bend 35 min after the gateway forced 400 px tiles). Extending 10 m to the remaining 233 counties is a matter of the same driver and about a day of gateway time; nothing in the code changes.

Generated from the run logs of 2026-09-03 by the scratchpad's `compare_res.py`; regenerate after the next 10 m run.
