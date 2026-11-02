# Deed records — coverage, counted

Generated 2026-09-21 by `platform/etl/deeds_coverage.py`. Every count names its denominator. A CAD-reported reference is what the appraisal district printed beside the account; a linked row is the county clerk's own index entry matched by the county-scoped instrument number; a supported transfer is a conveyance-class instrument on a linked row. No document image has been read, and nothing here is a title opinion.

| Count | Value | Denominator |
|---|---:|---|
| Counties researched (clerk registry) | 234 | 254 counties in `data/deeds/clerks.yaml` |
| Counties with CAD deed references ingested | 64 | 253 counties with a parcel file on this box (254 in Texas) |
| Parcels with CAD deed references | 5,423,566 | 6,404,018 parcels in the ingested counties' files (84.7%); 12,461,694 parcels in this box's index, 253 counties (43.5%) |
| Parcels linked to at least one clerk index row | 365 | 5,423,566 parcels with references (0.0%); 12,461,694 in this box's index (0.0%) |
| Documents retrieved (clerk index rows, index only) | 300 | 301 instruments looked up; 7,935,713 CAD references held |
| Documents read (image OCR with page evidence) | 0 | 300 retrieved — no image has been retrieved or read |
| Parcels with two or more supported transfers | 4 | 365 linked parcels; 12,461,694 in this box's index |

Access classes across the registry: vendor_unverified 99, robots_disallow 86, no_online_index 32, unresearched 20, vendor_login 15, public_index_search 1, browser_challenge 1.

## County by county

| County | Format | Parcels in file | With CAD refs | Refs | Id kinds | Date kinds | Years | Linked parcels | Index rows | Transfers supported | Multi | Retrieved |
|---|---|---:|---:|---:|---|---|---|---:|---:|---:|---:|---|
| Tarrant | tad | 689,838 | 663,310 (96.2%) | 673,578 | none 585,375, book_page 93,903 | deed_date 677,149 | 1901–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Dallas | dcad | 693,556 | 641,811 (92.5%) | 680,636 | unverified 475,666, none 211,939 | deed_date 562,229, transfer_date 125,161 | 1877–2027 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Collin | dbf | 387,674 | 376,674 (97.2%) | 376,674 | deed_number 398,908, book_page 24,900, none 4,265 | deed_date 427,845 | 1818–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Travis | pacs_fixed | 380,876 | 364,452 (95.7%) | 374,095 | deed_number 382,934, none 40,584 | deed_date 423,502 | 1819–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Harris | hcad | 536,512 | 362,743 (67.6%) | 816,761 | film_code 1,353,510, instrument_number 1,064,207, unverified 23,496, none 15 | sale_date 2,441,217 | 1818–2024 | 365 | 369 | 313 | 4 | 2026-09-18 |
| Fort Bend | pde | 367,024 | 348,694 (95.0%) | 873,041 | unverified 813,148, book_page 69,832, none 28,954 | deed_date 724,410 | 1876–2026 | 0 | 0 | 0 | 0 | 2026-09-19 |
| Williamson | pde_socrata | 282,858 | 271,404 (96.0%) | 653,498 | unverified 567,674, book_page 66,057, none 24,859 | deed_date 648,420 | 1875–2026 | 0 | 0 | 0 | 0 | 2026-09-19 |
| Cameron | pacs_fixed | 185,061 | 166,603 (90.0%) | 166,603 | deed_number 139,998, none 46,842, book_page 2 | deed_date 186,055 | 1818–2027 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Galveston | pacs_fixed | 188,243 | 155,159 (82.4%) | 155,159 | deed_number 155,010, book_page 3,267, none 5 | deed_date 155,497 | 1907–2025 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Bell | pacs | 167,417 | 148,089 (88.5%) | 732,532 | unverified 488,441, book_page 223,065, none 82,757 | sale_date 622,041, recorded_date 143,721 | 1890–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Brazoria | pacs_fixed | 171,222 | 147,192 (86.0%) | 147,192 | book_page 157,322, none 2,364, deed_number 166 | deed_date 159,547 | 1914–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Smith | pacs | 140,245 | 124,134 (88.5%) | 124,138 | unverified 129,162, none 15,156 | recorded_date 134,414 | 1900–2027 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Nueces | pacs_fixed | 155,396 | 119,242 (76.7%) | 119,242 | deed_number 140,277, book_page 31, none 1 | deed_date 140,267 | 1825–2027 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Jefferson | pacs_fixed | 122,196 | 102,810 (84.1%) | 102,810 | deed_number 108,477, book_page 111, none 3 | deed_date 108,510 | 1904–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Liberty | pacs_fixed | 151,660 | 96,901 (63.9%) | 96,901 | book_page 65,976, deed_number 41,240, none 420 | deed_date 102,814 | 1897–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Guadalupe | pacs_fixed | 94,204 | 90,140 (95.7%) | 90,140 | deed_number 86,562, book_page 10,257, none 32 | deed_date 95,730 | 1872–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Kaufman | pacs_fixed | 94,525 | 84,944 (89.9%) | 84,946 | deed_number 85,641, book_page 4,655, none 67 | deed_date 90,126 | 1874–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Grayson | pacs_fixed | 89,318 | 72,649 (81.3%) | 72,901 | deed_number 61,603, book_page 27,307, none 998 | deed_date 89,349 | 1883–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Brazos | pacs_fixed | 74,664 | 69,795 (93.5%) | 69,797 | deed_number 66,646, book_page 12,142, none 3 | deed_date 78,766 | 1818–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Taylor | pacs_fixed | 69,737 | 62,084 (89.0%) | 62,221 | deed_number 52,375, book_page 13,930, none 48 | deed_date 66,349 | 1894–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Wichita | pacs_fixed | 57,444 | 55,487 (96.6%) | 55,727 | deed_number 55,711, book_page 587, none 279 | deed_date 56,575 | 1916–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Midland | webprop | 72,948 | 55,163 (75.6%) | 142,092 | unverified 138,314, none 36,254, book_page 338 | deed_date 140,066 | 1939–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Angelina | pacs_fixed | 60,693 | 52,010 (85.7%) | 52,013 | deed_number 50,164, book_page 5,211, none 49 | deed_date 54,227 | 1874–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Gregg | pacs_fixed | 76,067 | 49,738 (65.4%) | 49,924 | deed_number 45,985, book_page 4,960, none 8 | deed_date 50,902 | 1939–2025 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Hood | webprop | 51,251 | 48,286 (94.2%) | 212,459 | unverified 103,839, book_page 101,936, none 13,530 | deed_date 215,527 | 1894–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Bastrop | pacs | 62,963 | 44,354 (70.4%) | 224,110 | book_page 147,857, none 93,846, unverified 48,371 | sale_date 159,080, recorded_date 59,202 | 1869–5025 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Orange | orion | 46,258 | 43,314 (93.6%) | 103,204 | unverified 66,728, book_page 37,047, none 3,657 | deed_date 66,963, sale_date 10,036 | 1918–2026 | 0 | 0 | 0 | 0 | 2026-09-19 |
| Wood | pacs_fixed | 44,086 | 38,718 (87.8%) | 38,800 | deed_number 25,697, book_page 15,237, none 34 | deed_date 40,016 | 1879–2027 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Victoria | pacs_fixed | 43,987 | 37,579 (85.4%) | 37,584 | deed_number 30,831, book_page 8,473, none 92 | deed_date 39,387 | 1918–2024 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Johnson | pacs | 100,660 | 37,009 (36.8%) | 37,009 | unverified 28,794, book_page 7,015, none 1,397 | sale_date 36,873 | 1880–2027 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Hill | pacs_fixed | 39,027 | 36,840 (94.4%) | 36,959 | deed_number 34,199, book_page 3,142, none 993 | deed_date 38,004 | 1883–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| San Jacinto | pacs_fixed | 35,793 | 29,679 (82.9%) | 29,780 | deed_number 28,154, book_page 3,112, none 21 | deed_date 31,158 | 1944–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Brown | pacs_fixed | 31,167 | 26,111 (83.8%) | 26,121 | deed_number 22,560, book_page 4,162, none 4 | deed_date 26,546 | 1900–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Atascosa | pacs_fixed | 34,949 | 25,666 (73.4%) | 25,683 | deed_number 15,079, book_page 11,532, none 119 | deed_date 26,712 | 1923–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Bandera | pacs_fixed | 33,259 | 24,870 (74.8%) | 24,886 | deed_number 23,364, book_page 2,596, none 167 | deed_date 26,122 | 1946–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| San Patricio | pacs_fixed | 48,247 | 24,371 (50.5%) | 24,449 | deed_number 25,887, none 167, book_page 28 | deed_date 26,032 | 1913–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Wilson | pacs_fixed | 28,725 | 24,283 (84.5%) | 24,283 | deed_number 14,921, book_page 10,945, none 24 | deed_date 25,414 | 1901–2024 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Caldwell | pacs_fixed | 25,577 | 23,792 (93.0%) | 23,793 | deed_number 21,108, book_page 4,317, none 3 | deed_date 24,212 | 1871–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Aransas | pacs_fixed | 26,011 | 22,843 (87.8%) | 22,940 | deed_number 22,527, book_page 1,088, none 309 | deed_date 23,912 | 1926–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Freestone | gis_parcels | 23,934 | 21,975 (91.8%) | 21,975 | none 11,604, book_page 10,547 | deed_date 20,938, sale_date 957 | 1899–2027 | 0 | 0 | 0 | 0 | 2026-09-19 |
| Milam | pacs_fixed | 20,596 | 17,984 (87.3%) | 18,072 | book_page 9,544, deed_number 9,360, none 36 | deed_date 18,154 | 1886–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Shelby | pacs_fixed | 20,246 | 17,110 (84.5%) | 17,387 | deed_number 11,882, book_page 6,155, none 166 | deed_date 17,932 | 1903–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Titus | pacs_fixed | 20,370 | 17,083 (83.9%) | 17,086 | deed_number 13,021, book_page 4,416, none 4 | deed_date 17,418 | 1900–2025 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Lavaca | pacs_fixed | 19,767 | 16,881 (85.4%) | 17,577 | book_page 11,051, deed_number 8,257, none 29 | deed_date 19,029 | 1881–2027 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Gaines | pacs_fixed | 16,532 | 14,623 (88.5%) | 14,626 | book_page 16,525, deed_number 86, none 27 | deed_date 16,629 | 1818–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Trinity | pacs_fixed | 25,952 | 14,275 (55.0%) | 14,560 | book_page 15,641, none 45, deed_number 10 | deed_date 15,663 | 1931–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Bee | pacs_fixed | 23,030 | 14,234 (61.8%) | 14,234 | book_page 9,968, deed_number 6,443, none 356 | deed_date 16,695 | 1872–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Comanche | pacs_fixed | 17,173 | 12,348 (71.9%) | 14,525 | book_page 13,617, deed_number 1,020, none 23 | deed_date 14,635 | 1969–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Scurry | pacs_fixed | 13,546 | 10,917 (80.6%) | 11,058 | deed_number 9,742, book_page 2,229, none 319 | deed_date 12,253 | 1908–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Newton | pacs_fixed | 23,031 | 10,680 (46.4%) | 10,700 | deed_number 11,677, book_page 74, none 8 | deed_date 11,730 | 1912–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| DeWitt | gis_parcels | 20,763 | 10,486 (50.5%) | 10,487 | file_number 7,500, book_page 3,105, none 66 | deed_date 10,474 | 1825–2026 | 0 | 0 | 0 | 0 | 2026-09-19 |
| Gillespie | pacs_fixed | 31,648 | 9,834 (31.1%) | 21,799 | book_page 20,668, deed_number 2,276, none 38 | deed_date 22,809 | 1884–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Camp | pacs_fixed | 11,550 | 9,768 (84.6%) | 9,923 | deed_number 9,840, book_page 394, none 21 | deed_date 10,218 | 1907–2027 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Kimble | pacs_fixed | 9,556 | 8,502 (89.0%) | 8,584 | book_page 5,319, deed_number 3,823, none 4 | deed_date 9,099 | 1902–2025 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Hardin | pacs_fixed | 41,617 | 8,479 (20.4%) | 8,504 | deed_number 8,586, none 745, book_page 413 | deed_date 9,741 | 1976–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Dimmit | pacs_fixed | 9,444 | 7,951 (84.2%) | 8,270 | deed_number 5,622, none 3,434, book_page 1,380 | deed_date 10,435 | 1924–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Mitchell | pacs_fixed | 7,829 | 7,371 (94.1%) | 7,463 | deed_number 6,549, none 1,169, book_page 277 | deed_date 7,993 | 1929–2024 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Delta | pacs_fixed | 6,102 | 5,481 (89.8%) | 5,488 | deed_number 3,983, book_page 1,640, none 12 | deed_date 5,628 | 1944–2024 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Hudspeth | pacs_fixed | 23,601 | 4,759 (20.2%) | 4,761 | book_page 11,350, deed_number 1,182, none 2 | deed_date 12,522 | 1974–2020 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Washington | pacs_fixed | 22,899 | 4,406 (19.2%) | 4,406 | deed_number 5,041, book_page 99, none 6 | deed_date 5,139 | 1911–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Shackelford | pacs_fixed | 5,030 | 3,471 (69.0%) | 3,530 | deed_number 3,039, book_page 1,212, none 14 | deed_date 4,263 | 1930–2025 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Howard | pacs_fixed | 20,638 | 3,198 (15.5%) | 3,198 | deed_number 3,521, book_page 42, none 1 | deed_date 3,560 | 1825–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Yoakum | pacs_fixed | 7,288 | 2,555 (35.1%) | 2,555 | book_page 4,154, deed_number 41, none 1 | deed_date 4,178 | 1939–2024 | 0 | 0 | 0 | 0 | 2026-09-18 |
| Kenedy | pacs_fixed | 538 | 252 (46.8%) | 264 | deed_number 291, book_page 15 | deed_date 306 | 1965–2026 | 0 | 0 | 0 | 0 | 2026-09-18 |
