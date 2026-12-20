"""Directional surveys a person supplies, validated and held for review before any well is drawn as surveyed.

The Commission files directional surveys inside completion packets on a site whose robots.txt bars automated
retrieval; nothing here fetches one. A workspace member who holds a survey (from the operator, from a data vendor
under its licence, or from a packet they opened themselves) gives its stations as text: measured depth, inclination
and azimuth, with the azimuths' reference. This module reads them (parse), validates them and computes the path by
minimum curvature from the well's surface location and depth reference (evaluate), and holds the result against the
records the survey did not come from: the bottom-hole spot, the vertical depth on file, the perforations, the
record-built path, and the survey's own computed columns where it has them.

An upload waits in its workspace's review queue. Only a reviewer's acceptance, by an administrator who is not the
uploader, makes the well class A in that workspace's scenes, with the reviewer's user id (never a name) and the
time; a rejection keeps it out, with the reason. A survey is never shared between workspaces and never replaces a
record. Unreadable or low-confidence text is refused, not guessed: no OCR is used, and a scanned page is a document a
person keys.

Table (created only when the module is on; additive; ROLLBACK drops it):
    subsurface_surveys  one upload: the well, the stations as read, the references stated, the evaluation, its
                        status (pending, accepted, rejected), who uploaded and who decided (user ids), when
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import time

from . import geodesy, mincurve as mc, trajectory as T, units

SCHEMA = """
create table if not exists subsurface_surveys (id integer primary key, workspace_id integer not null,
    api10 text not null, status text not null check (status in ('pending', 'accepted', 'rejected')),
    uploaded_by integer, uploaded_at real not null, decided_by integer, decided_at real, decision_note text,
    source_note text, azimuth_reference text not null, declination_deg real, grid_crs text, convergence_deg real,
    depth_reference_ft real, depth_reference_point text, stations_json text not null, evaluation_json text not null,
    sha256 text not null);
create index if not exists subsurface_surveys_ws on subsurface_surveys (workspace_id, api10, status);
"""
ROLLBACK = "drop table if exists subsurface_surveys;"

MAX_BYTES = 400_000
MAX_STATIONS = 2000
BHL_TOLERANCE_FT = 250.0  # the last station to the bottom-hole spot on file, in plan, before it is a question
TVD_TOLERANCE_FT = 150.0
OWN_COLUMNS_TOLERANCE_FT = 5.0  # the survey's own computed columns against this computation
COLS = {
    "md": ("md", "measured depth", "measured_depth", "meas depth", "depth", "mdft", "md ft", "md (ft)"),
    "inc": ("inc", "incl", "inclination", "angle", "inc (deg)", "incl (deg)"),
    "azi": ("azi", "azm", "azimuth", "dir", "direction", "az", "azi (deg)", "azimuth (deg)"),
    "tvd": ("tvd", "true vertical depth", "tvd ft", "tvd (ft)"),
    "ns": ("ns", "n/s", "north", "northing", "+n/-s", "n(+)/s(-)", "ns (ft)", "+n/-s (ft)"),
    "ew": ("ew", "e/w", "east", "easting", "+e/-w", "e(+)/w(-)", "ew (ft)", "+e/-w (ft)"),
}


def ensure(con) -> None:
    con.executescript(SCHEMA)
    con.commit()


# ---------------------------------------------------------------------------------------------------- reading --
def _norm(h: str) -> str:
    return re.sub(r"\s+", " ", h.strip().lower())


def _split(line: str) -> list[str]:
    if "\t" in line:
        return [c.strip() for c in line.split("\t")]
    if "," in line:
        return [c.strip() for c in line.split(",")]
    if ";" in line:
        return [c.strip() for c in line.split(";")]
    return line.split()


def _num(s: str) -> float | None:
    s = s.strip().replace(",", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def parse(text: str, metres: bool = False) -> dict:
    """The stations in a survey's text: a header naming measured depth, inclination and azimuth (and, where the
    survey has them, its own TVD, north and east), then one row a station. Rows that are not all numbers are left
    out and counted; nothing is guessed. Depths in metres are turned to feet when `metres` is set or the header says
    so."""
    if len(text.encode("utf-8", "replace")) > MAX_BYTES:
        raise ValueError(f"a survey is at most {MAX_BYTES:,} bytes of text")
    lines = [ln for ln in text.replace("\r", "\n").split("\n") if ln.strip()]
    hdr_i, idx = None, {}
    for i, ln in enumerate(lines[:60]):
        cells = [_norm(c) for c in _split(ln)]
        found = {}
        for key, names in COLS.items():
            for j, c in enumerate(cells):
                if c in names or c.split(" (")[0] in names:
                    found.setdefault(key, j)
        if {"md", "inc", "azi"} <= set(found):
            hdr_i, idx = i, found
            if any("(m)" in c or c.endswith(" m") or "metre" in c or "meter" in c for c in cells):
                metres = True
            break
    if hdr_i is None:
        raise ValueError("no header naming measured depth, inclination and azimuth was found in the first 60 lines")
    k = 1.0 / units.M_PER_FT if metres else 1.0
    stations, own, skipped = [], [], []
    for n, ln in enumerate(lines[hdr_i + 1 :], start=hdr_i + 2):
        cells = _split(ln)
        need = max(idx.values())
        if len(cells) <= need:
            skipped.append(n)
            continue
        md, inc, azi = (_num(cells[idx[c]]) for c in ("md", "inc", "azi"))
        if md is None or inc is None or azi is None:
            skipped.append(n)
            continue
        stations.append(mc.Station(md * k, inc, azi, source_row=n))
        o = {c: _num(cells[idx[c]]) for c in ("tvd", "ns", "ew") if c in idx and len(cells) > idx[c]}
        own.append({c: (v * k if v is not None else None) for c, v in o.items()})
    if len(stations) > MAX_STATIONS:
        raise ValueError(f"at most {MAX_STATIONS:,} stations")
    if len(stations) < 2:
        raise ValueError("fewer than two stations were read")
    return {
        "stations": stations,
        "own_columns": own if any(o for o in own) else None,
        "columns": sorted(idx),
        "header_row": hdr_i + 1,
        "rows_left_out": skipped,
        "metres": metres,
    }


# ------------------------------------------------------------------------------------------------- evaluating --
def grid_convergence(crs: str, lon: float, lat: float) -> float:
    """Degrees from true north to the grid north of a projected system at a point (positive where grid north lies
    east of true north), for a survey whose azimuths are on that grid."""
    from pyproj import CRS, Proj

    c = CRS.from_user_input(crs)
    if not c.is_projected:
        raise ValueError(f"{crs} is not a projected coordinate system")
    return -float(Proj(c).get_factors(lon, lat).meridian_convergence)


def evaluate(r: dict, frame: geodesy.Frame, parsed: dict, *, azimuth_reference: str, declination: float | None = None,
             grid_crs: str | None = None, depth_reference_ft: float | None = None,
             depth_reference_point: str | None = None, default_ground: float | None = None) -> dict:
    """The survey's path from the well's surface location and depth reference, its validation, and its agreement
    with the records it did not come from."""
    built = T.build(r, frame, default_ground=default_ground)
    if not built.get("surface"):
        raise ValueError("the well has no location on file to tie the survey to")
    s = built["surface"]
    ref = depth_reference_ft if depth_reference_ft is not None else (built.get("depth_reference") or {}).get(
        "elevation_ft")
    if ref is None:
        raise ValueError("no depth reference: give the elevation the survey's depths are measured from")
    conv = None
    if azimuth_reference == "grid":
        if not grid_crs:
            raise ValueError("a grid azimuth needs its projected system (an EPSG code, e.g. EPSG:32139)")
        conv = grid_convergence(grid_crs, s["lon"], s["lat"])
    traj = mc.compute(parsed["stations"], azimuth_reference=azimuth_reference, declination=declination,
                      convergence=conv)
    issues = [{"level": i.level, "code": i.code, "message": i.message, "station": i.station} for i in traj.issues]
    out: dict = {
        "ok": traj.ok,
        "issues": issues,
        "stations_read": len(parsed["stations"]),
        "rows_left_out": len(parsed["rows_left_out"]),
        "azimuth_reference": azimuth_reference,
        "azimuth_correction_deg": None if not traj.ok else traj.azimuth_correction_deg,
        "grid_convergence_deg": conv,
        "depth_reference": {"elevation_ft": ref, "point": depth_reference_point or (built.get("depth_reference") or
                                                                                  {}).get("point"),
                            "stated": depth_reference_ft is not None},
        "checks": [],
    }
    if not traj.ok:
        out["fit_for_review"] = False
        return out
    d = mc.derive(traj)
    out["derived"] = d.as_dict() if d else None
    place = _placer(frame, s, ref)
    pts = [place(p) for p in traj.points]
    out["path"] = pts
    out["md"] = [p.md for p in traj.points]
    last = traj.points[-1]
    chk = out["checks"]
    if built.get("bottom"):
        b = built["bottom"]
        dist = math.hypot(pts[-1][0] - b["x"], pts[-1][1] - b["y"])
        chk.append({"what": "the last station against the bottom-hole spot on file, in plan", "distance_ft": round(
            dist, 1), "within_tolerance": dist <= BHL_TOLERANCE_FT, "tolerance_ft": BHL_TOLERANCE_FT})
    fr_ = r.get("frac")
    frac: dict = fr_ if isinstance(fr_, dict) else {}
    tvd_rec = frac.get("tvd") or (r.get("td") if r.get("horizontal") else None)
    if isinstance(tvd_rec, (int, float)) and r.get("horizontal") and d and d.landing:
        diff = d.landing.tvd - float(tvd_rec)
        chk.append({"what": "the landing's vertical depth against the vertical depth on file", "survey_tvd_ft":
                    round(d.landing.tvd, 1), "record_tvd_ft": tvd_rec, "difference_ft": round(diff, 1),
                    "within_tolerance": abs(diff) <= TVD_TOLERANCE_FT, "tolerance_ft": TVD_TOLERANCE_FT})
    pt, pb = r.get("perf_top"), r.get("perf_bottom")
    if isinstance(pt, (int, float)) and isinstance(pb, (int, float)):
        inside = traj.points[0].md <= pt and pb <= last.md + 300
        chk.append({"what": "the perforated interval within the survey's measured depths", "perf_top_md_ft": pt,
                    "perf_bottom_md_ft": pb, "survey_md_ft": [traj.points[0].md, last.md], "within": inside})
    if built.get("path") and built.get("class") == "B":
        far = max(min(math.hypot(a[0] - q[0], a[1] - q[1]) for q in built["path"]) for a in pts)
        chk.append({"what": "the record-built path's largest plan distance from the survey's", "distance_ft":
                    round(far, 1), "said_as": "how far the construction was from the hole, where the survey is"})
    own = parsed.get("own_columns")
    if own:
        worst = 0.0
        for p, o in zip(traj.points, own):
            for c, v in (("tvd", p.tvd), ("ns", p.north), ("ew", p.east)):
                if o.get(c) is not None:
                    worst = max(worst, abs(o[c] - v))
        chk.append({"what": "the survey's own TVD, north and east against this computation", "largest_ft":
                    round(worst, 2), "within_tolerance": worst <= OWN_COLUMNS_TOLERANCE_FT,
                    "said_as": "a large difference usually means a different azimuth reference or tie-in"})
    out["fit_for_review"] = True
    out["questions"] = [c["what"] for c in chk if c.get("within_tolerance") is False or c.get("within") is False]
    return out


def _placer(frame: geodesy.Frame, surface: dict, ref: float):
    """A survey point (true north and east from the surface location, vertical depth from the reference) in the
    scene's frame: turned by the frame's convergence at the well, set down from the reference elevation."""
    rot = math.radians(frame.convergence(surface["lon"], surface["lat"]))
    c, s_ = math.cos(rot), math.sin(rot)

    def place(p: mc.Point) -> list[float]:
        return [surface["x"] + p.east * c - p.north * s_, surface["y"] + p.east * s_ + p.north * c, ref - p.tvd]

    return place


def geometry(r: dict, frame: geodesy.Frame, row: dict, default_ground: float | None = None) -> dict:
    """An accepted survey as the scene draws a well, computed afresh in the scene's own frame: class A from its
    stations, the perforations placed on it by measured depth, the hole below the last station not drawn, and where
    the acceptance came from."""
    built = T.build(r, frame, default_ground=default_ground)
    ev = json.loads(row["evaluation_json"])
    stations = [mc.Station(*v) for v in json.loads(row["stations_json"])]
    traj = mc.compute(stations, azimuth_reference=row["azimuth_reference"], declination=row.get("declination_deg"),
                      convergence=row.get("convergence_deg"))
    if not traj.ok or not built.get("surface"):
        built["checks"] = list(built.get("checks") or []) + [
            {"what": "an accepted survey could not be drawn", "survey_id": row["id"]}]
        return built
    ref = ev["depth_reference"]["elevation_ft"]
    place = _placer(frame, built["surface"], ref)
    out = dict(built)
    out.update(
        {
            "class": "A",
            "construction": f"surveyed: {len(traj.points)} stations by minimum curvature",
            "path": [place(p) for p in traj.points],
            "md": [p.md for p in traj.points],
            "tvd": [p.tvd for p in traj.points],
            "segments": [{"from_md": traj.points[0].md, "to_md": traj.points[-1].md,
                          "basis": "survey stations, minimum curvature between them", "estimated": False}],
            "checks": ev["checks"],
            "assumptions": [f"depths from {ev['depth_reference']['point'] or 'the reference'} at {ref:,.0f} ft; "
                            f"azimuths {row['azimuth_reference']}, turned to true north"],
            "limitations": ["the hole below the last station is not drawn"],
            "depth_reference": {"elevation_ft": ref, "point": ev["depth_reference"]["point"]},
            "survey": {"id": row["id"], "accepted_at": row.get("decided_at"), "accepted_by": row.get("decided_by"),
                       "uploaded_by": row.get("uploaded_by"), "source_note": row.get("source_note"),
                       "stations": len(traj.points)},
        }
    )
    perfs = []
    pt, pb = r.get("perf_top"), r.get("perf_bottom")
    if isinstance(pt, (int, float)) and isinstance(pb, (int, float)) and pb > pt:
        pts = [mc.at_md(traj, pt + (pb - pt) * k / 20) for k in range(21)]
        path = [place(p) for p in pts if p is not None]
        if path:
            perfs.append({"top_md": pt, "bottom_md": pb, "path": path,
                          "basis": "the gross perforated interval placed on the survey by measured depth"})
    out["perforations"] = perfs
    d = mc.derive(traj)
    der = dict(built.get("derived") or {})
    if d:
        der.update({"kickoff_tvd_ft": round(d.kickoff.tvd, 1) if d.kickoff else None,
                    "landing_tvd_ft": round(d.landing.tvd, 1) if d.landing else None,
                    "max_dls_deg_per_100ft": d.max_dls, "closure_ft": round(d.closure_ft, 1),
                    "azimuth_true_deg": round(d.closure_azi, 2) if d.closure_azi is not None else None,
                    "lateral_md_ft": d.lateral_md_ft})
        if d.landing:
            out["heel"] = {**dict(zip("xyz", place(d.landing))), "md": round(d.landing.md, 1)}
        if d.toe:
            out["toe"] = {**dict(zip("xyz", place(d.toe))), "md": round(d.toe.md, 1)}
    out["derived"] = der
    return out


# ---------------------------------------------------------------------------------------------------- storing --
def store(q1, x, *, workspace_id: int, api10: str, user_id, parsed: dict, evaluation: dict, text: str,
          azimuth_reference: str, declination, grid_crs, convergence, depth_reference_ft, depth_reference_point,
          source_note: str | None) -> int:
    sha = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()
    st = [[s.md, s.inc, s.azi] for s in parsed["stations"]]
    return x(
        "insert into subsurface_surveys (workspace_id, api10, status, uploaded_by, uploaded_at, source_note, "
        "azimuth_reference, declination_deg, grid_crs, convergence_deg, depth_reference_ft, depth_reference_point, "
        "stations_json, evaluation_json, sha256) values (?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (workspace_id, api10, user_id, time.time(), (source_note or "")[:500] or None, azimuth_reference,
         declination, grid_crs, convergence, depth_reference_ft, depth_reference_point, json.dumps(st),
         json.dumps(evaluation), sha),
    )


def accepted(q, workspace_id: int) -> dict:
    """{api10: the newest accepted upload} for a workspace."""
    rows = q("select * from subsurface_surveys where workspace_id=? and status='accepted' order by decided_at",
             (workspace_id,))
    return {r["api10"]: r for r in rows}


def summary(row: dict) -> dict:
    ev = json.loads(row["evaluation_json"])
    return {
        "id": row["id"],
        "api10": row["api10"],
        "status": row["status"],
        "uploaded_by": row["uploaded_by"],
        "uploaded_at": row["uploaded_at"],
        "decided_by": row["decided_by"],
        "decided_at": row["decided_at"],
        "decision_note": row["decision_note"],
        "source_note": row["source_note"],
        "azimuth_reference": row["azimuth_reference"],
        "stations": ev.get("stations_read"),
        "fit_for_review": ev.get("fit_for_review"),
        "questions": ev.get("questions") or [],
        "checks": ev.get("checks") or [],
        "issues": ev.get("issues") or [],
    }
