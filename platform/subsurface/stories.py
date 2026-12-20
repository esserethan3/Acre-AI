"""A person's own stories: a guided sequence of 3D views over a property's scene. Each step is a view (camera and
target, vertical exaggeration, colouring, layers and their order, the formation tops shown, the selected well, the
timeline's date) and the author's words. A story is kept in the workspace and played by its members, through a link
that opens for them alone.

A story holds view state and words only: no record is copied into it, so playing one reads every record again under
the player's own plan, and a story asked for from another workspace answers 404. A step keeps only the keys the
viewer writes, each checked; anything else is dropped, never stored. Formation tops are kept by the crosswalk's unit
names (formations.read_name), never as a filing names them. The words are the author's plain text, shown escaped.
The demonstration stories are built in the viewer from the scene's own records.

Table (created when the module is bound; additive; ROLLBACK drops it):
    subsurface_stories  a story: its property, title, steps, who wrote it, when
"""

from __future__ import annotations

import json
import math
import re

from . import formations as F

SCHEMA = """
create table if not exists subsurface_stories (id integer primary key, workspace_id integer not null,
    pid text not null, title text not null, steps_json text not null, created_by integer,
    created_at real not null, updated_at real not null);
create index if not exists subsurface_stories_ws on subsurface_stories (workspace_id, pid);
"""
ROLLBACK = "drop table if exists subsurface_stories;"
MAX_STEPS = 40
MAX_TEXT = 1200
MAX_TITLE = 120
KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,31}$")


def ensure(con) -> None:
    con.executescript(SCHEMA)
    con.commit()


def _num(v, what: str, lo: float, hi: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        raise ValueError(f"{what} is a number from {lo:g} to {hi:g}")
    return float(v)


def _vec(v, what: str) -> list:
    if not (isinstance(v, list) and len(v) == 3):
        raise ValueError(f"{what} is three numbers")
    return [round(_num(a, what, -1e8, 1e8), 1) for a in v]


def _keys(v, what: str) -> list:
    if not (isinstance(v, list) and len(v) <= 40 and all(isinstance(k, str) and KEY.match(k) for k in v)):
        raise ValueError(f"{what} is a list of layer keys")
    return list(dict.fromkeys(v))


def clean_view(v) -> dict:
    """A step's view, kept to the keys the viewer writes and checked."""
    if not isinstance(v, dict):
        raise ValueError("a step's view is an object")
    out: dict = {"c": _vec(v.get("c"), "the camera"), "t": _vec(v.get("t"), "the target"),
                 "ve": _num(v.get("ve", 1), "the vertical exaggeration", 0.1, 20)}
    if v.get("cb") is not None:
        if not (isinstance(v["cb"], str) and KEY.match(v["cb"])):
            raise ValueError("the colouring is a key")
        out["cb"] = v["cb"]
    if v.get("sel") is not None:
        if not (isinstance(v["sel"], str) and re.fullmatch(r"\d{8}", v["sel"])):
            raise ValueError("the selected well is its eight-digit API number")
        out["sel"] = v["sel"]
    out["o"] = 1 if v.get("o") else 0
    out["L"] = _keys(v.get("L") or [], "the layers")
    out["tl"] = _num(v.get("tl", 1000), "the timeline", 0, 1000)
    if v.get("lo") is not None:
        out["lo"] = _keys(v["lo"], "the layer order")
    if v.get("f") is not None:
        if not isinstance(v["f"], list) or len(v["f"]) > 20:
            raise ValueError("the formation tops shown are a list")
        out["f"] = sorted({u for u in (F.read_name(str(n)) for n in v["f"]) if u})
    if v.get("dw") is not None:
        out["dw"] = _window(v["dw"])
    if v.get("tf") is not None:
        if not (isinstance(v["tf"], str) and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])-01", v["tf"])):
            raise ValueError("the period compared from is the first day of a month")
        out["tf"] = v["tf"]
    if v.get("xs") is not None:
        out["xs"] = _section(v["xs"])
    if v.get("x") is not None:
        if v["x"] not in EXTREMES:
            raise ValueError(f"the wells kept by the colouring are one of {', '.join(EXTREMES)}")
        out["x"] = v["x"]
    return out


EXTREMES = ("top25", "bottom25", "top10", "bottom10")


SECTION_MODES = ("ns", "ew", "lat", "az", "line")


def _section(x) -> dict:
    """A section kept in a view: its mode (north-south, east-west, along the selected lateral, at an azimuth, or a
    line drawn on the ground), its corridor, its azimuth or line, and how far the plane is moved across."""
    if not isinstance(x, dict) or x.get("m") not in SECTION_MODES:
        raise ValueError(f"a section's mode is one of {', '.join(SECTION_MODES)}")
    out = {"m": x["m"], "w": _num(x.get("w", 1000), "a section's corridor", 100, 10000),
           "o": _num(x.get("o", 0), "a section's move across", -20000, 20000)}
    if x["m"] == "az":
        out["az"] = _num(x.get("az"), "a section's azimuth", 0, 180)
    if x["m"] == "line":
        a = x.get("a")
        if not (isinstance(a, list) and len(a) == 4):
            raise ValueError("a drawn section line is [east, north, east, north] of its two ends")
        out["a"] = [_num(v, "a section line's end", -200000, 200000) for v in a]
        if math.hypot(out["a"][2] - out["a"][0], out["a"][3] - out["a"][1]) < 200:
            raise ValueError("a drawn section line is at least 200 ft long")
    return out


def _window(w) -> list:
    """A depth window [from, to] in feet below the scene's ground: an end may be open (None), not both, and its top
    lies above its bottom."""
    if not (isinstance(w, list) and len(w) == 2):
        raise ValueError("the depth window is [from, to]")
    a, b = (None if x is None else _num(x, "a depth window's end", 0, 40000) for x in w)
    if a is None and b is None:
        raise ValueError("a depth window has an end")
    if a is not None and b is not None and a >= b:
        raise ValueError("the depth window's top lies above its bottom")
    return [a, b]


def clean(d: dict) -> tuple[str, list]:
    """A story's title and steps from what a person sent, or ValueError."""
    title = str(d.get("title") or "").strip()
    if not title:
        raise ValueError("a story has a title")
    if len(title) > MAX_TITLE:
        raise ValueError(f"a title is at most {MAX_TITLE} characters")
    steps = d.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError(f"a story has from 1 to {MAX_STEPS} steps")
    out = []
    for s in steps:
        if not isinstance(s, dict):
            raise ValueError("a step is an object: a view and words")
        text = str(s.get("text") or "").strip()
        if len(text) > MAX_TEXT:
            raise ValueError(f"a step's words are at most {MAX_TEXT} characters")
        out.append({"view": clean_view(s.get("view")), "text": text})
    return title, out


def row_brief(row) -> dict:
    d = dict(row)
    return {"id": d["id"], "pid": d["pid"], "title": d["title"], "steps": len(json.loads(d["steps_json"])),
            "created_by": d.get("created_by"), "updated_at": d["updated_at"]}


def row_full(row) -> dict:
    d = dict(row)
    return {"id": d["id"], "pid": d["pid"], "title": d["title"], "steps": json.loads(d["steps_json"]),
            "created_by": d.get("created_by"), "created_at": d["created_at"], "updated_at": d["updated_at"],
            "said_as": "views and words only: every record is read again under the player's own plan"}
