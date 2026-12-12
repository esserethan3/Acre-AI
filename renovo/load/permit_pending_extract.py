"""RRC "Drilling Permits Pending Approval" (twice daily) -> COPY file for psql (schema/038).

    python load/permit_pending_extract.py [zip]

The zip holds dp_*_pending_<timestamp>.txt files: '}'-delimited, quoted, with long rows
wrapped onto several lines. Joins the permit application, its wellbore (lat/long or Texas
State Plane NAD83 ft), the lat/long table and the primary permitted field.
Writes db/schema/_permit_load/permit_pending.tsv.
"""
import glob, os, re, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("PENDING_OUT") or os.path.join(os.path.dirname(HERE), "schema", "_permit_load")


def rows(z, prefix):
    names = sorted(n for n in z.namelist() if os.path.basename(n).startswith(prefix))
    if not names:
        return [], None
    n = names[-1]
    t = z.read(n).decode("latin-1").replace("\r", "")
    m = re.search(r'\n\s*"', t)          # the header has no quotes; the first data row starts with one
    i = m.start() if m else len(t)
    head, body = t[:i].replace("\n", ""), re.sub(r"(?<!\})\n", "", t[i + 1:])
    h = [x.strip() for x in head.split("}")]
    out = []
    for line in body.split("\n"):
        if line.strip():
            out.append(dict(zip(h, [x.strip().strip('"').strip() for x in line.split("}")])))
    return out, re.search(r"(\d{14})", n).group(1)


def tv(v):
    v = (v or "").replace("\t", " ").strip()
    return v if v else r"\N"


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    zp = args[0] if args else None
    if not zp:
        cands = []
        for d in (os.path.join(os.path.expanduser("~"), "Downloads"), os.path.join(os.path.expanduser("~"), "mnt", "Downloads")):
            for f in glob.glob(os.path.join(d, "*.zip")):
                try:
                    if any(os.path.basename(n).startswith("dp_drilling_permit_pending") for n in zipfile.ZipFile(f).namelist()):
                        cands.append(f)
                except zipfile.BadZipFile:
                    pass
        zp = sorted(cands, key=os.path.getmtime)[-1]
    z = zipfile.ZipFile(zp)
    dp, snap = rows(z, "dp_drilling_permit_pending")
    wb = {w["UNIVERSAL_DOC_NO"]: w for w in rows(z, "dp_wellbore_pending")[0]}
    ll = {}
    for r in rows(z, "dp_latlongs_pending")[0]:
        ll[(r["API_SEQUENCE_NUMBER"], r["LOCATION_TYPE"])] = (r["LATITUDE"], r["LONGITUDE"])
    pf = {}
    for r in rows(z, "dp_permitted_field_pending")[0]:
        if r.get("PRIMARY_FIELD_FLAG") == "Y" or r["UNIVERSAL_DOC_NO"] not in pf:
            pf[r["UNIVERSAL_DOC_NO"]] = r
    os.makedirs(OUT, exist_ok=True)
    n = 0
    with open(os.path.join(OUT, "permit_pending.tsv"), "w", encoding="utf8", newline="\n") as o:
        for d in dp:
            doc = d["UNIVERSAL_DOC_NO"]; w = wb.get(doc, {}); f = pf.get(doc, {})
            api = re.sub(r"\D", "", w.get("API_SEQUENCE_NUMBER", ""))
            slat, slon = ll.get((api, "SURFACE"), (w.get("LAT_DEGREES") or "", w.get("LONG_DEGREES") or ""))
            blat, blon = ll.get((api, "BOTTOM"), ("", ""))
            o.write("\t".join(tv(x) for x in [
                doc, d.get("STATUS_NUMBER"), d.get("DEFAULT_LEASE_NAME"), d.get("DEFAULT_WELL_NUMBER"),
                d.get("OPERATOR_NAME"), d.get("OPERATOR_NUMBER"), d.get("DISTRICT"), w.get("COUNTY_CODE"),
                d.get("DEFAULT_HORIZANTAL"), d.get("DEFAULT_DIRECTIONAL"), d.get("TOTAL_DEPTH"), d.get("FILING_PURPOSE_CODE"),
                d.get("SUBMIT_DATE"), d.get("EXPEDITE_FLAG"), api if len(api) == 8 else "",
                slat, slon, w.get("STATE_PLANE_ZONE_CODE"), w.get("STATE_PLANE_X"), w.get("STATE_PLANE_Y"), blat, blon,
                w.get("NEAREST_TOWN"), w.get("NEAREST_TOWN_DISTANCE"), w.get("DIRECTIONS"),
                f.get("REPORTED_LEASE_NAME"), f.get("FIELD_ID"), f.get("TOTAL_ACRES"), f.get("WELL_COUNT"),
                w.get("STACKED_LATERAL_FLAG"), w.get("ALLOCATION_FLAG"), w.get("PSA_FLAG"), snap]) + "\n")
            n += 1
    print("%d pending applications, snapshot %s, from %s" % (n, snap, os.path.basename(zp)))


if __name__ == "__main__":
    main()
