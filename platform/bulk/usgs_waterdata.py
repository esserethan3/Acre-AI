"""USGS's Water Data APIs, for the builders that read USGS streamflow and springs (round 6, step 52).

USGS retires its legacy WaterServices (waterservices.usgs.gov: the site, statistics and daily-values services) in the
first quarter of 2027, slowing them and taking them down for planned outages from November 2026. The builders that read
them now read:
  * the Water Data OGC API, https://api.waterdata.usgs.gov/ogcapi/v1/collections: monitoring-locations (the site
    file), latest-continuous and latest-daily (which series a site holds, and their newest value), time-series-metadata
    (each series' window), daily (daily values) and aquifer-codes;
  * the Water Data Statistics API, https://api.waterdata.usgs.gov/statistics/v0 (in beta): observationNormals (the
    day-of-year statistics over a site's approved record: the 5th to 95th percentiles, the mean, median, minimum and
    maximum, and how many years went into each day) and observationIntervals (the same computations over each
    calendar year, water year or month).
Both are public and keyless.

Every request fails loudly (round 5, step 42): a reset, a timeout, a rate limit or a server error is tried again, three
more times at most (round 6's network rule); a 403 or 407 is a refusal and raised at once, never retried; any other
answer outside 200 is raised; a body short of its stated Content-Length is an error; and so is a body that does not parse
as JSON, which also catches a cut-off body sent without a length.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

OGC = "https://api.waterdata.usgs.gov/ogcapi/v1/collections"
STATS = "https://api.waterdata.usgs.gov/statistics/v0"
UA = "acre-ai water/1.0"
RETRIES = 3                      # a reset or a timeout may be retried three times (round 6's standing rule)
# sites or series per statistics request. A request naming fifty series (a 2.6 kB address) was refused with a 403 on
# 2026-10-31, while ten (under 700 bytes) answer in about three seconds; a refusal is never retried.
STATS_BATCH = 10
MEAN = "00003"                   # USGS's statistic code for a daily mean
PCTS = ("p05", "p10", "p25", "p50", "p75", "p90", "p95")
STREAM_TYPES = ("ST", "ST-CA", "ST-DCH", "ST-TS")   # stream, canal, ditch, tidal stream: WaterServices' siteType=ST took all four


class Refused(RuntimeError):
    """A 403 or 407: the host or the proxy refused the request. Never retried, never worked around."""


def get_json(url: str, retries: int = RETRIES, timeout: int = 300, pause: float = 5.0) -> dict:
    """One GET of a JSON document, whole."""
    return _get(url, retries, timeout, pause, json.loads)


def get_bytes(url: str, retries: int = RETRIES, timeout: int = 300, pause: float = 5.0, check=None) -> bytes:
    """One GET of a body, whole, under the same rules; `check` may refuse a body (a service's error page) to retry it."""
    return _get(url, retries, timeout, pause, check or (lambda b: b))


def _get(url: str, retries: int, timeout: int, pause: float, parse):
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"}), timeout=timeout) as r:
                body = r.read()
                length = r.headers.get("Content-Length")
            if length is not None and len(body) != int(length):
                raise OSError(f"{len(body):,} of {int(length):,} bytes")
            return parse(body)
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise Refused(f"{url}: {e.code} {e.reason}") from e
            if e.code != 429 and e.code < 500:
                raise RuntimeError(f"{url}: {e.code} {e.reason}") from e
            last = e
        except (OSError, ValueError) as e:            # a reset, a timeout, a short body, a body that is not JSON
            last = e
        if attempt < retries:
            time.sleep(pause * 2 ** attempt)
    raise RuntimeError(f"{url}: {last}")


def _query(params) -> str:
    return urllib.parse.urlencode(list(params.items()) if isinstance(params, dict) else list(params))


def ogc_items(collection: str, params, log=None) -> list[dict]:
    """Every feature an OGC API query answers, following the API's own next links."""
    url = f"{OGC}/{collection}/items?" + _query([("f", "json"), *(params.items() if isinstance(params, dict) else params)])
    out: list[dict] = []
    pages = 0
    while url:
        d = get_json(url)
        pages += 1
        out.extend(d.get("features") or [])
        url = next((ln["href"] for ln in d.get("links") or [] if ln.get("rel") == "next"), None)
        if log:
            log(f"  {collection} page {pages}: {d.get('numberReturned')} features; next={'yes' if url else 'no'}")
    return out


def site_no(monitoring_location_id: str) -> str:
    """USGS-08167000 → 08167000."""
    return monitoring_location_id.split("-", 1)[1]


def mean_series_ids(state: str = "48", parameter: str = "00060", site_type: str | None = None, log=None) -> dict[str, dict[str, str]]:
    """{site_no: {time series id: the date of its latest value}} for every daily-mean series of a parameter at USGS's sites
    in a state, from the latest-daily collection in one query (its id is the parent_time_series_id the Statistics API keys
    its computations by; a series that ended decades ago is listed with its last value)."""
    q = [("state_code", state), ("parameter_code", parameter), ("statistic_id", MEAN), ("limit", "10000"), ("properties", "monitoring_location_id,time_series_id,time")]
    if site_type:
        q.append(("site_type_code", site_type))
    out: dict[str, dict[str, str]] = {}
    for f in ogc_items("latest-daily", q, log=log):
        p = f["properties"]
        if p["monitoring_location_id"].startswith("USGS-"):
            out.setdefault(site_no(p["monitoring_location_id"]), {})[p["time_series_id"]] = (p.get("time") or "")[:10]
    return out


def stats_features(endpoint: str, params, sites: list[str] | None = None, series: list[str] | None = None, batch: int = STATS_BATCH, pause: float = 0.5,
                   log=None) -> dict[str, dict]:
    """{site_no: properties} from observationNormals or observationIntervals, for the series named (by
    parent_time_series_id, batch at a time: a site's other series, its daily maximum and minimum, are not sent), else the
    sites named, else whatever the other parameters select; following the API's next tokens."""
    base = list(params.items()) if isinstance(params, dict) else list(params)
    if series is not None:
        groups = [[("parent_time_series_id", x) for x in series[i:i + batch]] for i in range(0, len(series), batch)]
    elif sites is not None:
        groups = [[("monitoring_location_id", "USGS-" + x) for x in sites[i:i + batch]] for i in range(0, len(sites), batch)]
    else:
        groups = [[]]
    out: dict[str, dict] = {}
    for k, group in enumerate(groups):
        q = base + group
        token = None
        while True:
            d = get_json(f"{STATS}/{endpoint}?" + _query(q + ([("next_token", token)] if token else [])))
            for f in d.get("features") or []:
                p = f["properties"]
                out.setdefault(site_no(p["monitoring_location_id"]), {**p, "data": [], "geometry": f.get("geometry")})["data"].extend(p.get("data") or [])
            token = d.get("next")
            if not token:
                break
        if log and (k + 1) % 10 == 0:
            log(f"  {endpoint}: {k + 1} of {len(groups)} requests")
        if pause and k + 1 < len(groups):
            time.sleep(pause)
    return out


def mean_series(data: list[dict], parameter: str = "00060", prefer: str | None = None, ends: dict[str, str] | None = None, rank=None) -> dict | None:
    """The daily-mean series (parent statistic 00003) among one site's statistics: the one `prefer` names where the site
    publishes it, else the best by `rank` — by default the one with the most days, then the one running latest (`ends`:
    each series' latest date), the rule the retired statistics service's readers used — then the lowest id. Never two
    merged. A year's worth of days (365 or more) counts as full: the Statistics API leaves out a day with too few years
    behind it, 29 February most often, where the retired service published all 366."""
    means = [e for e in data if e.get("parameter_code") == parameter and e.get("parent_statistic_id") == MEAN]
    if not means:
        return None
    if prefer:
        for e in means:
            if e.get("parent_time_series_id") == prefer:
                return e
    def _days(e):
        return len({v.get("time_of_year") or v.get("start_date") for v in e.get("values") or []})
    key = rank or (lambda e: (min(_days(e), 365), (ends or {}).get(e.get("parent_time_series_id") or "", "")))
    return max(means, key=lambda e: (key(e), _neg(e.get("parent_time_series_id") or "")))


def _neg(s: str) -> tuple:
    return tuple(-ord(c) for c in s)


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def doy_table(series: dict) -> dict[str, dict]:
    """{"MM-DD": {"p05" … "p95", "mean", "median", "min", "max", "years"}} from one series' day-of-year normals. A
    computation USGS did not publish for a day is absent from that day, never a zero."""
    table: dict[str, dict] = {}
    for v in series.get("values") or []:
        if v.get("time_of_year_type") not in (None, "day_of_year"):
            continue
        day = table.setdefault(v["time_of_year"], {})
        c = v.get("computation")
        if c == "percentile":
            for pc, x in zip(v.get("percentiles") or [], v.get("values") or []):
                if _f(x) is not None:
                    day[f"p{int(float(pc)):02d}"] = _f(x)
        elif c in ("arithmetic_mean", "median", "minimum", "maximum") and _f(v.get("value")) is not None:
            day[{"arithmetic_mean": "mean", "minimum": "min", "maximum": "max"}.get(c, c)] = _f(v["value"])
        else:
            continue
        if v.get("sample_count") is not None:
            day["years"] = max(day.get("years") or 0, int(v["sample_count"]))
    return table


def intervals(series: dict, interval_type: str, computation: str) -> list[dict]:
    """[{"start", "end", "value", "days"}] for one series' intervals of a type ('calendar_year', 'water_year', 'month')
    and computation ('arithmetic_mean', 'minimum', …), in date order; sample_count is the days behind each."""
    out = [{"start": v["start_date"], "end": v["end_date"], "value": _f(v.get("value")), "days": v.get("sample_count")}
           for v in series.get("values") or [] if v.get("interval_type") == interval_type and v.get("computation") == computation and _f(v.get("value")) is not None]
    return sorted(out, key=lambda x: x["start"])
