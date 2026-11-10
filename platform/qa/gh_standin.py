#!/usr/bin/env python3
"""A stand-in for the gh CLI, enough for platform/refresh.sh under driver_cases.sh: `gh api .../compare/BASE...HEAD`
(answered from the stand-in origin's own history), and `gh pr list|create|edit` (kept in a JSON ledger, SIM_ROOT/prs.json).
SIM_GH_FAIL=1 makes every call fail, as GitHub's API being down would."""
import json
import os
import subprocess
import sys
from typing import cast

T = os.environ["SIM_ROOT"]
LEDGER = os.path.join(T, "prs.json")
a = sys.argv[1:]
with open(os.path.join(T, "gh.log"), "a", encoding="utf-8") as fh:
    fh.write(" ".join(a) + "\n")
prs = json.load(open(LEDGER, encoding="utf-8")) if os.path.exists(LEDGER) else []


def opt(k, d=None):
    return a[a.index(k) + 1] if k in a else d


def save():
    with open(LEDGER, "w", encoding="utf-8") as fh:
        json.dump(prs, fh, indent=1)


if os.environ.get("SIM_GH_FAIL") == "1":
    sys.stderr.write("gh: HTTP 502\n")
    sys.exit(1)
if a[:1] == ["api"]:
    base, head = a[1].split("/compare/", 1)[1].split("...", 1)
    out = subprocess.run(["git", "--git-dir", os.path.join(T, "origin.git"), "log", "--format=%ae", f"{base}..{head}"],
                         capture_output=True, text=True, check=True).stdout
    sys.stdout.write(out)
    sys.exit(0)
if a[:2] == ["pr", "list"]:
    m = [p for p in prs if p["head"] == opt("--head") and p["base"] == opt("--base") and p["state"] == "open"]
    print(m[0]["number"] if m else "")
    sys.exit(0)
if a[:2] == ["pr", "create"]:
    n = len(prs) + 1
    prs.append({"number": n, "head": opt("--head"), "base": opt("--base"), "state": "open", "title": opt("--title"),
                "body": open(cast(str, opt("--body-file")), encoding="utf-8").read(), "edits": 0})
    save()
    print(f"https://example.invalid/pull/{n}")
    sys.exit(0)
if a[:2] == ["pr", "edit"]:
    p = next(p for p in prs if p["number"] == int(a[2]))
    p["body"] = open(cast(str, opt("--body-file")), encoding="utf-8").read()
    p["edits"] += 1
    save()
    sys.exit(0)
sys.stderr.write("gh stand-in: unhandled " + " ".join(a) + "\n")
sys.exit(3)
