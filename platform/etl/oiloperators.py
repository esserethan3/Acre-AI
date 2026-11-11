"""RRC's operators by organization (P-5) number, read at render time from data/oil/operators.json.gz
(build_oil_operators.py).

    import oiloperators
    oiloperators.get("123456")              # the number's P-5 record in RRC's codes and words, and what it reported
    oiloperators.of_entity("O-10-012345")   # the entity's operators, oldest first, each with its record

WHAT IT GUARDS. A code's words are RRC's, from the store's meta, and a code no RRC document read defines comes back as
the code it is with its meaning None: never a guess. An operator of record that filed no month in the twelve has
`months_filed` 0 and `latest` None, which is not a report of zero production. The record is RRC's on the dump's date
(`as_of`), and a status changes.

WHAT IT IS NOT. A finding about any operator, its means or its conduct. An operator here is a number: no name is in
the store, and nothing says who is behind one.
"""
from __future__ import annotations

import functools
import gzip
import json
import os
from typing import Any

import oilproduction

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PATH = os.path.join(ROOT, "data", "oil", "operators.json.gz")
META = os.path.join(ROOT, "data", "oil", "operators.meta.json")


@functools.lru_cache(maxsize=1)
def meta() -> dict:
    return json.load(open(META, encoding="utf-8")) if os.path.exists(META) else {}


@functools.lru_cache(maxsize=1)
def _ops() -> dict:
    if not os.path.exists(PATH):
        return {}
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        return json.load(fh)["operators"]


def reload() -> None:
    for f in (meta, _ops):
        f.cache_clear()


def means(kind: str, code: str | None) -> str | None:
    """RRC's words for a code of a kind (p5_status, tax_certificate, sb639, financial_assurance_option), from the
    store's meta; None where no RRC document read defines it."""
    if code is None:
        return None
    return (((meta().get("codes") or {}).get(kind) or {}).get("values") or {}).get(code)


def get(no: str) -> dict[str, Any] | None:
    """The operator number's record: {"number", "as_of" (the dump's listed date), "p5": its P-5 standing in RRC's codes
    with RRC's words beside each where a document defines them, or None for a number the operator table lacks,
    "reported": what it reported in the store's twelve months (`window`), or None for a number of record on nothing in
    them}. None for a number the store does not hold."""
    v = _ops().get(str(no).strip().zfill(6))
    if v is None:
        return None
    out: dict[str, Any] = {"number": str(no).strip().zfill(6), "as_of": meta().get("published"), "p5": None,
                           "reported": None}
    if v.get("p5"):
        st, filed, tax, sb, fa = v["p5"]
        out["p5"] = {"status": st, "status_means": means("p5_status", st), "last_filed": filed,
                     "tax_certificate": tax, "tax_certificate_means": means("tax_certificate", tax),
                     "sb639": sb, "sb639_means": means("sb639", sb),
                     "financial_assurance_option": fa,
                     "financial_assurance_means": means("financial_assurance_option", fa)}
    if v.get("reported"):
        r = v["reported"]
        out["reported"] = {"oil_leases": r["oil_leases"], "gas_wells": r["gas_wells"], "counties": r["counties"],
                           "oil": r["last12"][0], "gas": r["last12"][1], "cnd": r["last12"][2], "csg": r["last12"][3],
                           "months_filed": r["months_filed"], "latest": r["latest"],
                           "from": (meta().get("window") or {}).get("from"), "to": (meta().get("window") or {}).get("to")}
    return out


def of_entity(key: str) -> list[dict[str, Any]]:
    """The entity's operators, oldest first: [{"from": the month it took over, "operator": its record (`get`), or
    {"number"} alone for a number the store does not hold}]."""
    out = []
    for month, no in oilproduction.operators(key):
        out.append({"from": month, "operator": get(no) or {"number": no}})
    return out
