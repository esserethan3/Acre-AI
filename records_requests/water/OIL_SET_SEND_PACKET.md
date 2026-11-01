# The oil set: send packet (round 5, step 45)

**Sent on 2026-10-31.** At Ethan's instruction that day, Claude Code e-mailed all nine from his Gmail
(esserethan3@gmail.com). The texts sent are in `sent/2026-10-31/`, with each recipient, where its address came from and the
Gmail id: they are the letters below, with the sign-off filled in, and asking for the records themselves as e-mail
attachments rather than a link. Replies are due 2026-11-17 (`oil_set_reply_log.csv`). Santa Rita's and Pecan Valley's went
to the address in TCEQ's GCD contact list (Santa Rita's site publishes no e-mail; Pecan Valley's site served a
verification page, not worked around). Irion's went to the address its own request form names, Glasscock's to the new
address its home page gives, and Duval's to the addresses its site, readable again, lists. What follows is the packet as
prepared on 2026-10-31.

**Checked on 2026-10-31, before this packet:** Ethan's Gmail holds no thread with any of the nine districts, by
their web domains, by name beside "groundwater", "water conservation district" or "public information", or as a
Public Information Act thread about groundwater in the last 60 days. The threads the names turn up are the county
clerks' deed-records campaign (the Duval County Clerk, and Irion County's bulk request), a different office. So
none of the nine has been written to, and none would be asked twice.

**For each letter:**
1. Confirm the recipient from the district's own site (below), its TWDB directory entry and TCEQ's contact list. If
   the district posts one mailing address and one e-mail address for requests, send to those: Gov't Code
   § 552.234 makes a request valid only there. This packet keeps the district's published office contact, never an
   officer's name or personal address.
2. Put the address you send from on the last line of the letter, where it says `[the e-mail address you send from]`.
3. Send it with the subject given, as the body of an e-mail or as an attached letter.
4. Tell Claude Code the date sent. It goes in `oil_set_reply_log.csv` and `data/water/district_request_queue.json`,
   and `python3 records_requests/water/pia_due.py --log` sets the reply date: ten business days later.

**When a district answers:** a charge estimate came back to Ethan, and none was accepted without him. Since
2026-11-01, when he said "i dont care what it cost", an acceptance is drafted the same day in the district's thread for
him to send, and any bill goes to him to pay (the status doc, round 6 step 55, "Fees"). A reply is logged in
`oil_set_reply_log.csv`, apart from rule text; records are read by hand into the district's `oilfield:` block with the
record and its date, and a statement that none exists is kept as the district's, dated. The other 24 frac questions
were to be readied the same way on or after 2026-11-20; at Ethan's word they went on the evening of 2026-10-31
(`frac24_reply_log.csv`).

## 1. Santa Rita Underground Water Conservation District

- *Contact, as the District's site published it on 2026-10-31:* PO Box 849, Big Lake, TX 76932; (325) 884-2893. No e-mail address is published: the Contact Us form (http://www.santaritauwcd.org/contact-us) takes a message with an attachment, or send by mail.
- *Also:* TWDB's directory entry, https://www.twdb.texas.gov/groundwater/conservation_districts/gcdinfo3.asp, and TCEQ's GCD contact list, https://www.tceq.texas.gov/downloads/groundwater/gcd/gcd-contact-list.pdf#page=13.
- *Letter file:* `districts/santa_rita_underground_water_conservation_district_permit_register_request.txt`.
- *Subject:* Public Information Act request: permit register, reported production, and records on frac-supply wells

```text
To the Public Information Officer:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting copies of three existing records the District keeps in the course
of administering Chapter 36 of the Water Code, in their existing native
electronic format — a database export, CSV, XLSX or delimited text, whatever
the District's system already produces:

  1. THE PERMIT REGISTER: the District's current list of operating, production,
     historic-use and transport permits, with, for each permit, the use class,
     the county, the aquifer or formation, the permitted annual volume and its
     unit, the permit status, and the term or expiration date, where the
     District maintains those fields.

  2. REPORTED PRODUCTION: the annual production the District's permittees have
     reported under its metering and reporting rules, for the most recent five
     reporting years, at whatever level the District already summarises it —
     by permit, by use class, by aquifer or for the District as a whole — with
     the unit and the reporting year.

  3. WATER FOR HYDRAULIC FRACTURING: the District's existing records that
     govern a water well supplying water for the hydraulic fracturing of an oil
     or gas well: any rule, board order or resolution, written policy or
     guidance, notice, or permit or registration form that applies to such a
     well, including any such record that applies, or declines to apply, the
     exemption in Water Code § 36.117(b)(2) for a well supplying a rig drilling
     an oil or gas well. The District's rules (Santa Rita UWCD Rules, amended
     November 28, 2023, read by hand 2026-10-29) were read and no provision on
     such a well was found; if no such record exists, saying so is a complete
     answer.

I am requesting EXISTING RECORDS. I am not asking the District to create a new
report, perform analysis, or answer questions about the data. If any of these
records is kept only on paper, a scan is sufficient. If the District already
publishes any of these records on its website, a link is a complete response
and no copy is needed.

The purpose is to state, for land in the District, how much groundwater is
already permitted from the aquifer under it and how much was actually
produced — two different figures, kept apart. Individual permit holders are
not the object of the request: the records will be reduced to counts, sums
and a size distribution by use, county and aquifer, and no holder's name,
permit number or individual volume will be published.

Before any work is done, please provide an ITEMISED ESTIMATE OF CHARGES under
§ 552.2615 if the charge will exceed $40, and confirm the format the District
can supply. I would prefer to receive the records by e-mail or a download link.
If any portion is withheld, please identify the portion and the exception
relied on, as § 552.301 requires.

Thank you for your time.

Ethan Esser
[the e-mail address you send from]
```

## 2. Glasscock Groundwater Conservation District

- *Contact, as the District's site published it on 2026-10-31:* 132 N. Main, Garden City, TX; (432) 354-2430. The site's e-mail address is shown behind an obfuscated link and the home page mentions a new one, so open http://www.glasscock-groundwater.org/contact in a browser for it.
- *Also:* TWDB's directory entry, https://www.twdb.texas.gov/groundwater/conservation_districts/gcdinfo1.asp, and TCEQ's GCD contact list, https://www.tceq.texas.gov/downloads/groundwater/gcd/gcd-contact-list.pdf#page=5.
- *Letter file:* `districts/glasscock_groundwater_conservation_district_permit_register_request.txt`.
- *Subject:* Public Information Act request: permit register, reported production, and records on frac-supply wells

```text
To the Public Information Officer:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting copies of three existing records the District keeps in the course
of administering Chapter 36 of the Water Code, in their existing native
electronic format — a database export, CSV, XLSX or delimited text, whatever
the District's system already produces:

  1. THE PERMIT REGISTER: the District's current list of operating, production,
     historic-use and transport permits, with, for each permit, the use class,
     the county, the aquifer or formation, the permitted annual volume and its
     unit, the permit status, and the term or expiration date, where the
     District maintains those fields.

  2. REPORTED PRODUCTION: the annual production the District's permittees have
     reported under its metering and reporting rules, for the most recent five
     reporting years, at whatever level the District already summarises it —
     by permit, by use class, by aquifer or for the District as a whole — with
     the unit and the reporting year.

  3. WATER FOR HYDRAULIC FRACTURING: the District's existing records that
     govern a water well supplying water for the hydraulic fracturing of an oil
     or gas well: any rule, board order or resolution, written policy or
     guidance, notice, or permit or registration form that applies to such a
     well, including any such record that applies, or declines to apply, the
     exemption in Water Code § 36.117(b)(2) for a well supplying a rig drilling
     an oil or gas well. The District's rules (Rules and By-Laws of the
     Glasscock GCD, amended and adopted November 21, 2023, read by hand
     2026-10-29) were read and no provision on such a well was found; if no
     such record exists, saying so is a complete answer.

I am requesting EXISTING RECORDS. I am not asking the District to create a new
report, perform analysis, or answer questions about the data. If any of these
records is kept only on paper, a scan is sufficient. If the District already
publishes any of these records on its website, a link is a complete response
and no copy is needed.

The purpose is to state, for land in the District, how much groundwater is
already permitted from the aquifer under it and how much was actually
produced — two different figures, kept apart. Individual permit holders are
not the object of the request: the records will be reduced to counts, sums
and a size distribution by use, county and aquifer, and no holder's name,
permit number or individual volume will be published.

Before any work is done, please provide an ITEMISED ESTIMATE OF CHARGES under
§ 552.2615 if the charge will exceed $40, and confirm the format the District
can supply. I would prefer to receive the records by e-mail or a download link.
If any portion is withheld, please identify the portion and the exception
relied on, as § 552.301 requires.

Thank you for your time.

Ethan Esser
[the e-mail address you send from]
```

## 3. Mesa Underground Water Conservation District

- *Contact, as the District's site published it on 2026-10-31:* PO Box 497 (212 N Ave G), Lamesa, TX 79331; 806-872-9205; info@mesauwcd.org; the home page carries a Public Information Act notice with the District's own request form (a PDF in the page): check it for a designated request address.
- *Also:* TWDB's directory entry, https://www.twdb.texas.gov/groundwater/conservation_districts/gcdinfo2.asp, and TCEQ's GCD contact list, https://www.tceq.texas.gov/downloads/groundwater/gcd/gcd-contact-list.pdf#page=9.
- *Letter file:* `districts/mesa_underground_water_conservation_district_permit_register_request.txt`.
- *Subject:* Public Information Act request: permit register, reported production, and records on frac-supply wells

```text
To the Public Information Officer:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting copies of three existing records the District keeps in the course
of administering Chapter 36 of the Water Code, in their existing native
electronic format — a database export, CSV, XLSX or delimited text, whatever
the District's system already produces:

  1. THE PERMIT REGISTER: the District's current list of operating, production,
     historic-use and transport permits, with, for each permit, the use class,
     the county, the aquifer or formation, the permitted annual volume and its
     unit, the permit status, and the term or expiration date, where the
     District maintains those fields.

  2. REPORTED PRODUCTION: the annual production the District's permittees have
     reported under its metering and reporting rules, for the most recent five
     reporting years, at whatever level the District already summarises it —
     by permit, by use class, by aquifer or for the District as a whole — with
     the unit and the reporting year.

  3. WATER FOR HYDRAULIC FRACTURING: the District's existing records that
     govern a water well supplying water for the hydraulic fracturing of an oil
     or gas well: any rule, board order or resolution, written policy or
     guidance, notice, or permit or registration form that applies to such a
     well, including any such record that applies, or declines to apply, the
     exemption in Water Code § 36.117(b)(2) for a well supplying a rig drilling
     an oil or gas well. The District's rules (Rules of Mesa UWCD, effective
     December 17, 2014, amended and republished November 29, 2023, read by hand
     2026-10-29) were read and no provision on such a well was found; if no
     such record exists, saying so is a complete answer.

I am requesting EXISTING RECORDS. I am not asking the District to create a new
report, perform analysis, or answer questions about the data. If any of these
records is kept only on paper, a scan is sufficient. If the District already
publishes any of these records on its website, a link is a complete response
and no copy is needed.

The purpose is to state, for land in the District, how much groundwater is
already permitted from the aquifer under it and how much was actually
produced — two different figures, kept apart. Individual permit holders are
not the object of the request: the records will be reduced to counts, sums
and a size distribution by use, county and aquifer, and no holder's name,
permit number or individual volume will be published.

Before any work is done, please provide an ITEMISED ESTIMATE OF CHARGES under
§ 552.2615 if the charge will exceed $40, and confirm the format the District
can supply. I would prefer to receive the records by e-mail or a download link.
If any portion is withheld, please identify the portion and the exception
relied on, as § 552.301 requires.

Thank you for your time.

Ethan Esser
[the e-mail address you send from]
```

## 4. Wintergarden Groundwater Conservation District

- *Contact, as the District's site published it on 2026-10-31:* P.O. Box 1433 (2881 Hwy. 277 West), Carrizo Springs, TX 78834; 830-876-3801; wgcd@wgcd.net; contact page https://wgcd.net/contact-us/.
- *Also:* TWDB's directory entry, https://www.twdb.texas.gov/groundwater/conservation_districts/gcdinfo3.asp, and TCEQ's GCD contact list, https://www.tceq.texas.gov/downloads/groundwater/gcd/gcd-contact-list.pdf#page=15.
- *Letter file:* `districts/wintergarden_groundwater_conservation_district_oilfield_water_question.txt`.
- *Subject:* Public Information Act request: records on water wells supplying hydraulic fracturing

```text
To the Public Information Officer:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting copies of the District's existing records that govern a water
well supplying water for the hydraulic fracturing of an oil or gas well: any
rule, board order or resolution, written policy or guidance, notice, or permit
or registration form that applies to such a well, including any such record
that applies, or declines to apply, the exemption in Water Code § 36.117(b)(2)
for a well supplying a rig drilling an oil or gas well.

The District's rules (Wintergarden GCD Official District Rules and Regulations,
adopted May 13, 2026, read by hand 2026-10-29) were read and no provision on
such a well was found in them. I am requesting EXISTING RECORDS. I am not
asking the District to answer a question, create a new document, give an
opinion, or decide any application. If the District has no such record, saying
so is a complete response. If the District already publishes such a record on
its website, a link is a complete response and no copy is needed.

The purpose is to state correctly, for land in the District, what the
District's own records say about water for oil and gas operations. No well,
operator or landowner is the object of the request.

Before any work is done, please provide an ITEMISED ESTIMATE OF CHARGES under
§ 552.2615 if the charge will exceed $40. I would prefer to receive the
records by e-mail or a download link. If any portion is withheld, please
identify the portion and the exception relied on, as § 552.301 requires.

Thank you for your time.

Ethan Esser
[the e-mail address you send from]
```

## 5. Middle Pecos Groundwater Conservation District

- *Contact, as the District's site published it on 2026-10-31:* PO Box 1644 (405 North Spring Drive), Fort Stockton, TX 79735; (432) 336-0698; mpgcd@mpgcd.org; contact page https://www.middlepecosgcd.org/contact-us/.
- *Also:* TWDB's directory entry, https://www.twdb.texas.gov/groundwater/conservation_districts/gcdinfo2.asp, and TCEQ's GCD contact list, https://www.tceq.texas.gov/downloads/groundwater/gcd/gcd-contact-list.pdf#page=9.
- *Letter file:* `districts/middle_pecos_groundwater_conservation_district_oilfield_water_question.txt`.
- *Subject:* Public Information Act request: records on water wells supplying hydraulic fracturing

```text
To the Public Information Officer:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting copies of the District's existing records that govern a water
well supplying water for the hydraulic fracturing of an oil or gas well: any
rule, board order or resolution, written policy or guidance, notice, or permit
or registration form that applies to such a well, including any such record
that applies, or declines to apply, the exemption in Water Code § 36.117(b)(2)
for a well supplying a rig drilling an oil or gas well.

The District's rules (Middle Pecos GCD Rules, effective November 18, 2025, read
by hand 2026-10-29) were read and no provision on such a well was found in
them. I am requesting EXISTING RECORDS. I am not asking the District to answer
a question, create a new document, give an opinion, or decide any application.
If the District has no such record, saying so is a complete response. If the
District already publishes such a record on its website, a link is a complete
response and no copy is needed.

The purpose is to state correctly, for land in the District, what the
District's own records say about water for oil and gas operations. No well,
operator or landowner is the object of the request.

Before any work is done, please provide an ITEMISED ESTIMATE OF CHARGES under
§ 552.2615 if the charge will exceed $40. I would prefer to receive the
records by e-mail or a download link. If any portion is withheld, please
identify the portion and the exception relied on, as § 552.301 requires.

Thank you for your time.

Ethan Esser
[the e-mail address you send from]
```

## 6. Evergreen Underground Water Conservation District

- *Contact, as the District's site published it on 2026-10-31:* 110 Wyoming Boulevard, Pleasanton, TX 78064; 830-569-4186; info@evergreenuwcd.org; contact page https://evergreenuwcd.org/contact/.
- *Also:* TWDB's directory entry, https://www.twdb.texas.gov/groundwater/conservation_districts/gcdinfo1.asp, and TCEQ's GCD contact list, https://www.tceq.texas.gov/downloads/groundwater/gcd/gcd-contact-list.pdf#page=4.
- *Letter file:* `districts/evergreen_underground_water_conservation_district_oilfield_water_question.txt`.
- *Subject:* Public Information Act request: records on water wells supplying hydraulic fracturing

```text
To the Public Information Officer:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting copies of the District's existing records that govern a water
well supplying water for the hydraulic fracturing of an oil or gas well: any
rule, board order or resolution, written policy or guidance, notice, or permit
or registration form that applies to such a well, including any such record
that applies, or declines to apply, the exemption in Water Code § 36.117(b)(2)
for a well supplying a rig drilling an oil or gas well.

The District's rules (Rules of the Evergreen UWCD, last amended by Board action
August 21, 2026, read by hand 2026-10-29) were read and no provision on such a
well was found in them. I am requesting EXISTING RECORDS. I am not asking the
District to answer a question, create a new document, give an opinion, or
decide any application. If the District has no such record, saying so is a
complete response. If the District already publishes such a record on its
website, a link is a complete response and no copy is needed.

The purpose is to state correctly, for land in the District, what the
District's own records say about water for oil and gas operations. No well,
operator or landowner is the object of the request.

Before any work is done, please provide an ITEMISED ESTIMATE OF CHARGES under
§ 552.2615 if the charge will exceed $40. I would prefer to receive the
records by e-mail or a download link. If any portion is withheld, please
identify the portion and the exception relied on, as § 552.301 requires.

Thank you for your time.

Ethan Esser
[the e-mail address you send from]
```

## 7. Irion County Water Conservation District

- *Contact, as the District's site published it on 2026-10-31:* P.O. Box 10, Mertzon, TX 76941; 325-835-2015. No general e-mail address is published (the contact page gives a staff member's). The District has its own open records request form: http://www.irionwcd.org/storage/UserFileFolder/Irion_Open_Records_Request_Form.pdf.
- *Also:* TWDB's directory entry, https://www.twdb.texas.gov/groundwater/conservation_districts/gcdinfo2.asp, and TCEQ's GCD contact list, https://www.tceq.texas.gov/downloads/groundwater/gcd/gcd-contact-list.pdf#page=7.
- *Letter file:* `districts/irion_county_water_conservation_district_oilfield_water_question.txt`.
- *Subject:* Public Information Act request: records on water wells supplying hydraulic fracturing

```text
To the Public Information Officer:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting copies of the District's existing records that govern a water
well supplying water for the hydraulic fracturing of an oil or gas well: any
rule, board order or resolution, written policy or guidance, notice, or permit
or registration form that applies to such a well, including any such record
that applies, or declines to apply, the exemption in Water Code § 36.117(b)(2)
for a well supplying a rig drilling an oil or gas well.

The District's rules (Rules and Regulations of the Irion County WCD, adopted
March 9, 2026, read by hand 2026-10-29) were read and no provision on such a
well was found in them. I am requesting EXISTING RECORDS. I am not asking the
District to answer a question, create a new document, give an opinion, or
decide any application. If the District has no such record, saying so is a
complete response. If the District already publishes such a record on its
website, a link is a complete response and no copy is needed.

The purpose is to state correctly, for land in the District, what the
District's own records say about water for oil and gas operations. No well,
operator or landowner is the object of the request.

Before any work is done, please provide an ITEMISED ESTIMATE OF CHARGES under
§ 552.2615 if the charge will exceed $40. I would prefer to receive the
records by e-mail or a download link. If any portion is withheld, please
identify the portion and the exception relied on, as § 552.301 requires.

Thank you for your time.

Ethan Esser
[the e-mail address you send from]
```

## 8. Pecan Valley Groundwater Conservation District

- *Contact, as the District's site published it on 2026-10-31:* Not read: https://www.pvgcd.org/ served a "request is being verified" page to this reader on 2026-10-31. Open it in a browser, or use the TWDB and TCEQ entries below.
- *Also:* TWDB's directory entry, https://www.twdb.texas.gov/groundwater/conservation_districts/gcdinfo3.asp, and TCEQ's GCD contact list, https://www.tceq.texas.gov/downloads/groundwater/gcd/gcd-contact-list.pdf#page=10.
- *Letter file:* `districts/pecan_valley_groundwater_conservation_district_permit_register_request.txt`.
- *Subject:* Public Information Act request: permitted volumes, reported production, and records on frac-supply wells

```text
To the Public Information Officer:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting copies of three existing records the District keeps in the course
of administering Chapter 36 of the Water Code, in their existing native
electronic format — a database export, CSV, XLSX or delimited text, whatever
the District's system already produces:

  1. THE PERMIT REGISTER: the District's current list of operating, production,
     historic-use and transport permits, with, for each permit, the use class,
     the county, the aquifer or formation, the permitted annual volume and its
     unit, the permit status, and the term or expiration date, where the
     District maintains those fields.

  2. REPORTED PRODUCTION: the annual production the District's permittees have
     reported under its metering and reporting rules, for the most recent five
     reporting years, at whatever level the District already summarises it —
     by permit, by use class, by aquifer or for the District as a whole — with
     the unit and the reporting year.

  3. WATER FOR HYDRAULIC FRACTURING: the District's existing records that
     govern a water well supplying water for the hydraulic fracturing of an oil
     or gas well: any rule, board order or resolution, written policy or
     guidance, notice, or permit or registration form that applies to such a
     well, including any such record that applies, or declines to apply, the
     exemption in Water Code § 36.117(b)(2) for a well supplying a rig drilling
     an oil or gas well. The District's rules (Rules of the Pecan Valley GCD,
     first adopted February 16, 2004, revision adopted and effective November
     21, 2023, read by hand 2026-10-29) were read and no provision on such a
     well was found; if no such record exists, saying so is a complete answer.

WHAT THIS REQUEST DOES NOT COVER. The following is already published by the District and has been read; no copy is needed: the District's well register (4,560 wells, 17 confidential rows counted and not carried) from the public well layer it publishes through its dashboard vendor (loaded by the District's public map page pvgcd.halff.com/Map/Public; the 'All Wells' layer's codes are decoded by the service's own 'Wells by …' and 'For Search' layers). This request is for the remainder: the permit register with permitted annual volume where the District keeps one, and reported production if any is collected — neither is on the public layer.

I am requesting EXISTING RECORDS. I am not asking the District to create a new
report, perform analysis, or answer questions about the data. If any of these
records is kept only on paper, a scan is sufficient. If the District already
publishes any of these records on its website, a link is a complete response
and no copy is needed.

The purpose is to state, for land in the District, how much groundwater is
already permitted from the aquifer under it and how much was actually
produced — two different figures, kept apart. Individual permit holders are
not the object of the request: the records will be reduced to counts, sums
and a size distribution by use, county and aquifer, and no holder's name,
permit number or individual volume will be published.

Before any work is done, please provide an ITEMISED ESTIMATE OF CHARGES under
§ 552.2615 if the charge will exceed $40, and confirm the format the District
can supply. I would prefer to receive the records by e-mail or a download link.
If any portion is withheld, please identify the portion and the exception
relied on, as § 552.301 requires.

Thank you for your time.

Ethan Esser
[the e-mail address you send from]
```

## 9. Duval County Groundwater Conservation District

- *Contact, as the District's site published it on 2026-10-31:* Not read: http://www.duvalgcd.com/ answered 503 (temporarily unavailable) on 2026-10-31, over http and https. Try it again, or use the TWDB and TCEQ entries below.
- *Also:* TWDB's directory entry, https://www.twdb.texas.gov/groundwater/conservation_districts/gcdinfo1.asp, and TCEQ's GCD contact list, https://www.tceq.texas.gov/downloads/groundwater/gcd/gcd-contact-list.pdf#page=4.
- *Letter file:* `districts/duval_county_groundwater_conservation_district_permit_register_request.txt`.
- *Subject:* Public Information Act request: permitted volumes, reported production, and the District's rules as adopted

```text
To the Public Information Officer:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting copies of three existing records the District keeps in the course
of administering Chapter 36 of the Water Code, in their existing native
electronic format — a database export, CSV, XLSX or delimited text, whatever
the District's system already produces:

  1. THE PERMIT REGISTER: the District's current list of operating, production,
     historic-use and transport permits, with, for each permit, the use class,
     the county, the aquifer or formation, the permitted annual volume and its
     unit, the permit status, and the term or expiration date, where the
     District maintains those fields.

  2. REPORTED PRODUCTION: the annual production the District's permittees have
     reported under its metering and reporting rules, for the most recent five
     reporting years, at whatever level the District already summarises it —
     by permit, by use class, by aquifer or for the District as a whole — with
     the unit and the reporting year.

  3. THE DISTRICT'S RULES AS ADOPTED: a complete copy of the District's rules
     as amended by the Board on July 29, 2026, showing the effective date of
     those amendments, or the board order or resolution adopting them that
     states the effective date. The file the District's website posts as its
     2026 rules leaves the effective date blank and ends at printed page 75,
     partway through Rule 11, before the Rules 12 to 14 its own table of
     contents lists.

WHAT THIS REQUEST DOES NOT COVER. The following is already published by the District and has been read; no copy is needed: the District's well register (965 wells) from the public well layer it publishes through its dashboard vendor (loaded by the District's public map page duvalgcd.halff.com/Map/Public, which the District's website links). This request is for the remainder: the permit register with permitted annual volume where the District keeps one, and reported production if any is collected — neither is on the public layer.

I am requesting EXISTING RECORDS. I am not asking the District to create a new
report, perform analysis, or answer questions about the data. If any of these
records is kept only on paper, a scan is sufficient. If the District already
publishes any of these records on its website, a link is a complete response
and no copy is needed.

The purpose is to state, for land in the District, how much groundwater is
already permitted from the aquifer under it and how much was actually
produced — two different figures, kept apart. Individual permit holders are
not the object of the request: the records will be reduced to counts, sums
and a size distribution by use, county and aquifer, and no holder's name,
permit number or individual volume will be published.

Before any work is done, please provide an ITEMISED ESTIMATE OF CHARGES under
§ 552.2615 if the charge will exceed $40, and confirm the format the District
can supply. I would prefer to receive the records by e-mail or a download link.
If any portion is withheld, please identify the portion and the exception
relied on, as § 552.301 requires.

Thank you for your time.

Ethan Esser
[the e-mail address you send from]
```
