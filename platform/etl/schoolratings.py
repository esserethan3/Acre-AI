"""
schoolratings — the State's letter for a school district, by the name the map gives the district and the parcel's
county (data/facilities/tea_accountability.json, made by platform/bulk/build_schools.py).

    row("Highland Park ISD", "Potter")  ->  {"number": "188903", "rating": "B", "score": 87, "students": 845, ...}
    year()                              ->  "2025-26"

The table has a row for each district by the State's own number and names the counties that the district's land lies in,
so two districts of one name are told apart, also for a tract that lies in neither one's home county.
"""
from __future__ import annotations
import functools, json, os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                    "data", "facilities", "tea_accountability.json")
SHORT = (("Consolidated Independent School District", "CISD"), ("Independent School District", "ISD"))


def pretty(name) -> str:
    """A district's name as Texans write it: 'Llano ISD'."""
    said = str(name or "")
    for word, short in SHORT:
        said = said.replace(word, short)
    return said.strip()


@functools.lru_cache(maxsize=1)
def _load(path: str = PATH) -> tuple[str, dict[str, list[dict]]]:
    if not os.path.exists(path):
        return "", {}
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    names: dict[str, list[dict]] = {}
    for number, r in d["districts"].items():
        if r.get("name"):
            names.setdefault(r["name"], []).append({"number": number, **r})
    return d["_year"], names


def year() -> str:
    """The school year that the letters were given for; '' without the table."""
    return _load()[0]


def counties() -> dict[str, list[str]]:
    """{the district's number: the counties its land lies in}."""
    return {r["number"]: r["counties"] for rows in _load()[1].values() for r in rows}


def row(name, county) -> dict | None:
    """The district's row; None for a name that is not on the map, and where several bear it and none has land in the
    county."""
    rows = _load()[1].get(pretty(name), [])
    if len(rows) > 1:
        rows = [r for r in rows if str(county or "").upper() in (c.upper() for c in r["counties"])]
    return rows[0] if len(rows) == 1 else None
