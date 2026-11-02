"""
records_sample — a SAMPLE instrument set, for showing the land desk before a
county's clerk records are loaded. It is not anyone's record.

Every party is fictitious and named so it reads as one (Sample, Example, Demo,
Specimen, Placeholder). Every page carries a SAMPLE watermark, every row is
flagged sample=True, and the portal labels the set wherever it appears. The
set is attached to one real tract's legal description (Section 13, Block 41,
T-1-S, T&P RR Co. Survey, A-334, Midland County) only so the matching, the
reading and the runsheet have something to work on; nothing in it describes
that tract's title, its owners, its leases or its operators.

The pages are drawn from this text and then READ BACK by OCR like any scan:
the reader never sees the text below, only the page images.
"""
from __future__ import annotations

COUNTY = "Midland"
APN = "00004110.013.1000"
LEGAL = "All of Section 13, Block 41, T-1-S, T&P RR Co. Survey, Abstract 334, Midland County, Texas, containing 640 acres, more or less"
NOTICE = "SAMPLE DOCUMENT FOR DEMONSTRATION. NOT A RECORDED INSTRUMENT. ALL PARTIES ARE FICTITIOUS."

# id, type, dated, filed, volume, page, instrument no, pages, grantors, grantees, legal (as the index would carry it), index_only, body
SET = [
    {"id": "S01", "type": "Warranty deed", "dated": "1974-03-12", "filed": "1974-03-20", "volume": "612", "page": "233", "inst": None, "pages": 2,
     "grantors": ["SAMPLE RANCH CO."], "grantees": ["PAT EXAMPLE"],
     "legal": {"Sec": "13", "Block": "41 T1S", "Survey": "T&P RR CO", "Abst": "334"},
     "body": [
         "WARRANTY DEED",
         "THE STATE OF TEXAS  §\nCOUNTY OF MIDLAND    §   KNOW ALL MEN BY THESE PRESENTS:",
         "That SAMPLE RANCH CO., a Texas corporation, as Grantor, for and in consideration of the sum of Ten and No/100 Dollars ($10.00) and other good and valuable consideration paid by PAT EXAMPLE, as Grantee, the receipt of which is hereby acknowledged, has GRANTED, SOLD and CONVEYED, and by these presents does GRANT, SELL and CONVEY unto the said Grantee the following described land in Midland County, Texas, to-wit:",
         LEGAL + ".",
         "SAVE AND EXCEPT, and there is hereby reserved unto Grantor, its successors and assigns, an undivided one-half (1/2) interest in and to all of the oil, gas and other minerals in, on and under said land.",
         "TO HAVE AND TO HOLD the above described premises, together with all and singular the rights and appurtenances thereto in anywise belonging, unto the said Grantee, Grantee's heirs and assigns forever.",
         "EXECUTED this 12th day of March, 1974.",
         "SAMPLE RANCH CO.\nBy: ______________________  President",
     ]},
    {"id": "S02", "type": "Oil and gas lease", "dated": "1979-06-01", "filed": "1979-06-15", "volume": "698", "page": "41", "inst": None, "pages": 2,
     "grantors": ["PAT EXAMPLE"], "grantees": ["DEMO PETROLEUM CORP."],
     "legal": {"Sec": "13", "Block": "41 T1S", "Survey": "T&P RR CO", "Abst": "334"},
     "body": [
         "OIL, GAS AND MINERAL LEASE",
         "THIS AGREEMENT made this 1st day of June, 1979, between PAT EXAMPLE, as Lessor, and DEMO PETROLEUM CORP., as Lessee, WITNESSETH:",
         "1. Lessor, in consideration of Ten and No/100 Dollars ($10.00) in hand paid, hereby grants, leases and lets exclusively unto Lessee for the purpose of investigating, exploring, drilling and producing oil and gas the following described land in Midland County, Texas, to-wit:",
         LEGAL + ".",
         "2. Subject to the other provisions herein contained, this lease shall be for a term of three (3) years from this date (called primary term) and as long thereafter as oil, gas or other mineral is produced from said land.",
         "3. The royalties to be paid by Lessee are: on oil, one-eighth (1/8) of that produced and saved from said land; on gas, one-eighth (1/8) of the market value at the well.",
         "IN WITNESS WHEREOF, this instrument is executed on the date first above written.",
         "PAT EXAMPLE, Lessor",
     ]},
    {"id": "S03", "type": "Right-of-way easement", "dated": "1981-09-10", "filed": "1981-09-28", "volume": "721", "page": "388", "inst": None, "pages": 3,
     "grantors": ["PAT EXAMPLE"], "grantees": ["SAMPLE PIPELINE CO."],
     "legal": {"Survey": "T&P RR CO", "Abst": "334"}, "index_only": True, "body": []},
    {"id": "S04", "type": "Release of oil and gas lease", "dated": "1983-02-14", "filed": "1983-02-22", "volume": "745", "page": "102", "inst": None, "pages": 1,
     "grantors": ["DEMO PETROLEUM CORP."], "grantees": ["PAT EXAMPLE"],
     "legal": {"Sec": "13", "Block": "41 T1S", "Survey": "T&P RR CO", "Abst": "334"},
     "body": [
         "RELEASE OF OIL AND GAS LEASE",
         "KNOW ALL MEN BY THESE PRESENTS: That DEMO PETROLEUM CORP., as Releasor, the owner and holder of that certain Oil, Gas and Mineral Lease dated June 1, 1979, from PAT EXAMPLE, as Lessor, recorded in Volume 698, Page 41 of the Deed Records of Midland County, Texas, does hereby release, relinquish and surrender unto PAT EXAMPLE, as Releasee, all of its right, title and interest in and to said lease insofar as it covers the following described land:",
         LEGAL + ".",
         "EXECUTED this 14th day of February, 1983.",
         "DEMO PETROLEUM CORP.\nBy: ______________________",
     ]},
    {"id": "S05", "type": "Deed of trust", "dated": "1992-05-04", "filed": "1992-05-06", "volume": "1012", "page": "77", "inst": None, "pages": 2,
     "grantors": ["PAT EXAMPLE"], "grantees": ["PLACEHOLDER STATE BANK"],
     "legal": {}, "body": [
         "DEED OF TRUST",
         "THIS DEED OF TRUST is made the 4th day of May, 1992, by PAT EXAMPLE, as Grantor, to the Trustee named below for the benefit of PLACEHOLDER STATE BANK, as Beneficiary, to secure a note in the original principal sum of $250,000.00.",
         "Grantor conveys to Trustee, in trust, all lands now owned by Grantor situated in Midland County, Texas, together with all improvements thereon.",
         "This Deed of Trust secures the payment of the note and all renewals and extensions thereof.",
         "PAT EXAMPLE, Grantor",
     ]},
    {"id": "S06", "type": "Release of lien", "dated": "1999-11-30", "filed": "1999-12-03", "volume": "1288", "page": "501", "inst": None, "pages": 1,
     "grantors": ["PLACEHOLDER STATE BANK"], "grantees": ["PAT EXAMPLE"],
     "legal": {}, "body": [
         "RELEASE OF LIEN",
         "PLACEHOLDER STATE BANK, as the legal owner and holder of the note secured by the Deed of Trust dated May 4, 1992, executed by PAT EXAMPLE, recorded in Volume 1012, Page 77 of the Deed of Trust Records of Midland County, Texas, acknowledges payment in full and releases the lien of said Deed of Trust.",
         "EXECUTED this 30th day of November, 1999.",
         "PLACEHOLDER STATE BANK\nBy: ______________________  Vice President",
     ]},
    {"id": "S07", "type": "Probate (muniment of title)", "dated": "2005-08-22", "filed": "2005-09-02", "volume": None, "page": None, "inst": "2005-0021187", "pages": 3,
     "grantors": ["ESTATE OF PAT EXAMPLE"], "grantees": ["EXAMPLE FAMILY PARTNERS, LTD."],
     "legal": {"Sec": "13", "Block": "41 T1S", "Survey": "T&P RR CO", "Abst": "334"},
     "body": [
         "ORDER ADMITTING WILL TO PROBATE AS MUNIMENT OF TITLE",
         "IN THE ESTATE OF PAT EXAMPLE, DECEASED. On this the 22nd day of August, 2005, the Court heard the application to probate the Last Will and Testament of PAT EXAMPLE, Deceased, as a muniment of title.",
         "IT IS ORDERED that the will is admitted to probate as a muniment of title, and that this order shall constitute sufficient legal authority for all persons owing money to the estate, and for the transfer of the property of the estate, including the following described land, to EXAMPLE FAMILY PARTNERS, LTD., the sole devisee under said will:",
         LEGAL + ".",
         "SIGNED this 22nd day of August, 2005.",
         "______________________  JUDGE PRESIDING",
     ]},
    {"id": "S08", "type": "Oil and gas lease", "dated": "2010-04-06", "filed": "2010-04-19", "volume": "3301", "page": "12", "inst": "2010-0008841", "pages": 2,
     "grantors": ["EXAMPLE FAMILY PARTNERS, LTD."], "grantees": ["SPECIMEN ENERGY LLC"],
     "legal": {"Sec": "13", "Block": "41 T1S", "Survey": "T&P RR CO", "Abst": "334"},
     "margin_note": "see corr. Vol 3290 Pg 455",
     "body": [
         "OIL, GAS AND MINERAL LEASE",
         "THIS AGREEMENT made this 6th day of April, 2010, between EXAMPLE FAMILY PARTNERS, LTD., as Lessor, and SPECIMEN ENERGY LLC, as Lessee, WITNESSETH:",
         "1. Lessor, in consideration of Ten and No/100 Dollars ($10.00) in hand paid, hereby grants, leases and lets exclusively unto Lessee for the purpose of investigating, exploring, drilling and producing oil and gas the following described land in Midland County, Texas, to-wit:",
         LEGAL + ".",
         "2. Subject to the other provisions herein contained, this lease shall be for a term of three (3) years from this date (called primary term) and as long thereafter as oil, gas or other mineral is produced from said land.",
         "3. The royalties to be paid by Lessee are: on oil, one-fourth (1/4) of that produced and saved from said land; on gas, one-fourth (1/4) of the market value at the well.",
         "4. Lessee shall have the right to pool or combine the acreage covered by this lease with other land in the immediate vicinity, in units not exceeding 640 acres.",
         "5. This lease is made subject to the mineral reservation in the deed recorded in Volume 612, Page 233, and to the correction deed recorded in Volume 2950, Page 210 of the Deed Records of Midland County, Texas.",
         "IN WITNESS WHEREOF, this instrument is executed on the date first above written.",
         "EXAMPLE FAMILY PARTNERS, LTD., Lessor\nBy: ______________________  General Partner",
     ]},
    {"id": "S09", "type": "Assignment of oil and gas lease", "dated": "2011-02-01", "filed": "2011-02-10", "volume": None, "page": None, "inst": "2011-0003310", "pages": 2,
     "grantors": ["SPECIMEN ENERGY LLC"], "grantees": ["DEMO OPERATING LLC"],
     "legal": {"Sec": "13", "Block": "41 T1S", "Survey": "T&P RR CO", "Abst": "334"},
     "body": [
         "ASSIGNMENT OF OIL AND GAS LEASE",
         "SPECIMEN ENERGY LLC, as Assignor, for good and valuable consideration, does hereby assign, transfer and convey unto DEMO OPERATING LLC, as Assignee, all of its right, title and interest in and to the Oil, Gas and Mineral Lease dated April 6, 2010, from EXAMPLE FAMILY PARTNERS, LTD., as Lessor, recorded as Instrument No. 2010-0008841 of the Official Public Records of Midland County, Texas, insofar as it covers:",
         LEGAL + ".",
         "EXECUTED this 1st day of February, 2011.",
         "SPECIMEN ENERGY LLC\nBy: ______________________",
     ]},
    {"id": "S10", "type": "Pooling designation", "dated": "2012-07-09", "filed": "2012-07-16", "volume": None, "page": None, "inst": "2012-0015502", "pages": 2,
     "grantors": ["DEMO OPERATING LLC"], "grantees": [],
     "legal": {"Sec": "13", "Block": "41 T1S", "Survey": "T&P RR CO", "Abst": "334"},
     "body": [
         "DESIGNATION OF POOLED UNIT  -  SAMPLE 13 UNIT",
         "DEMO OPERATING LLC, as Operator and owner of the leases described below, acting under the pooling authority granted in said leases, hereby designates the SAMPLE 13 UNIT, containing 640 acres, more or less, comprised of the following tracts:",
         "Tract 1: The North one-half (N/2) of Section 13, Block 41, T-1-S, T&P RR Co. Survey, Abstract 334, Midland County, Texas, containing 320 acres, more or less, covered by the lease recorded as Instrument No. 2010-0008841.",
         "Tract 2: The South one-half (S/2) of Section 12, Block 41, T-1-S, T&P RR Co. Survey, Midland County, Texas, containing 320 acres, more or less.",
         "The unit is designated for the production of oil and gas from all depths, effective July 1, 2012.",
         "DEMO OPERATING LLC\nBy: ______________________",
     ]},
    {"id": "S11", "type": "Oil and gas lease", "dated": "2014-03-03", "filed": "2014-03-12", "volume": None, "page": None, "inst": "2014-0006120", "pages": 2,
     "grantors": ["EXAMPLE FAMILY PARTNERS, LTD."], "grantees": ["PLACEHOLDER RESOURCES LP"],
     "legal": {"Sec": "13", "Block": "41 T1S", "Survey": "T&P RR CO", "Abst": "334"},
     "body": [
         "OIL, GAS AND MINERAL LEASE",
         "THIS AGREEMENT made this 3rd day of March, 2014, between EXAMPLE FAMILY PARTNERS, LTD., as Lessor, and PLACEHOLDER RESOURCES LP, as Lessee, WITNESSETH:",
         "1. Lessor hereby grants, leases and lets exclusively unto Lessee the following described land in Midland County, Texas, to-wit:",
         "The South one-half (S/2) of Section 13, Block 41, T-1-S, T&P RR Co. Survey, Abstract 334, Midland County, Texas, containing 320 acres, more or less.",
         "2. This lease shall be for a term of three (3) years from this date (called primary term) and as long thereafter as oil, gas or other mineral is produced from said land.",
         "3. The royalties to be paid by Lessee are: on oil, one-fifth (1/5) of that produced and saved from said land.",
         "EXAMPLE FAMILY PARTNERS, LTD., Lessor\nBy: ______________________  General Partner",
     ]},
    {"id": "S12", "type": "Partial release of oil and gas lease", "dated": "2016-05-10", "filed": "2016-05-18", "volume": None, "page": None, "inst": "2016-0010021", "pages": 1,
     "grantors": ["DEMO OPERATING LLC"], "grantees": ["EXAMPLE FAMILY PARTNERS, LTD."],
     "legal": {"Sec": "13", "Block": "41 T1S", "Survey": "T&P RR CO", "Abst": "334"},
     "body": [
         "PARTIAL RELEASE OF OIL AND GAS LEASE",
         "DEMO OPERATING LLC, as Releasor, the owner of the Oil, Gas and Mineral Lease dated April 6, 2010, recorded as Instrument No. 2010-0008841 of the Official Public Records of Midland County, Texas, does hereby release unto EXAMPLE FAMILY PARTNERS, LTD., as Releasee, said lease insofar and only insofar as it covers the following described land:",
         "The South one-half (S/2) of Section 13, Block 41, T-1-S, T&P RR Co. Survey, Abstract 334, Midland County, Texas, containing 320 acres, more or less.",
         "Said lease remains in full force and effect as to the remaining lands covered thereby.",
         "EXECUTED this 10th day of May, 2016.",
         "DEMO OPERATING LLC\nBy: ______________________",
     ]},
    {"id": "S13", "type": "Road and surface use easement", "dated": "2016-06-02", "filed": "2016-06-09", "volume": None, "page": None, "inst": "2016-0011470", "pages": 2,
     "grantors": ["EXAMPLE FAMILY PARTNERS, LTD."], "grantees": ["DEMO OPERATING LLC"],
     "legal": {"Sec": "13", "Block": "41 T1S", "Survey": "T&P RR CO", "Abst": "334"},
     "body": [
         "ROAD AND SURFACE USE EASEMENT",
         "EXAMPLE FAMILY PARTNERS, LTD., as Grantor, for good and valuable consideration, grants unto DEMO OPERATING LLC, as Grantee, a non-exclusive easement forty (40) feet in width for an access road, and for pads and tank batteries as located on the attached plat, across the following described land:",
         LEGAL + ".",
         "This easement terminates when all wells served by it are plugged and abandoned.",
         "EXECUTED this 2nd day of June, 2016.",
         "EXAMPLE FAMILY PARTNERS, LTD.\nBy: ______________________  General Partner",
     ]},
    {"id": "S14", "type": "Plat", "dated": "1986-10-14", "filed": "1986-10-20", "volume": "880", "page": "15", "inst": None, "pages": 1,
     "grantors": ["SAMPLE COUNTY ROAD DEPT."], "grantees": [],
     "legal": {"Survey": "T&P RR CO", "Abst": "334"}, "index_only": True, "body": []},
]
