"""Product entitlements, enforced on the server for the integration's routes.

A workspace's plan (workspaces.plan) names a set of features. The plans and their features are configuration, not
commercial terms: no price lives here, and no billing is switched on. A feature a plan does not name is refused
with 403. The default keeps today's behaviour for the portal's existing plans and adds nothing that exposes a party:

    land                 the property workspace's land, surface and water tabs
    water.advanced       a project's demand sizing and the water opportunity questions
    minerals             wells and Renovo's mineral reads
    title                recorded instruments, their relationships and gaps, without parties
    title.parties        party names of recorded instruments (also needs ACRE_INTEGRATION_PARTY_NAMES)
    reports              the integrated report's exports
    reviews.write        deciding identity matches in the review queue

ACRE_ENTITLEMENTS (JSON: {"plan": ["feature", ...]}) replaces the defaults for a deployment.
"""
from __future__ import annotations

import json
import os

FEATURES = ("land", "water.advanced", "minerals", "title", "title.parties", "reports", "reviews.write")
DEFAULT = {
    "pilot": ["land", "water.advanced", "minerals", "title", "reports", "reviews.write"],
    "enterprise": ["land", "water.advanced", "minerals", "title", "reports", "reviews.write"],
    "land": ["land", "reports"],
    "trial": ["land", "title"],
}


def plans() -> dict:
    raw = os.environ.get("ACRE_ENTITLEMENTS")
    if not raw:
        return DEFAULT
    try:
        conf = json.loads(raw)
        return {str(k): [f for f in v if f in FEATURES] for k, v in conf.items() if isinstance(v, list)}
    except ValueError:
        return DEFAULT


def features(plan: str | None) -> set[str]:
    return set(plans().get(str(plan or "pilot"), []))


def allowed(plan: str | None, feature: str) -> bool:
    if feature not in FEATURES:
        raise KeyError(f"no such feature: {feature}")
    return feature in features(plan)
