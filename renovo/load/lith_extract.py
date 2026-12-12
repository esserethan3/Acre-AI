"""TWDB lithology and water-bearing strata -> COPY files for psql (schema/037).

    python load/lith_extract.py

Reads SDRDownload.zip (WellLithology, WellStrata) and GWDBDownload.zip (WellLithology)
from ~/Downloads and writes db/schema/_water_load/{sdr_lith,sdr_strata,gwdb_lith}.tsv.
"""
import io, os, sys, glob, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "schema", "_water_load")


def find(pattern):
    for d in (os.path.join(os.path.expanduser("~"), "Downloads"), os.path.join(os.path.expanduser("~"), "mnt", "Downloads")):
        c = sorted(glob.glob(os.path.join(d, pattern)), key=os.path.getmtime)
        if c:
            return c[-1]
    sys.exit("not found: " + pattern)


def clean(v):
    v = (v or "").replace("\\", "/").replace("\t", " ").strip()
    return v if v else r"\N"


def num(v):
    try:
        float(v); return v.strip()
    except (TypeError, ValueError):
        return r"\N"


def lines(z, name):
    with z.open(name) as fh:
        t = io.TextIOWrapper(fh, encoding="latin-1", newline="")
        t.readline()
        for line in t:
            yield line.rstrip("\r\n").split("|")


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    sdr = zipfile.ZipFile(find("SDRDownload.zip"))
    n = 0
    with open(os.path.join(OUT, "sdr_lith.tsv"), "w", encoding="utf8", newline="\n") as o:
        for f in lines(sdr, "SDRDownload/WellLithology.txt"):
            if len(f) < 5 or not f[0].strip().isdigit():
                continue
            o.write("%s\t%s\t%s\t%s\n" % (f[0].strip(), num(f[2]), num(f[3]), clean("|".join(f[4:]))[:300])); n += 1
    print("sdr_lith", n, round(time.time() - t0)); n = 0
    with open(os.path.join(OUT, "sdr_strata.tsv"), "w", encoding="utf8", newline="\n") as o:
        for f in lines(sdr, "SDRDownload/WellStrata.txt"):
            if len(f) < 5 or not f[0].strip().isdigit():
                continue
            o.write("%s\t%s\t%s\t%s\n" % (f[0].strip(), num(f[2]), num(f[3]), clean("|".join(f[4:]))[:120])); n += 1
    print("sdr_strata", n, round(time.time() - t0)); n = 0
    g = zipfile.ZipFile(find("GWDBDownload.zip"))
    with open(os.path.join(OUT, "gwdb_lith.tsv"), "w", encoding="utf8", newline="\n") as o:
        for f in lines(g, "GWDBDownload/WellLithology.txt"):
            if len(f) < 6:
                continue
            o.write("%s\t%s\t%s\t%s\t%s\n" % (f[0].strip(), clean(f[2])[:80], num(f[3]), num(f[4]), clean(f[5])[:300])); n += 1
    print("gwdb_lith", n, round(time.time() - t0))


if __name__ == "__main__":
    main()
