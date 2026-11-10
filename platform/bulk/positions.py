"""A position kept at its source's published precision (oilfield-water round 9, step 80).

Every store a ring or a nearest distance is measured on keeps the decimals its source publishes, up to eight (about
1 mm on the ground; a projected double's further digits are arithmetic, not a measurement). Five decimals, which these
stores kept until then, is about 1.1 m, enough to move a point across a ring's edge (round 8, step 73 found a Stanton
FracFocus job 0.03 m inside a 5-mile ring that its own point lies 0.31 m outside).

  keep(v)      a coordinate to eight decimals: every published digit kept exactly
  SCALE        degrees x 10^8, for the stores that hold positions as integers (meta position_scale records it)
  Tally        counts the decimals a source gives each coordinate, for meta decimals_published
"""
from __future__ import annotations

from collections import Counter
from typing import overload

PLACES = 8
SCALE = 10 ** PLACES


@overload
def keep(v: None) -> None: ...
@overload
def keep(v: float | int | str) -> float: ...


def keep(v):
    """The coordinate to eight decimals, or None."""
    return None if v is None else round(float(v), PLACES)


def places(v) -> int | None:
    """The decimals a source gives a value: counted in its text (trailing zeros included) when it comes as text, else in
    the float's shortest form."""
    if v is None or v == "":
        return None
    s = v.strip() if isinstance(v, str) else repr(float(v))
    if "e" in s.lower() or "." not in s:
        return 0
    return len(s.split(".", 1)[1])


class Tally:
    """Decimals published, per coordinate: Tally().add(lat_value, lon_value), then .meta() for the store's meta."""

    def __init__(self):
        self.c = {"lat": Counter(), "lon": Counter()}

    def add(self, lat, lon) -> None:
        for k, v in (("lat", lat), ("lon", lon)):
            n = places(v)
            if n is not None:
                self.c[k][n] += 1

    def meta(self) -> dict:
        return {k: {str(n): c for n, c in sorted(v.items(), reverse=True)} for k, v in self.c.items()}
