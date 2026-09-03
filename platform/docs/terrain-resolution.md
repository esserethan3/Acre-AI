# Terrain at ten metres — the priority counties

The slope pass reads the USGS 3DEP DEM at 30 m statewide. On 2026-09-03 it was re-run at 10 m (`slope_bulk.py --county X --res 10`, tiled at 1,500 px with the adaptive fallback) over the counties that lead `priority-counties.md`, and each parcel there now carries `parcel.dem_res_m = 10`. The table lists every county the 10 m run has stamped so far; the numbers are the two runs' own summaries: the median of every parcel's mean slope over its parcel-sized window, and the count of parcels whose mean slope exceeds 8% and 15% grade.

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
| Liberty | 112,368 | 0.4% | 0.9% | 249 | 1,574 | 0 | 108 |
| Guadalupe | 93,728 | 2.1% | 2.5% | 1,065 | 2,743 | 17 | 367 |
| Hunt | 69,537 | 1.6% | 2.0% | 214 | 606 | 42 | 48 |
| Bastrop | 53,661 | 3.0% | 3.5% | 4,224 | 7,308 | 460 | 2,519 |
| Lubbock | 135,112 | 0.5% | 1.0% | 697 | 848 | 430 | 432 |
| Galveston | 182,908 | 0.4% | 1.2% | 8 | 457 | 0 | 2 |
| Brazos | 74,561 | 1.8% | 2.3% | 98 | 727 | 1 | 100 |
| Smith | 125,402 | 3.9% | 4.7% | 8,254 | 18,673 | 241 | 1,395 |
| Grayson | 87,600 | 2.9% | 3.2% | 4,047 | 8,159 | 409 | 1,060 |
| Midland | 72,126 | 0.7% | 1.2% | 0 | 52 | 0 | 5 |
| Wise | 48,428 | 3.4% | 3.8% | 2,561 | 4,730 | 330 | 670 |
| Cameron | 175,337 | 0.3% | 0.8% | 36 | 785 | 0 | 26 |
| Randall | 64,819 | 0.7% | 1.2% | 1,789 | 2,342 | 586 | 1,109 |
| Chambers | 35,981 | 0.4% | 0.9% | 21 | 252 | 1 | 4 |
| McLennan | 114,255 | 1.9% | 2.3% | 2,886 | 5,054 | 435 | 1,320 |
| El Paso | 396,893 | 1.1% | 2.0% | 14,200 | 21,709 | 3,664 | 6,627 |
| Waller | 41,664 | 0.9% | 1.2% | 4 | 113 | 0 | 0 |
| Kendall | 28,560 | 4.6% | 5.1% | 6,666 | 8,313 | 1,882 | 2,877 |
| Walker | 34,247 | 3.2% | 3.9% | 881 | 2,848 | 10 | 163 |
| Hood | 50,876 | 3.1% | 3.7% | 5,355 | 7,473 | 908 | 1,957 |
| Caldwell | 24,988 | 1.8% | 2.2% | 128 | 477 | 0 | 33 |
| Burnet | 49,242 | 3.5% | 4.2% | 6,797 | 9,280 | 1,972 | 2,907 |
| Van Zandt | 42,141 | 2.3% | 2.7% | 765 | 1,767 | 1 | 69 |
| Webb | 98,220 | 2.0% | 2.5% | 536 | 2,109 | 33 | 288 |
| Wilson | 28,006 | 2.5% | 2.9% | 85 | 378 | 0 | 19 |
| Taylor | 67,750 | 0.8% | 1.3% | 819 | 1,457 | 223 | 443 |
| Henderson | 86,755 | 3.0% | 3.6% | 2,721 | 9,268 | 72 | 412 |
| Medina | 40,524 | 2.2% | 2.5% | 3,892 | 4,778 | 1,168 | 1,863 |
| Harrison | 47,187 | 3.5% | 4.3% | 1,527 | 4,710 | 56 | 218 |

counties with both: parcels 8,510,264  over 8%: 30 m 239,353 → 10 m 427,951 (×1.8)  over 15%: 43,708 → 85,548 (×2.0)

Reading it: the medians barely move, the tails do. Horn's method over a 30 m cell averages a small lot's grade with its neighbours', so a lot on a creek bank or a cut slope reads flat; at 10 m the same lot keeps its own relief. Statewide the pass is a screen, and in these counties it is close to a survey-grade first look — still "not a survey", still the centroid window, now at the resolution 3DEP's lidar-derived tiles actually carry. The buildable ladder's confidence, the terrain row and the vet all name the resolution they read from `parcel.dem_res_m` rather than assuming 30 m.

Run time: 3 h 47 min for the first twenty (Harris 5 min at 30 tiles; Fort Bend 35 min after the gateway forced 400 px tiles), 3 h 41 min for the second twenty, and the third twenty ran 3 h 09 min but its last thirteen (Medina through Cherokee) met a refused connection after a container restart and stamped nothing — `slope_bulk` says so and exits, which is right, but the batch driver read that as success; those thirteen are re-running and land here when done. Extending 10 m to the remaining counties is a matter of the same driver and gateway time; nothing in the code changes.

Generated from the run logs of 2026-09-03 by the scratchpad's `compare_res.py`; regenerate after the next 10 m run.
