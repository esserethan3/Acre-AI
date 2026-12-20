"""The subsurface module's switches and branding, read from the environment.

ACRE_SUBSURFACE off (the default): the portal mounts no subsurface route and serves no viewer page, and the property
page shows no "Explore underground" action; Acre and Renovo behave exactly as before.

SUBSURFACE_BRAND and SUBSURFACE_TAGLINE name the product on its pages (default "Renovo Subsurface" and "Powered by
Acre AI"). SUBSURFACE_PLANS, a comma list, limits the module to workspaces on those plans; unset, every plan has it.
"""

from __future__ import annotations

import os
from typing import Mapping

TRUE = {"1", "true", "on", "yes"}
DEFAULT_BRAND = "Renovo Subsurface"
DEFAULT_TAGLINE = "Powered by Acre AI"


def _env(env: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if env is None else env


def enabled(env: Mapping[str, str] | None = None) -> bool:
    return str(_env(env).get("ACRE_SUBSURFACE", "")).strip().lower() in TRUE


def brand(env: Mapping[str, str] | None = None) -> dict:
    e = _env(env)
    name = str(e.get("SUBSURFACE_BRAND", "")).strip()[:60] or DEFAULT_BRAND
    tag = str(e.get("SUBSURFACE_TAGLINE", "")).strip()[:80] or DEFAULT_TAGLINE
    return {"name": name, "tagline": tag}


def plan_allowed(plan: str | None, env: Mapping[str, str] | None = None) -> bool:
    raw = str(_env(env).get("SUBSURFACE_PLANS", "")).strip()
    if not raw:
        return True
    return (plan or "").strip().lower() in {p.strip().lower() for p in raw.split(",") if p.strip()}


def snapshot(env: Mapping[str, str] | None = None) -> dict:
    return {
        "ACRE_SUBSURFACE": enabled(env),
        "brand": brand(env),
        "plans_limited": bool(str(_env(env).get("SUBSURFACE_PLANS", "")).strip()),
    }
