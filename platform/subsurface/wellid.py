"""A well's canonical identity, from the API number the Railroad Commission gives it.

An API number is the state (42 for Texas), the county (three digits, the county's FIPS code), the well's own five
digits and, where a record goes further, two digits for a sidetrack or directional bore and two for an event. The
Commission's files carry the eight digits after the state; FracFocus and many reports carry ten, twelve or fourteen,
with or without hyphens. All of them are one well:

    "31743570", "4231743570", "42-317-43570", "42-317-43570-00", "42317435700000"  ->  42-317-43570

The canonical ids are text, stable and readable:

    well      tx:api:4231743570            the well, every bore and event of it
    wellbore  tx:api:4231743570-00         a bore: 00 the original hole, 01.. a sidetrack, where a record says so

A well's operator and its lease are not part of its identity: either can change. Under this work's data rules the
operator, lease and well NAMES are never stored or shown; an operator's Commission number (P-5) and a lease number
may be (docs/subsurface/DATA_RIGHTS.md).
"""

from __future__ import annotations

import re

STATE_TX = "42"


def api10(value) -> str | None:
    """Ten digits, state first, from any common form; None for a value that is not one."""
    if value is None:
        return None
    d = re.sub(r"[^0-9]", "", str(value))
    if len(d) == 8:  # the Commission's county + well digits
        d = STATE_TX + d
    elif len(d) in (12, 14):  # with sidetrack (and event) digits
        d = d[:10]
    if len(d) != 10 or not d.startswith(STATE_TX):
        return None
    return d


def sidetrack(value) -> str:
    """The two sidetrack digits a 12- or 14-digit number carries; 00 (the original hole) otherwise."""
    d = re.sub(r"[^0-9]", "", str(value or ""))
    return d[10:12] if len(d) >= 12 else "00"


def api8(value) -> str | None:
    a = api10(value)
    return a[2:] if a else None


def display(value) -> str | None:
    """42-317-43570."""
    a = api10(value)
    return f"{a[:2]}-{a[2:5]}-{a[5:]}" if a else None


def county_fips(value) -> str | None:
    """The county's five-digit FIPS code (48 and the API's county digits): Texas's API county codes are its FIPS
    county codes."""
    a = api10(value)
    return "48" + a[2:5] if a else None


def well_uid(value) -> str | None:
    a = api10(value)
    return f"tx:api:{a}" if a else None


def wellbore_uid(value, side: str | None = None) -> str | None:
    a = api10(value)
    if not a:
        return None
    st = side if side is not None else sidetrack(value)
    if not re.fullmatch(r"[0-9]{2}", st):
        raise ValueError("a sidetrack is two digits")
    return f"tx:api:{a}-{st}"


def parse_uid(uid: str) -> dict | None:
    m = re.fullmatch(r"tx:api:(42[0-9]{8})(?:-([0-9]{2}))?", uid or "")
    if not m:
        return None
    return {"api10": m.group(1), "sidetrack": m.group(2), "kind": "wellbore" if m.group(2) else "well"}
