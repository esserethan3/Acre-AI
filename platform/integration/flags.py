"""Feature flags for the integration layer, read from the environment.

Every flag is off unless set. With ACRE_INTEGRATION off, the portal mounts no integration route, serves no property
workspace page, and creates no integration table: both products behave exactly as before. The Renovo adapter makes
no call unless ACRE_INTEGRATION_RENOVO is on and RENOVO_API_URL is set. Party names from recorded instruments stay
withheld unless ACRE_INTEGRATION_PARTY_NAMES is on and the workspace is entitled to them (entitlements.py). The
public preview (preview.py), which answers without a sign-in, is served only when ACRE_INTEGRATION_PREVIEW is on.
RENOVO_WEB_URL, where set, is the address a person's browser reaches Renovo at, for links into its Mineral Desk.
"""
from __future__ import annotations

import os
from typing import Mapping

TRUE = {"1", "true", "on", "yes"}

FLAGS = {
    "ACRE_INTEGRATION": "the integration layer: its API routes, tables and the property workspace page",
    "ACRE_INTEGRATION_RENOVO": "calls to a Renovo API at RENOVO_API_URL",
    "ACRE_INTEGRATION_PARTY_NAMES": "party names of recorded instruments, for a workspace entitled to title.parties",
    "ACRE_INTEGRATION_PREVIEW": "the public preview's routes and its /preview page, which answer without a sign-in",
}


def _env(env: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if env is None else env


def on(name: str, env: Mapping[str, str] | None = None) -> bool:
    """A flag's state: on only when set to 1, true, on or yes (any case)."""
    if name not in FLAGS:
        raise KeyError(f"no such integration flag: {name}")
    return str(_env(env).get(name, "")).strip().lower() in TRUE


def enabled(env: Mapping[str, str] | None = None) -> bool:
    return on("ACRE_INTEGRATION", env)


def renovo_url(env: Mapping[str, str] | None = None) -> str | None:
    """The Renovo API's base address, only when the integration and its Renovo adapter are both on."""
    url = str(_env(env).get("RENOVO_API_URL", "")).strip().rstrip("/")
    if not url or not enabled(env) or not on("ACRE_INTEGRATION_RENOVO", env):
        return None
    return url


def renovo_web_url(env: Mapping[str, str] | None = None) -> str | None:
    """Renovo's address as a person's browser reaches it (RENOVO_WEB_URL), for links into its Mineral Desk: only
    while the Renovo adapter is on, and only an http or https address."""
    url = str(_env(env).get("RENOVO_WEB_URL", "")).strip().rstrip("/")
    if not url or renovo_url(env) is None or not url.lower().startswith(("http://", "https://")):
        return None
    return url


def party_names(env: Mapping[str, str] | None = None) -> bool:
    return enabled(env) and on("ACRE_INTEGRATION_PARTY_NAMES", env)


def preview(env: Mapping[str, str] | None = None) -> bool:
    """The public preview: only with the integration and its own flag both on."""
    return enabled(env) and on("ACRE_INTEGRATION_PREVIEW", env)


def snapshot(env: Mapping[str, str] | None = None) -> dict:
    """Which flags are on, for a health answer: flag names and states only, never an address or a secret."""
    out = {name: on(name, env) for name in FLAGS}
    out["renovo_configured"] = renovo_url(env) is not None
    return out
