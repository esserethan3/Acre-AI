"""Index Book finding aid: page-level letter-group tags for handwritten index books.

Nothing here reads handwriting. Each page of a grantor/grantee index book was
tagged (by eye, from reading sheets of page strips) with the letter group its
surnames share. The tags live as CSV in clerk/counties/<county>/index_reads/:

    book,pdf_page,kind,printed_page,prefix,first_name,last_name,corp,view,note
    10 D,333,index,,Pa,Parker,Parley,,,

`book` is a key of `index_books` in the county YAML, which names the PDF, its
views and years. Books holding one view were tagged every other page; the page
between two tagged pages takes their groups (inferred=true). A tagger's page
labels are not trusted: rows are renumbered by position, since every sheet
holds consecutive pages at a fixed step.
"""
import csv, os, re, subprocess

NAME = "index_book_reads"


def _prefixes(s):
    out = []
    for p in (s or "").split("|"):
        p = re.sub(r"[^A-Za-z']", "", p)
        if p:
            p = p[0].upper() + p[1:].lower()
            if p not in out:
                out.append(p)
    return out or None


def _pages(path):
    try:
        out = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=60).stdout
        m = re.search(r"^Pages:\s+(\d+)", out, re.M)
        return int(m.group(1)) if m else None
    except (OSError, subprocess.SubprocessError):
        return None


def extract(path, ctx, emit):
    cfg = ctx["cfg"]
    books = cfg.get("index_books") or {}
    by_book = {}
    for r in csv.DictReader(open(path, encoding="utf8")):
        by_book.setdefault((r.get("book") or "").strip(), []).append(r)
    stats = dict(rows=0, inferred=0, unknown_book=0, examples=[])
    for label, rows in by_book.items():
        spec = books.get(label)
        if not spec:
            stats["unknown_book"] += len(rows)
            stats["examples"].append("no index_books entry for %r" % label)
            continue
        views = spec.get("views", "D")
        y0, y1 = (spec.get("years") or [None, None])[:2]
        npages = spec.get("pages") or _pages(os.path.join(cfg["root"], spec["file"]))
        emit(dict(kind="idx_book", book=str(spec.get("book", label.split()[0])), views=views,
                  year_from=y0, year_to=y1, rel_path=spec["file"], pages=npages,
                  # the printed (Cott) books of one view keep firms on their own pages
                  separate_firms=bool(spec.get("separate_firms", views in ("D", "R")))))
        # renumber by position: the labels on reading sheets are small and a 5
        # is easily taken for a 6; the sheets themselves are strictly in order
        labels = [int(r["pdf_page"]) for r in rows if str(r.get("pdf_page", "")).isdigit()]
        lo, hi, n = min(labels), max(labels), len(rows)
        step = max(1, round((hi - lo) / (n - 1))) if n > 1 else 1
        if lo + step * (n - 1) not in (hi, hi - 1, hi + 1):
            stats["examples"].append("%s: %d rows do not fill %d-%d at step %d; labels kept" % (label, n, lo, hi, step))
            pages = labels
        else:
            pages = [lo + step * i for i in range(n)]
        got = {}
        for pg, r in zip(pages, rows):
            view = (r.get("view") or "").strip().upper()[:1] or None
            if views in ("D", "R"):
                view = views
            got[pg] = dict(kind=(r.get("kind") or "index").strip().lower() or "index", view=view,
                           printed_page=(r.get("printed_page") or "").strip() or None,
                           prefix=_prefixes(r.get("prefix")),
                           first_name=None if spec.get("names") is False else ((r.get("first_name") or "").strip() or None),
                           last_name=None if spec.get("names") is False else ((r.get("last_name") or "").strip() or None),
                           corp=(r.get("corp") or "").strip().lower() in ("y", "yes", "true", "1"),
                           inferred=False, note=(r.get("note") or "").strip() or None)
        # books with both views: a page whose neighbours share a view is the other one
        if views == "DR":
            for pg, g in got.items():
                if not g["view"]:
                    a, b = got.get(pg - 1, {}).get("view"), got.get(pg + 1, {}).get("view")
                    if a and a == b:
                        g["view"] = "R" if a == "D" else "D"
        # fill the pages between tagged ones
        # only a gap of one page between two tagged pages, or the book's last
        # page after a tagged one; never chain from a filled page
        tagged = dict(got)
        last = npages or max(tagged)
        for pg in range(1, last + 1):
            if pg in tagged:
                continue
            a, b = tagged.get(pg - 1), tagged.get(pg + 1)
            if not (a and b) and not (a and pg == last):
                continue
            src = [x for x in (a, b) if x]
            pre = []
            for x in src:
                for p in x["prefix"] or []:
                    if p not in pre:
                        pre.append(p)
            kinds = [x["kind"] for x in src]
            got[pg] = dict(kind="index" if "index" in kinds else kinds[0],
                           view=views if views in ("D", "R") else None,
                           printed_page=None, prefix=pre or None, first_name=None, last_name=None,
                           corp=all(x["corp"] for x in src), inferred=True, note=None)
            stats["inferred"] += 1
        for pg in sorted(got):
            g = got[pg]
            emit(dict(kind="idx_page", rel_path=spec["file"], pdf_page=pg, page_kind=g["kind"],
                      view=g["view"], printed_page=g["printed_page"], prefix=g["prefix"],
                      first_name=g["first_name"], last_name=g["last_name"], corp=g["corp"],
                      inferred=g["inferred"], method="visual", note=g["note"]))
            stats["rows"] += 1
    return stats
