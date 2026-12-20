"""The geometry class every well carries, what it allows, and how it is drawn.

A  SURVEYED     directional survey stations are held and sufficient: the path is the minimum curvature solution
                through them. Drawn solid. Every measurement is offered, at the survey's own accuracy.
B  APPROXIMATE  the records place the hole without a survey: a surface location, a bottom-hole spot, a true vertical
                depth and the measured depths of its completion, or a vertical hole's total depth. The path is a stated
                construction from those records; the parts that are estimated are named on the well. Drawn dashed.
                Measurements are offered and marked approximate; a minimum separation is indicative only.
C  LIMITED      only a surface or a bottom-hole location, or depths without a position: the points the record holds
                are shown and no path is drawn under ground. Only surface distances are offered.
D  PLANNED      a permit describes a hole not yet drilled, or one no completion record says was: drawn apart from
                every drilled well, never as an as-drilled path.

A class is never upgraded by drawing: a well is A only when survey stations are held. None are held on this machine
(the Commission's completion packets, where surveys are filed, carry a robots.txt that bars automated retrieval; see
docs/subsurface/BLOCKERS.md), so the Martin County scene has no class A well and says so.
"""

from __future__ import annotations

CLASSES = {
    "A": {
        "name": "Surveyed",
        "style": "solid",
        "what": "directional survey stations, reconstructed by minimum curvature",
        "measure": {"distance": True, "separation": True, "footage_under": True, "depth": True},
    },
    "B": {
        "name": "Approximate",
        "style": "dashed",
        "what": "constructed from the well's records: locations, depths and completion depths, with the estimated "
        "parts named",
        "measure": {"distance": True, "separation": "indicative", "footage_under": "approximate", "depth": True},
    },
    "C": {
        "name": "Limited",
        "style": "points",
        "what": "locations only; no path is drawn under ground",
        "measure": {"distance": "surface", "separation": False, "footage_under": False, "depth": False},
    },
    "D": {
        "name": "Planned",
        "style": "ghost",
        "what": "a permitted or planned hole, not an as-drilled path",
        "measure": {"distance": "planned", "separation": False, "footage_under": "planned", "depth": "planned"},
    },
}


def describe(cls: str) -> dict:
    if cls not in CLASSES:
        raise KeyError(f"geometry class is one of {sorted(CLASSES)}")
    return {"class": cls, **CLASSES[cls]}


def allows(cls: str, measurement: str) -> bool | str:
    """What a class allows a measurement: True, False, or the qualifier it must carry."""
    return CLASSES[cls]["measure"].get(measurement, False)


FOOTAGE_BASIS = {
    "A": "on the surveyed path",
    "B": "approximate: on the path built from the well's records, its estimated parts included",
    "C": "none: a well of locations only has no path drawn under ground",
    "D": "planned: on the permitted path, not an as-drilled one",
}


def footage_basis(cls: str) -> str:
    """What a footage measured along a well's path stands on, by its class (allows(cls, "footage_under"))."""
    return FOOTAGE_BASIS[cls]


def legend() -> list[dict]:
    return [describe(c) for c in sorted(CLASSES)]
