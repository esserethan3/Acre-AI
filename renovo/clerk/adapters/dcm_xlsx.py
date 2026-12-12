"""District civil cause index exported to Excel: one row per plaintiff/defendant
pair (FILE NO, PLAINTIFF, DEFENDANT, DATE FILED, SUIT TYPE, DISPOSITION,
VOL-PAGE). The merge step folds rows into one case with party arrays.

Headers are matched by name where possible, falling back to position: Martin's
1980-1994 file labels its date column 'nedy'."""
import openpyxl

NAME = "dcm_xlsx"
COLS = {"file_no": ("FILE NO", "CAUSE #", "CAUSE NO", "CAUSE"),
        "plaintiff": ("PLAINTIFF",), "defendant": ("DEFENDANT",),
        "filed_date": ("DATE FILED", "FILED", "DATE"),
        "suit_type": ("SUIT TYPE", "TYPE"), "disposition": ("DISPOSITION",),
        "minutes_refs": ("VOL-PAGE", "VOL PAGE", "VOL/PAGE")}
POSITION = ["file_no", "plaintiff", "defendant", "filed_date", "suit_type",
            "disposition", "minutes_refs"]


def _clean(v):
    s = " ".join(str(v).split()) if v is not None else ""
    return "" if s in ("None",) else s


def extract(path, ctx, emit):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    stats = dict(rows=0, skipped=0)
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        head = next(rows, None)
        if not head:
            continue
        hu = [str(h or "").strip().upper() for h in head]
        idx = {}
        for pos, k in enumerate(POSITION):
            idx[k] = next((hu.index(n) for n in COLS[k] if n in hu), pos)
        for r in rows:
            g = lambda k: r[idx[k]] if idx[k] < len(r) else None
            fno = _clean(g("file_no"))
            if not fno or fno.upper() in ("FILE NO", "CAUSE #"):
                stats["skipped"] += 1
                continue
            if fno.endswith(".0"):
                fno = fno[:-2]
            d = g("filed_date")
            stats["rows"] += 1
            emit(dict(kind="court", court="DISTRICT", file_no=fno,
                      plaintiff=_clean(g("plaintiff")), defendant=_clean(g("defendant")),
                      filed_date=d.date().isoformat() if hasattr(d, "date") else None,
                      suit_type=_clean(g("suit_type")) or None,
                      disposition=_clean(g("disposition")) or None,
                      minutes_refs=_clean(g("minutes_refs")).rstrip(",") or None))
    return stats
