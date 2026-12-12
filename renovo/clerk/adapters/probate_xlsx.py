"""Probate cause index exported to Excel: CAUSE NO, NAME, TYPE, DATE,
ORDER DATE, VOL-PAGE. Headers are matched by name, so column order can differ
between counties."""
import openpyxl

NAME = "probate_xlsx"
COLS = {"cause_no": ("CAUSE NO", "CAUSE #", "CAUSE", "CASE NO", "FILE NO"),
        "name": ("NAME", "DECEDENT", "ESTATE OF"),
        "case_type": ("TYPE", "CASE TYPE"),
        "filed_date": ("DATE", "DATE FILED", "FILED"),
        "order_date": ("ORDER DATE", "ORDER"),
        "minutes_refs": ("VOL-PAGE", "VOL PAGE", "VOL/PAGE", "MINUTES")}


def _day(v):
    return v.date().isoformat() if hasattr(v, "date") else None


def extract(path, ctx, emit):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    stats = dict(rows=0, skipped=0)
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        head = next(rows, None)
        if not head:
            continue
        hu = [str(h or "").strip().upper() for h in head]
        idx = {k: next((hu.index(n) for n in names if n in hu), None) for k, names in COLS.items()}
        if idx["cause_no"] is None or idx["name"] is None:
            continue
        for r in rows:
            g = lambda k: r[idx[k]] if idx[k] is not None and idx[k] < len(r) else None
            cause, name = g("cause_no"), g("name")
            if cause is None or not str(name or "").strip():
                stats["skipped"] += 1
                continue
            stats["rows"] += 1
            if isinstance(cause, float) and cause.is_integer():
                cause = int(cause)
            emit(dict(kind="probate", cause_no=str(cause).strip(),
                      name=" ".join(str(name).split()), case_type=(str(g("case_type")).strip() if g("case_type") else None),
                      filed_date=_day(g("filed_date")), order_date=_day(g("order_date")),
                      minutes_refs=(str(g("minutes_refs")).strip() if g("minutes_refs") else None)))
    return stats
