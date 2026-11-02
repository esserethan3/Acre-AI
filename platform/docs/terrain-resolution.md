# Terrain at ten metres — the priority counties

The slope pass reads the USGS 3DEP DEM at 30 m statewide. On 2026-09-03 it was re-run at 10 m (`slope_bulk.py --county X --res 10`, tiled at 1,500 px with the adaptive fallback; `terrain10.sh` drives a batch) over the counties that lead `priority-counties.md`, and each parcel there now carries `parcel.dem_res_m = 10`. The table lists all two hundred and fifty-three counties of `priority-counties.md`, stamped in thirteen batches between 2026-09-03 and 2026-09-05 (twelve of twenty and a last of thirteen).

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
| Ector | 75,704 | 0.7% | 1.0% | 0 | 71 | 0 | 5 |
| Grimes | 26,787 | 2.2% | 2.8% | 53 | 376 | 0 | 1 |
| Polk | 57,394 | 2.9% | 3.5% | 2,962 | 7,434 | 196 | 1,029 |
| Wood | 42,240 | 3.2% | 3.9% | 2,201 | 5,166 | 34 | 274 |
| Navarro | 44,985 | 1.7% | 2.1% | 220 | 884 | 2 | 24 |
| Atascosa | 34,637 | 1.8% | 2.1% | 31 | 96 | 1 | 3 |
| Coryell | 31,473 | 3.4% | 3.9% | 2,701 | 3,784 | 495 | 799 |
| Upshur | 28,485 | 4.3% | 5.2% | 1,867 | 4,797 | 72 | 274 |
| Hill | 38,620 | 2.4% | 2.8% | 1,351 | 2,303 | 206 | 452 |
| Fannin | 27,500 | 1.8% | 2.2% | 62 | 343 | 3 | 10 |
| San Patricio | 37,762 | 0.4% | 1.1% | 83 | 319 | 0 | 38 |
| Cherokee | 44,449 | 4.0% | 4.7% | 4,218 | 8,085 | 286 | 845 |
| Harrison | 47,187 | 3.5% | 4.3% | 1,527 | 4,710 | 56 | 218 |
| Cooke | 27,602 | 2.6% | 2.7% | 1,319 | 2,231 | 164 | 437 |
| Burleson | 20,699 | 2.4% | 2.8% | 99 | 570 | 0 | 6 |
| Austin | 21,608 | 1.7% | 2.3% | 43 | 201 | 0 | 10 |
| Gregg | 57,739 | 3.3% | 4.0% | 1,335 | 5,362 | 7 | 235 |
| Hardin | 36,553 | 0.8% | 1.4% | 27 | 147 | 1 | 3 |
| Washington | 22,374 | 3.6% | 4.3% | 98 | 598 | 0 | 1 |
| Hopkins | 24,312 | 1.8% | 2.4% | 6 | 85 | 0 | 1 |
| Blanco | 13,552 | 4.9% | 5.5% | 2,678 | 3,637 | 401 | 861 |
| Montague | 22,454 | 3.6% | 4.1% | 1,972 | 3,416 | 210 | 532 |
| Llano | 34,821 | 3.8% | 4.8% | 4,597 | 7,473 | 737 | 1,470 |
| Bandera | 32,743 | 5.6% | 6.4% | 11,044 | 13,198 | 4,644 | 6,290 |
| Lampasas | 15,126 | 4.0% | 4.5% | 1,055 | 1,732 | 208 | 270 |
| San Jacinto | 34,736 | 2.5% | 3.2% | 3,310 | 6,088 | 133 | 796 |
| Palo Pinto | 33,321 | 3.0% | 3.4% | 5,897 | 6,864 | 1,952 | 2,735 |
| Erath | 24,029 | 2.7% | 3.2% | 1,519 | 2,239 | 196 | 420 |
| Aransas | 24,961 | 0.5% | 1.4% | 3 | 56 | 0 | 1 |
| Angelina | 54,180 | 2.4% | 3.0% | 495 | 1,545 | 5 | 49 |
| Anderson | 31,650 | 4.2% | 5.0% | 3,521 | 6,509 | 277 | 685 |
| Gillespie | 11,954 | 3.5% | 3.9% | 1,428 | 1,864 | 230 | 443 |
| Milam | 20,481 | 2.3% | 2.8% | 83 | 392 | 3 | 21 |
| Orange | 45,893 | 0.4% | 1.0% | 1 | 15 | 0 | 0 |
| Freestone | 23,706 | 2.3% | 2.9% | 279 | 1,104 | 2 | 48 |
| Kerr | 34,435 | 5.6% | 6.2% | 11,366 | 13,057 | 3,888 | 5,671 |
| Gaines | 16,373 | 0.8% | 1.1% | 3 | 50 | 0 | 0 |
| Jones | 14,962 | 0.9% | 1.3% | 78 | 186 | 0 | 25 |
| Rusk | 33,888 | 4.1% | 5.0% | 1,527 | 4,334 | 8 | 83 |
| Rains | 12,018 | 2.0% | 2.5% | 42 | 195 | 0 | 0 |
| Lamar | 32,573 | 1.9% | 2.4% | 21 | 273 | 0 | 15 |
| Frio | 12,489 | 1.4% | 1.7% | 4 | 21 | 0 | 0 |
| Nacogdoches | 36,176 | 4.4% | 5.2% | 3,229 | 6,898 | 166 | 542 |
| Fayette | 19,690 | 2.4% | 3.0% | 439 | 963 | 72 | 273 |
| Maverick | 24,920 | 2.1% | 2.5% | 506 | 989 | 100 | 231 |
| Lee | 14,747 | 2.3% | 2.9% | 26 | 125 | 0 | 3 |
| Leon | 25,389 | 3.5% | 4.3% | 1,396 | 3,652 | 5 | 113 |
| Jack | 10,675 | 3.1% | 3.7% | 702 | 1,234 | 50 | 118 |
| Somervell | 6,607 | 4.4% | 5.0% | 1,077 | 1,590 | 121 | 276 |
| Robertson | 15,420 | 2.1% | 2.6% | 84 | 428 | 1 | 4 |
| Callahan | 11,027 | 1.6% | 2.0% | 228 | 349 | 15 | 30 |
| Trinity | 24,263 | 2.4% | 3.1% | 448 | 2,056 | 19 | 150 |
| Colorado | 21,135 | 1.3% | 1.7% | 62 | 207 | 1 | 15 |
| Falls | 17,663 | 1.4% | 1.7% | 24 | 171 | 0 | 3 |
| Bosque | 19,509 | 3.4% | 3.8% | 2,258 | 3,098 | 461 | 777 |
| Camp | 11,177 | 3.2% | 4.0% | 393 | 1,355 | 8 | 151 |
| Tyler | 23,241 | 3.3% | 3.8% | 1,085 | 2,558 | 23 | 116 |
| Comanche | 14,329 | 2.6% | 3.2% | 278 | 658 | 16 | 57 |
| Starr | 34,384 | 1.3% | 1.7% | 551 | 1,294 | 45 | 211 |
| Victoria | 43,970 | 0.4% | 1.1% | 28 | 132 | 0 | 12 |
| Live Oak | 14,731 | 2.5% | 3.0% | 570 | 1,142 | 39 | 259 |
| Moore | 11,537 | 0.4% | 0.7% | 148 | 336 | 15 | 49 |
| Archer | 8,785 | 1.5% | 1.9% | 18 | 83 | 3 | 11 |
| Uvalde | 20,754 | 1.3% | 1.6% | 2,616 | 2,997 | 1,604 | 1,887 |
| Brown | 31,030 | 2.0% | 2.2% | 1,791 | 2,746 | 198 | 659 |
| Franklin | 16,208 | 3.3% | 4.1% | 977 | 2,914 | 39 | 329 |
| Panola | 15,829 | 2.5% | 3.3% | 115 | 605 | 1 | 19 |
| Eastland | 19,844 | 2.1% | 2.6% | 664 | 1,136 | 60 | 191 |
| Clay | 13,148 | 2.0% | 2.4% | 40 | 133 | 0 | 7 |
| Wharton | 29,600 | 0.3% | 0.8% | 27 | 131 | 0 | 15 |
| Delta | 6,043 | 1.5% | 1.9% | 0 | 23 | 0 | 0 |
| Limestone | 20,186 | 1.9% | 2.4% | 116 | 368 | 3 | 13 |
| Madison | 9,943 | 1.8% | 2.3% | 10 | 42 | 0 | 3 |
| Hudspeth | 21,776 | 2.2% | 2.6% | 2,201 | 3,232 | 953 | 1,409 |
| DeWitt | 20,750 | 1.9% | 2.3% | 87 | 217 | 1 | 32 |
| Hamilton | 11,767 | 3.3% | 3.8% | 538 | 990 | 44 | 97 |
| Val Verde | 31,165 | 2.4% | 2.8% | 3,941 | 4,980 | 1,625 | 2,406 |
| Young | 15,017 | 1.9% | 2.4% | 618 | 1,016 | 67 | 141 |
| Dallam | 5,909 | 0.7% | 1.0% | 1 | 7 | 0 | 0 |
| Stephens | 10,274 | 2.6% | 3.1% | 460 | 892 | 26 | 132 |
| Wichita | 57,417 | 1.1% | 1.5% | 160 | 520 | 4 | 75 |
| Gonzales | 19,762 | 2.3% | 2.7% | 152 | 341 | 13 | 65 |
| Lynn | 6,937 | 0.6% | 0.9% | 4 | 11 | 0 | 1 |
| Karnes | 12,396 | 2.5% | 2.9% | 33 | 100 | 0 | 13 |
| Andrews | 10,468 | 0.8% | 1.2% | 1 | 5 | 0 | 0 |
| Coleman | 10,570 | 1.9% | 2.3% | 284 | 446 | 31 | 45 |
| Jackson | 16,584 | 0.3% | 0.8% | 0 | 53 | 0 | 0 |
| Lavaca | 18,813 | 2.1% | 2.5% | 8 | 98 | 0 | 5 |
| Titus | 20,038 | 2.6% | 3.3% | 57 | 684 | 0 | 9 |
| Morris | 10,748 | 3.7% | 4.5% | 615 | 1,382 | 22 | 91 |
| Goliad | 9,544 | 1.8% | 2.1% | 29 | 136 | 4 | 18 |
| Bee | 16,596 | 1.3% | 1.7% | 1 | 54 | 0 | 1 |
| Cass | 31,830 | 4.3% | 5.2% | 2,081 | 5,084 | 31 | 223 |
| Sabine | 15,911 | 3.9% | 4.9% | 1,524 | 3,344 | 31 | 456 |
| Bailey | 5,817 | 0.8% | 1.1% | 0 | 7 | 0 | 0 |
| Shelby | 19,174 | 3.7% | 4.7% | 984 | 2,516 | 22 | 162 |
| Red River | 11,471 | 1.8% | 2.4% | 1 | 81 | 0 | 3 |
| Houston | 24,935 | 2.8% | 3.5% | 636 | 1,746 | 0 | 64 |
| Mills | 8,564 | 3.5% | 4.0% | 479 | 867 | 28 | 69 |
| Kimble | 8,962 | 4.6% | 5.3% | 1,719 | 2,369 | 357 | 617 |
| Matagorda | 35,620 | 0.3% | 0.9% | 3 | 171 | 0 | 9 |
| Throckmorton | 4,418 | 2.2% | 2.7% | 156 | 257 | 3 | 14 |
| Coke | 6,454 | 2.6% | 3.2% | 606 | 927 | 150 | 248 |
| Briscoe | 3,517 | 0.9% | 1.1% | 497 | 677 | 198 | 400 |
| Baylor | 5,757 | 1.4% | 1.8% | 83 | 370 | 1 | 33 |
| Culberson | 12,025 | 2.1% | 2.4% | 1,723 | 2,234 | 902 | 1,186 |
| Kinney | 9,806 | 1.2% | 1.4% | 607 | 740 | 161 | 312 |
| Oldham | 3,791 | 1.2% | 1.4% | 259 | 600 | 11 | 82 |
| Shackelford | 4,875 | 2.1% | 2.5% | 158 | 295 | 5 | 10 |
| Castro | 6,240 | 0.7% | 0.9% | 0 | 1 | 0 | 0 |
| Glasscock | 2,524 | 1.2% | 1.4% | 0 | 5 | 0 | 0 |
| Hall | 5,604 | 1.7% | 2.2% | 349 | 735 | 16 | 126 |
| Carson | 6,271 | 0.7% | 1.0% | 50 | 178 | 1 | 11 |
| La Salle | 7,923 | 1.5% | 1.8% | 1 | 15 | 0 | 0 |
| Real | 7,772 | 5.1% | 6.3% | 3,019 | 3,363 | 2,131 | 2,398 |
| Childress | 5,656 | 1.5% | 1.9% | 12 | 124 | 0 | 2 |
| Cochran | 4,964 | 0.7% | 1.1% | 0 | 4 | 0 | 0 |
| Mason | 8,398 | 3.9% | 4.6% | 1,118 | 1,585 | 101 | 246 |
| Irion | 2,950 | 3.0% | 3.3% | 90 | 141 | 0 | 2 |
| Roberts | 2,218 | 5.5% | 7.1% | 521 | 882 | 44 | 236 |
| Concho | 7,601 | 1.8% | 2.0% | 48 | 115 | 4 | 16 |
| Hockley | 15,678 | 0.6% | 0.9% | 1 | 5 | 0 | 0 |
| Sterling | 2,231 | 2.0% | 2.4% | 133 | 157 | 15 | 25 |
| Haskell | 8,078 | 0.8% | 1.1% | 24 | 40 | 2 | 5 |
| Refugio | 7,208 | 0.4% | 1.0% | 1 | 54 | 0 | 2 |
| Jim Wells | 27,856 | 0.7% | 1.0% | 100 | 250 | 0 | 20 |
| Stonewall | 4,709 | 1.7% | 2.3% | 144 | 508 | 1 | 37 |
| Fisher | 6,379 | 1.8% | 2.2% | 76 | 163 | 10 | 54 |
| Jasper | 30,492 | 2.7% | 3.3% | 2,508 | 4,485 | 153 | 626 |
| Loving | 1,738 | 1.1% | 1.4% | 0 | 2 | 0 | 0 |
| Kenedy | 521 | 0.7% | 1.1% | 0 | 0 | 0 | 0 |
| Sherman | 3,466 | 0.5% | 0.8% | 5 | 10 | 0 | 0 |
| Collingsworth | 4,400 | 1.4% | 2.0% | 120 | 362 | 0 | 39 |
| Deaf Smith | 10,392 | 0.5% | 0.8% | 28 | 40 | 2 | 13 |
| McMullen | 3,293 | 1.8% | 2.1% | 4 | 31 | 0 | 0 |
| Terrell | 5,134 | 5.1% | 6.4% | 1,720 | 2,172 | 595 | 1,005 |
| Dickens | 4,441 | 1.9% | 2.3% | 293 | 433 | 38 | 173 |
| Edwards | 8,614 | 6.3% | 7.3% | 3,337 | 3,967 | 1,054 | 1,756 |
| Foard | 4,526 | 1.1% | 1.4% | 43 | 164 | 0 | 18 |
| Armstrong | 3,554 | 0.8% | 1.0% | 614 | 747 | 276 | 489 |
| Mitchell | 7,570 | 2.0% | 2.3% | 87 | 280 | 2 | 17 |
| Motley | 4,404 | 2.2% | 2.9% | 142 | 616 | 2 | 47 |
| Menard | 5,520 | 2.9% | 3.1% | 171 | 314 | 26 | 54 |
| King | 1,770 | 3.5% | 4.6% | 217 | 449 | 8 | 91 |
| Brewster | 17,628 | 2.6% | 3.1% | 4,466 | 5,773 | 1,892 | 3,407 |
| Kent | 3,259 | 2.1% | 2.6% | 248 | 532 | 25 | 145 |
| Zapata | 10,830 | 2.5% | 2.9% | 59 | 241 | 0 | 5 |
| Crosby | 6,271 | 0.4% | 0.7% | 149 | 269 | 9 | 69 |
| Swisher | 6,322 | 0.6% | 0.8% | 8 | 11 | 0 | 3 |
| Crane | 5,568 | 0.9% | 1.3% | 5 | 184 | 0 | 2 |
| Martin | 6,584 | 0.8% | 1.1% | 0 | 0 | 0 | 0 |
| Borden | 2,541 | 2.0% | 2.5% | 93 | 123 | 17 | 40 |
| Sutton | 5,481 | 3.6% | 4.0% | 638 | 791 | 64 | 107 |
| Yoakum | 6,987 | 0.9% | 1.3% | 0 | 15 | 0 | 1 |
| Knox | 5,407 | 0.7% | 1.1% | 35 | 184 | 0 | 22 |
| Tom Green | 58,555 | 1.1% | 1.5% | 439 | 928 | 19 | 106 |
| Cottle | 3,734 | 1.9% | 2.5% | 120 | 455 | 0 | 58 |
| Willacy | 12,131 | 0.3% | 0.7% | 0 | 15 | 0 | 0 |
| Calhoun | 22,425 | 0.3% | 0.8% | 0 | 171 | 0 | 5 |
| McCulloch | 9,548 | 2.3% | 2.6% | 132 | 309 | 9 | 10 |
| Schleicher | 4,735 | 1.9% | 2.1% | 10 | 21 | 0 | 0 |
| Hardeman | 6,363 | 1.1% | 1.4% | 69 | 131 | 4 | 42 |
| Wheeler | 6,689 | 2.5% | 3.1% | 31 | 125 | 1 | 3 |
| Lipscomb | 3,250 | 2.3% | 2.9% | 16 | 94 | 0 | 2 |
| San Augustine | 10,651 | 4.1% | 5.1% | 709 | 1,842 | 11 | 92 |
| Marion | 17,331 | 4.8% | 5.6% | 3,231 | 4,898 | 407 | 1,108 |
| Runnels | 12,715 | 1.3% | 1.6% | 106 | 198 | 22 | 33 |
| Upton | 4,692 | 1.1% | 1.3% | 92 | 142 | 20 | 30 |
| Parmer | 5,802 | 0.6% | 0.8% | 0 | 2 | 0 | 0 |
| Terry | 8,851 | 0.8% | 1.1% | 0 | 24 | 0 | 0 |
| Jeff Davis | 6,296 | 6.7% | 8.2% | 2,950 | 3,170 | 2,073 | 2,376 |
| San Saba | 10,215 | 3.3% | 3.9% | 699 | 1,248 | 54 | 136 |
| Duval | 12,968 | 1.4% | 1.7% | 1 | 23 | 0 | 0 |
| Hemphill | 3,959 | 4.1% | 5.1% | 219 | 633 | 3 | 55 |
| Ochiltree | 6,491 | 0.4% | 0.8% | 47 | 128 | 5 | 12 |
| Hansford | 5,450 | 0.4% | 0.8% | 50 | 139 | 0 | 7 |
| Newton | 16,176 | 2.1% | 2.9% | 531 | 1,567 | 0 | 117 |
| Jim Hogg | 3,703 | 1.3% | 1.6% | 0 | 2 | 0 | 0 |
| Reagan | 3,265 | 0.8% | 1.0% | 2 | 4 | 0 | 0 |
| Crockett | 8,972 | 4.9% | 5.3% | 2,749 | 3,129 | 751 | 1,041 |
| Gray | 15,159 | 0.8% | 1.2% | 136 | 492 | 1 | 30 |
| Lamb | 12,433 | 0.6% | 0.9% | 2 | 2 | 0 | 0 |
| Floyd | 6,710 | 0.3% | 0.6% | 158 | 197 | 15 | 78 |
| Hartley | 5,451 | 1.0% | 1.3% | 46 | 119 | 2 | 10 |
| Brooks | 5,218 | 0.6% | 1.1% | 0 | 8 | 0 | 2 |
| Winkler | 6,847 | 0.6% | 1.2% | 1 | 117 | 0 | 0 |
| Wilbarger | 10,203 | 0.7% | 1.3% | 3 | 34 | 0 | 1 |
| Dimmit | 9,134 | 1.5% | 1.8% | 0 | 24 | 0 | 0 |
| Presidio | 15,813 | 3.0% | 4.0% | 3,936 | 5,476 | 1,554 | 3,130 |
| Zavala | 8,905 | 1.0% | 1.3% | 1 | 45 | 0 | 1 |
| Pecos | 12,082 | 1.1% | 1.2% | 1,091 | 1,255 | 331 | 491 |
| Nueces | 146,337 | 0.3% | 1.0% | 116 | 1,435 | 16 | 81 |
| Hale | 13,187 | 0.4% | 0.7% | 0 | 2 | 0 | 0 |
| Kleberg | 14,826 | 0.4% | 0.9% | 2 | 32 | 0 | 0 |
| Nolan | 12,511 | 2.8% | 3.2% | 332 | 672 | 27 | 90 |
| Ward | 14,669 | 0.5% | 1.0% | 0 | 12 | 0 | 0 |
| Scurry | 13,258 | 1.7% | 2.0% | 175 | 355 | 16 | 97 |
| Dawson | 8,828 | 1.0% | 1.3% | 6 | 18 | 0 | 1 |
| Hutchinson | 17,481 | 3.0% | 3.4% | 1,040 | 2,306 | 88 | 499 |
| Bowie | 53,172 | 1.9% | 2.5% | 64 | 538 | 1 | 15 |
| Garza | 5,184 | 1.1% | 1.5% | 248 | 491 | 27 | 107 |
| Jefferson | 121,968 | 0.2% | 1.0% | 0 | 298 | 0 | 24 |
| Reeves | 13,887 | 0.5% | 0.8% | 339 | 368 | 71 | 98 |
| Potter | 53,482 | 1.3% | 1.5% | 786 | 1,742 | 88 | 282 |
| Howard | 19,805 | 2.2% | 2.5% | 218 | 997 | 24 | 108 |

counties with both: parcels 12,121,440  over 8%: 30 m 391,144 → 10 m 689,866 (×1.8)  over 15%: 77,952 → 147,049 (×1.9)

Reading it: the medians barely move, the tails do. Horn's method over a 30 m cell averages a small lot's grade with its neighbours', so a lot on a creek bank or a cut slope reads flat; at 10 m the same lot keeps its own relief. Statewide the pass is a screen, and in these counties it is close to a survey-grade first look — still "not a survey", still the centroid window, now at the resolution 3DEP's lidar-derived tiles actually carry. The buildable ladder's confidence, the terrain row and the vet all name the resolution they read from `parcel.dem_res_m` rather than assuming 30 m.

Run time: 3 h 47 min for the first twenty (Harris 5 min at 30 tiles; Fort Bend 35 min after the gateway forced 400 px tiles), 3 h 41 min for the second twenty, 3 h 09 min for the third — whose last thirteen met a refused connection after a container restart and stamped nothing, which the batch driver read as success; `slope_bulk` now exits non-zero for an unstamped county, and the thirteen were re-run over 6 h 41 min on a slow evening gateway alongside the fourth batch, which itself took 7 h 23 min for the same reason. The fifth batch took 5 h 32 min of stamping across the day: Nacogdoches met a 3DEP 502 mid-batch, the driver stalled on a dead proxy port after a harness restart with Lee in flight, and the last eight counties were relaunched under the live proxy and finished in 92 minutes. The sixth batch ran clean: twenty counties in 4 h 37 min with no retries. The seventh took 7 h 50 min of wall time (11:18 to 19:08 UTC) for a different reason: from 15:55 it shared the gateway with the eighth batch, run side by side at the user's direction to halve the remaining calendar time, and a container restart at 18:00 moved the proxy port under both drivers, so their last counties were relaunched on the live port at 18:04 and finished without a retry. Two batches at once roughly halve the wall time per county pair while each county takes about twice as long. The eighth batch bears that out: 10 h 0 min of wall time (16:18 to 02:17 UTC) beside the seventh and then the ninth, including the same restart relaunch, with Culberson alone taking 1 h 39 min for its ninety-odd tiles. The ninth batch ran 8 h 15 min of wall time (19:09 to 03:24 UTC) beside the eighth and then the tenth, with no retries. The tenth ran 8 h 2 min (02:17 to 10:19 UTC) beside the ninth and then the eleventh, including a second container restart at 07:00 that moved the proxy port under both drivers and a relaunch of the remaining counties on the live port, with Brewster — the largest county in the state — taking 1 h 13 min. The eleventh ran 8 h 3 min (03:33 to 11:36 UTC) beside the tenth and then the twelfth, through the same 07:00 relaunch, with no retries. The twelfth ran 8 h 25 min (10:32 to 18:57 UTC) beside the eleventh and then the thirteenth, with no retries; Presidio took 1 h 11 min and Pecos 47 min for their hundred-odd tiles each. The thirteenth — the last, thirteen counties from Ward to Howard — ran 5 h 23 min (11:52 to 17:15 UTC) beside the twelfth, with no retries. In all, 253 counties and 12.1 million parcels were re-read at 10 m in about 58 hours of calendar time, with batches paired from the seventh onward. Extending 10 m beyond the priority table is a matter of the same driver and gateway time; nothing in the code changes.

Generated from the run logs of 2026-09-03 and 2026-09-04 by the scratchpad's `compare_res.py`; regenerate after the next 10 m run.
