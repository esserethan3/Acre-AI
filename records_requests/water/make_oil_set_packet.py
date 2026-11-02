"""The oil set's send packet and reply log, written from the letters under records_requests/water/districts/ (round 5,
step 45), so the packet cannot drift from the letters. The contacts are what each district's own website published when
read on 2026-10-31: the office's address, phone and general e-mail, never an officer's name or personal address.

    python3 records_requests/water/make_oil_set_packet.py     # → OIL_SET_SEND_PACKET.md and oil_set_reply_log.csv

Run again after a letter changes. It rewrites the reply log too, so run it only before any letter is sent.
"""
import csv, os, re, sys
OUT = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(OUT, "districts")
if os.path.exists(os.path.join(OUT, "oil_set_reply_log.csv")) and "--force" not in sys.argv:
    with open(os.path.join(OUT, "oil_set_reply_log.csv"), newline="", encoding="utf-8") as fh:
        if any(r.get("sent") for r in csv.DictReader(fh)):
            raise SystemExit("a letter in oil_set_reply_log.csv has been sent; the log is not rewritten")
SUBJ_REG = "Public Information Act request: permit register, reported production, and records on frac-supply wells"
SUBJ_FRAC = "Public Information Act request: records on water wells supplying hydraulic fracturing"
# (district, letter stem, subject, the contact the district's own site published when read on 2026-10-31)
SET = [
 ("Santa Rita Underground Water Conservation District", "santa_rita_underground_water_conservation_district_permit_register_request", SUBJ_REG,
  "PO Box 849, Big Lake, TX 76932; (325) 884-2893. No e-mail address is published: the Contact Us form (http://www.santaritauwcd.org/contact-us) takes a message with an attachment, or send by mail."),
 ("Glasscock Groundwater Conservation District", "glasscock_groundwater_conservation_district_permit_register_request", SUBJ_REG,
  "132 N. Main, Garden City, TX; (432) 354-2430. The site's e-mail address is shown behind an obfuscated link and the home page mentions a new one, so open http://www.glasscock-groundwater.org/contact in a browser for it."),
 ("Mesa Underground Water Conservation District", "mesa_underground_water_conservation_district_permit_register_request", SUBJ_REG,
  "PO Box 497 (212 N Ave G), Lamesa, TX 79331; 806-872-9205; info@mesauwcd.org; the home page carries a Public Information Act notice with the District's own request form (a PDF in the page): check it for a designated request address."),
 ("Wintergarden Groundwater Conservation District", "wintergarden_groundwater_conservation_district_oilfield_water_question", SUBJ_FRAC,
  "P.O. Box 1433 (2881 Hwy. 277 West), Carrizo Springs, TX 78834; 830-876-3801; wgcd@wgcd.net; contact page https://wgcd.net/contact-us/."),
 ("Middle Pecos Groundwater Conservation District", "middle_pecos_groundwater_conservation_district_oilfield_water_question", SUBJ_FRAC,
  "PO Box 1644 (405 North Spring Drive), Fort Stockton, TX 79735; (432) 336-0698; mpgcd@mpgcd.org; contact page https://www.middlepecosgcd.org/contact-us/."),
 ("Evergreen Underground Water Conservation District", "evergreen_underground_water_conservation_district_oilfield_water_question", SUBJ_FRAC,
  "110 Wyoming Boulevard, Pleasanton, TX 78064; 830-569-4186; info@evergreenuwcd.org; contact page https://evergreenuwcd.org/contact/."),
 ("Irion County Water Conservation District", "irion_county_water_conservation_district_oilfield_water_question", SUBJ_FRAC,
  "P.O. Box 10, Mertzon, TX 76941; 325-835-2015. No general e-mail address is published (the contact page gives a staff member's). The District has its own open records request form: http://www.irionwcd.org/storage/UserFileFolder/Irion_Open_Records_Request_Form.pdf."),
 ("Pecan Valley Groundwater Conservation District", "pecan_valley_groundwater_conservation_district_permit_register_request",
  "Public Information Act request: permitted volumes, reported production, and records on frac-supply wells",
  "Not read: https://www.pvgcd.org/ served a \"request is being verified\" page to this reader on 2026-10-31. Open it in a browser, or use the TWDB and TCEQ entries below."),
 ("Duval County Groundwater Conservation District", "duval_county_groundwater_conservation_district_permit_register_request",
  "Public Information Act request: permitted volumes, reported production, and the District's rules as adopted",
  "Not read: http://www.duvalgcd.com/ answered 503 (temporarily unavailable) on 2026-10-31, over http and https. Try it again, or use the TWDB and TCEQ entries below."),
]
NAME, ADDR = "Ethan Esser", "[the e-mail address you send from]"
out = ["# The oil set: send packet (round 5, step 45)", "",
       "**Nothing here has been sent.** Ethan sends each letter from his own e-mail; Claude Code sends nothing. Prepared",
       "2026-10-31 from the letters under `districts/` and the checklist in `DISPATCH_MANIFEST.md`.", "",
       "**Checked on 2026-10-31, before this packet:** Ethan's Gmail holds no thread with any of the nine districts, by",
       "their web domains, by name beside \"groundwater\", \"water conservation district\" or \"public information\", or as a",
       "Public Information Act thread about groundwater in the last 60 days. The threads the names turn up are the county",
       "clerks' deed-records campaign (the Duval County Clerk, and Irion County's bulk request), a different office. So",
       "none of the nine has been written to, and none would be asked twice.", "",
       "**For each letter:**",
       "1. Confirm the recipient from the district's own site (below), its TWDB directory entry and TCEQ's contact list. If",
       "   the district posts one mailing address and one e-mail address for requests, send to those: Gov't Code",
       "   § 552.234 makes a request valid only there. This packet keeps the district's published office contact, never an",
       "   officer's name or personal address.",
       "2. Put the address you send from on the last line of the letter, where it says `" + ADDR + "`.",
       "3. Send it with the subject given, as the body of an e-mail or as an attached letter.",
       "4. Tell Claude Code the date sent. It goes in `oil_set_reply_log.csv` and `data/water/district_request_queue.json`,",
       "   and `python3 records_requests/water/pia_due.py --log` sets the reply date: ten business days later.", "",
       "**When a district answers:** a charge estimate comes back to Ethan, and none is accepted without him. A reply is",
       "logged in `oil_set_reply_log.csv`, apart from rule text; records are read by hand into the district's `oilfield:`",
       "block with the record and its date, and a statement that none exists is kept as the district's, dated. The other",
       "24 frac questions are readied the same way on or after 2026-11-20, if these first replies raise no problem.", ""]
log = []
for i, (name, stem, subj, contact) in enumerate(SET, 1):
    txt = open(os.path.join(D, stem + ".txt"), encoding="utf-8").read()
    head = txt.split("--- PREPARED FOR THIS DISTRICT", 1)[0]
    routes = re.search(r"its TWDB directory entry \((\S+)\) and TCEQ's GCD contact list\s*\((\S+)\)", head)
    body = txt.split("\n-----------------------------------------------------------\n", 1)[1].split("\n---\n", 1)[1].strip("\n")
    assert body.startswith("To the Public Information Officer:") and body.count("{REQUESTER NAME}") == 1, stem
    body = body.replace("{REQUESTER NAME}", NAME).replace("{REQUESTER E-MAIL OR ADDRESS}", ADDR)
    assert "{" not in body, stem
    out += [f"## {i}. {name}", "",
            f"- *Contact, as the District's site published it on 2026-10-31:* {contact}",
            f"- *Also:* TWDB's directory entry, {routes.group(1)}, and TCEQ's GCD contact list, {routes.group(2)}.",
            f"- *Letter file:* `districts/{stem}.txt`.",
            f"- *Subject:* {subj}", "", "```text", body, "```", ""]
    log.append({"n": i, "district": name, "letter": f"districts/{stem}.txt", "subject": subj, "sent": "", "reply_due": "",
                "reply_received": "", "reply_kind": "", "fee_quoted": "", "notes": ""})
open(os.path.join(OUT, "OIL_SET_SEND_PACKET.md"), "w", encoding="utf-8").write("\n".join(out))
with open(os.path.join(OUT, "oil_set_reply_log.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(log[0]))
    w.writeheader()
    w.writerows(log)
print(len(SET), "letters;", sum(len(x) for x in out), "characters")
