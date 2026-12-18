"""Notification providers behind one interface (master plan section 17).

A notice is made only from a change that two reads observed: a saved property's records against its snapshot, or
the tracts a kept search matches against those it matched when acknowledged. Every notice is kept in the
workspace's own outbox (integ_notices); the provider the deployment names decides whether it also leaves the
machine. During development nothing does: the default provider keeps the outbox alone, and the webhook provider
sends only when its live switch is on, which needs the operator's authorization.

    ACRE_INTEGRATION_NOTIFY         outbox (the default) | webhook
    ACRE_INTEGRATION_NOTIFY_URL     the webhook's address (http or https)
    ACRE_INTEGRATION_NOTIFY_SECRET  the key its body is signed with (HMAC-SHA256, header X-Acre-Signature)
    ACRE_INTEGRATION_NOTIFY_LIVE    on: the webhook provider may send; anything else: it records what it would send
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import urllib.request
from typing import Callable, Protocol

PROVIDERS = ("outbox", "webhook")


class Provider(Protocol):
    name: str

    def deliver(self, notice: dict) -> str:
        """Hand on one notice; the answer says what became of it, in words."""
        ...


class Outbox:
    """Keeps the notice in the workspace's outbox, where the page lists it, and sends nothing."""
    name = "outbox"

    def deliver(self, notice: dict) -> str:
        return "kept in the outbox; nothing sent"


class Webhook:
    """Posts the notice as signed JSON to one address, and only when the live switch is on."""
    name = "webhook"

    def __init__(self, url: str | None, secret: str | None, live: bool,
                 opener: Callable = urllib.request.urlopen) -> None:
        self.url, self.secret, self.live, self.opener = url, secret, live, opener

    def deliver(self, notice: dict) -> str:
        if not self.url or not self.url.startswith(("http://", "https://")):
            return "not sent: no webhook address is set"
        if not self.live:
            return "not sent: live sending is off (ACRE_INTEGRATION_NOTIFY_LIVE)"
        body = json.dumps(notice, sort_keys=True).encode()
        headers = {"Content-Type": "application/json", "User-Agent": "acre-integration-notices"}
        if self.secret:
            headers["X-Acre-Signature"] = "sha256=" + hmac.new(self.secret.encode(), body, hashlib.sha256).hexdigest()
        req = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        try:
            with self.opener(req, timeout=10) as r:
                return f"sent: the webhook answered {r.status}"
        except Exception as exc:                                     # noqa: BLE001 — the outbox keeps it
            return f"not sent: {type(exc).__name__}"


def provider() -> Provider:
    """The provider the deployment names; anything unknown is the outbox."""
    name = (os.environ.get("ACRE_INTEGRATION_NOTIFY") or "outbox").strip().lower()
    if name == "webhook":
        return Webhook(os.environ.get("ACRE_INTEGRATION_NOTIFY_URL"), os.environ.get("ACRE_INTEGRATION_NOTIFY_SECRET"),
                       (os.environ.get("ACRE_INTEGRATION_NOTIFY_LIVE") or "").strip().lower() == "on")
    return Outbox()


def digest(kind: str, target_id: int, change) -> str:
    """The same observed difference gives the same digest, so it is noticed once."""
    return hashlib.sha256(json.dumps([kind, target_id, change], sort_keys=True).encode()).hexdigest()


def saved_summary(uid: str, since: str | None, changes: list[dict]) -> str:
    what = ", ".join(c["what"] for c in changes[:5]) + (f" and {len(changes) - 5} more" if len(changes) > 5 else "")
    n = len(changes)
    return f"{uid}: {n} fact{'s' if n != 1 else ''} of its records changed since the snapshot of {since}: {what}"


def search_summary(name: str, entered: list[str], left: list[str]) -> str:
    def k(n: int) -> str:
        return f"{n} tract{'s' if n != 1 else ''}"
    return f"{name}: {k(len(entered))} entered and {k(len(left))} left its matches since it was acknowledged"
