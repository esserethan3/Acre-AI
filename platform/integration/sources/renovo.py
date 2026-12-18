"""Renovo's API, read over HTTP when it is configured and answering.

Renovo (Texas Mineral Desk) runs on its own: a FastAPI service over a PostGIS database (renovo/api). The integration
reads it only through its public routes, never its database:

    GET /healthz                              whether it answers
    GET /api/tracts?county=&q=                survey tracts by county and abstract or survey label
    GET /api/tract/{id}                       one tract
    GET /api/app/tract/{id}/hbp | opportunity | water | permits | payzones

Three things keep Acre usable when Renovo is not: every call has a timeout; a connection error or a server error is
retried once, never a refusal (4xx); and after three failures in a row the client stops calling for a minute (a
circuit breaker), answering "unavailable" at once. Nothing it cannot read is filled in.

Owners' names and mailing addresses, and the parties of instruments, are removed from what Renovo returns unless
the caller is entitled to party names (flags.party_names and the title.parties entitlement). Counts stay.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .. import identity as I
from .. import provenance as P

SOURCE = "renovo.api"
NAME_KEYS = {"owner", "owners", "owner_name", "owner_names", "mail_address", "mailing_address", "name_norm",
             "grantor", "grantors", "grantee", "grantees", "party", "parties", "lessor", "lessee", "decedent",
             "operator_name", "contact", "email", "phone"}


def _tract_id(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def mineral_desk(web_url: str | None, found: dict) -> dict:
    """Give each candidate whose labels agree with the survey unit a link to its page in Renovo's Mineral Desk
    (`<web>/mineral/#/tract/<id>/overview`); a candidate with a conflict, or with no whole-number id, gets none. A
    link opens Renovo's own reading of its tract; it merges nothing into the property."""
    for c in found.get("candidates") or []:
        tid = _tract_id(c.get("renovo_tract"))
        c["mineral_desk"] = (f"{web_url}/mineral/#/tract/{tid}/overview"
                             if web_url and tid is not None and not c.get("conflict") else None)
    return found


def strip_names(obj, keep_counts: bool = True):
    """A copy of a Renovo payload with every name-bearing field removed; a list of names becomes its count."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if str(k).lower() in NAME_KEYS:
                if keep_counts and isinstance(v, list):
                    out[f"{k}_count"] = len(v)
                continue
            out[k] = strip_names(v, keep_counts)
        return out
    if isinstance(obj, list):
        return [strip_names(x, keep_counts) for x in obj]
    return obj


class RenovoClient:
    def __init__(self, base_url: str | None, *, timeout: float = 5.0, retries: int = 1, breaker_after: int = 3,
                 breaker_seconds: float = 60.0, opener=None):
        self.base = (base_url or "").rstrip("/") or None
        self.timeout, self.retries = timeout, retries
        self.breaker_after, self.breaker_seconds = breaker_after, breaker_seconds
        self.failures, self.open_until = 0, 0.0
        self._open = opener or urllib.request.urlopen

    def _availability(self, status: str, reason: str) -> P.Availability:
        return P.Availability(status, SOURCE, reason)

    def get(self, path: str, params: dict | None = None) -> tuple[P.Availability, object]:
        """One GET. Returns the availability of the answer and its JSON (None unless available)."""
        if not self.base:
            return self._availability("not_configured", "no Renovo API is configured (RENOVO_API_URL)"), None
        if time.monotonic() < self.open_until:
            return self._availability("unavailable", "Renovo did not answer recently; not called again yet"), None
        url = self.base + path + ("?" + urllib.parse.urlencode({k: v for k, v in (params or {}).items()
                                                                  if v is not None}) if params else "")
        last = ""
        for attempt in range(self.retries + 1):
            try:
                req = urllib.request.Request(url, headers={"Accept": "application/json",
                                                           "User-Agent": "acre-integration/1"})
                with self._open(req, timeout=self.timeout) as r:
                    body = json.loads(r.read().decode("utf-8"))
                self.failures = 0
                return self._availability("available", ""), body
            except urllib.error.HTTPError as e:
                if 400 <= e.code < 500:
                    self.failures = 0
                    status = "not_configured" if e.code == 404 and path == "/healthz" else "unavailable"
                    return self._availability(status, f"Renovo answered {e.code}"), None
                last = f"Renovo answered {e.code}"
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
                last = f"Renovo did not answer: {type(e).__name__}"
            if attempt < self.retries:
                time.sleep(0.2)
        self.failures += 1
        if self.failures >= self.breaker_after:
            self.open_until = time.monotonic() + self.breaker_seconds
        return self._availability("unavailable", last), None

    def health(self) -> P.Availability:
        return self.get("/healthz")[0]

    def find_tract(self, unit: dict) -> dict:
        """Renovo's tracts for a survey unit, each with how its labels agree with the unit. A tract whose block or
        section conflicts is listed as a conflict, never as a match."""
        av, rows = self.get("/api/tracts", {"county": unit.get("county_fips"), "q": unit.get("abstract"),
                                            "limit": 50})
        if not av.usable:
            return {"availability": av.to_dict(), "candidates": []}
        out = []
        for r in rows if isinstance(rows, list) else []:
            theirs = I.survey_unit(r.get("county_fips"), r.get("abstract_label"), r.get("block"), r.get("section"))
            cmp = I.compare_units(unit, theirs)
            out.append({"renovo_tract": r.get("id"), "labels": theirs, "agree": cmp["agree"],
                        "conflict": cmp["conflict"], "method": cmp["method"], "acres": r.get("acres"),
                        "wells": r.get("wells"), "hbp": r.get("hbp"), "opportunity": r.get("opp")})
        return {"availability": av.to_dict(), "candidates": out}

    def tract_section(self, tract_id: int, part: str, *, party_names: bool = False) -> dict:
        """One of a tract's sections: detail ('' ), hbp, opportunity, water, permits or payzones."""
        if part not in ("", "hbp", "opportunity", "water", "permits", "payzones"):
            raise ValueError("no such Renovo tract section")
        path = f"/api/tract/{int(tract_id)}" if not part else f"/api/app/tract/{int(tract_id)}/{part}"
        av, body = self.get(path)
        if not av.usable:
            return {"availability": av.to_dict()}
        return {"availability": av.to_dict(), "data": body if party_names else strip_names(body)}
