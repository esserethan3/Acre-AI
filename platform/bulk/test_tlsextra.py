"""The missing-intermediates file and tlsextra.py: what they hold, and that they loosen nothing.

    python3 platform/bulk/test_tlsextra.py

Offline: certificates are read with the openssl command (on every GitHub runner and here); no server is contacted.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tlsextra                                                      # noqa: E402

FAILS: list[str] = []
SOON_DAYS = 30


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def openssl(*args: str, data: bytes | None = None) -> str:
    r = subprocess.run(["openssl", *args], input=data, capture_output=True, check=False)
    return (r.stdout + r.stderr).decode("utf-8", "replace")


def field(info: str, name: str) -> str:
    """One "name=value" line of openssl's output; a missing line is a failure, not a crash."""
    m = re.search(rf"{name}=(.+)", info)
    if m is None:
        check(f"openssl gives the certificate's {name}", False, info)
        return ""
    return m.group(1).strip()


def certs(path: str) -> list[bytes]:
    text = open(path, "rb").read()
    return re.findall(rb"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----\n?", text, re.S)


def main() -> int:
    import certifi
    print("missing intermediates (platform/certs/missing_intermediates.pem)")
    blocks = certs(tlsextra.EXTRA)
    check("the file holds at least one certificate", len(blocks) >= 1)
    today = _dt.datetime.now(_dt.timezone.utc)
    for pem in blocks:
        info = openssl("x509", "-noout", "-subject", "-issuer", "-enddate", "-ext", "basicConstraints", data=pem)
        subj, iss, end = (field(info, k) for k in ("subject", "issuer", "notAfter"))
        when = _dt.datetime.strptime(end, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=_dt.timezone.utc)
        check(f"{subj}: a CA certificate (CA:TRUE)", "CA:TRUE" in info, info)
        check(f"{subj}: not a root (its issuer is another certificate)", subj != iss, iss)
        check(f"{subj}: in date for {SOON_DAYS} days more (ends {when:%Y-%m-%d}; replace or remove it before then)",
              when - today > _dt.timedelta(days=SOON_DAYS))
        with tempfile.NamedTemporaryFile("wb", suffix=".pem", delete=False) as fh:
            fh.write(pem)
        out = openssl("verify", "-CAfile", certifi.where(), fh.name)
        os.unlink(fh.name)
        check(f"{subj}: signed by a root in certifi's bundle, the one requests uses on GitHub's runner", ": OK" in out, out)

    print("tlsextra.py")
    b = tlsextra.bundle()
    text = open(b, "rb").read()
    check("bundle() holds the default bundle, then the intermediates",
          text.startswith(open(tlsextra.default_bundle(), "rb").read().rstrip(b"\n")) and all(p in text for p in blocks))
    # bundle()'s file lived on after its process, one a run (2026-11-12): it is there while the process runs, and gone
    # once it has exited.
    child = subprocess.run([sys.executable, "-I", "-c",
                            "import os, sys; sys.path.insert(0, sys.argv[1]); import tlsextra; "
                            "p = tlsextra.bundle(); print(p, os.path.getsize(p) > 0, flush=True)",
                            os.path.dirname(os.path.abspath(tlsextra.__file__))],
                           capture_output=True, text=True, check=False)
    said = child.stdout.split()
    check("a process's bundle() file is there while it runs and gone once it has exited",
          child.returncode == 0 and len(said) == 2 and said[1] == "True"
          and os.path.basename(said[0]).startswith("acre-ca-") and not os.path.exists(said[0]),
          f"exit {child.returncode}: {child.stdout!r} {child.stderr[-300:]!r}")
    try:
        ctx = tlsextra.context()
        check("context() verifies certificates and host names", ctx.verify_mode.name == "CERT_REQUIRED" and ctx.check_hostname)
    except Exception as e:                                           # noqa: BLE001
        check("context() loads", False, repr(e))
    s = tlsextra.session()
    old = os.environ.get("REQUESTS_CA_BUNDLE")
    os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()
    try:
        got = s.merge_environment_settings("https://www3.twdb.texas.gov/", {}, False, None, None)["verify"]
        check("a session keeps its own bundle where REQUESTS_CA_BUNDLE is set", got == b, str(got))
        got = s.merge_environment_settings("https://www3.twdb.texas.gov/", {}, False, "/x.pem", None)["verify"]
        check("a request's own verify still wins", got == "/x.pem", str(got))
    finally:
        if old is None:
            os.environ.pop("REQUESTS_CA_BUNDLE", None)
        else:
            os.environ["REQUESTS_CA_BUNDLE"] = old
    src = open(tlsextra.__file__, encoding="utf-8").read()
    check("nothing in tlsextra.py switches verification off",
          not re.search(r"verify\s*=\s*False|CERT_NONE|check_hostname\s*=\s*False|_create_unverified_context", src))

    # Two of the report viewer's subclasses (build_water_use_sources.py, build_entity_pumpage.py) kept a plain
    # requests.Session() when the first four callers moved to tlsextra, and the twdb runner-parity run failed on the
    # first of them (2026-11-09). A module that names TWDB's www3 server, or builds on build_gw_pumpage's viewer, and
    # opens a connection, opens it through tlsextra and never through a plain session, requests.get/post or urlopen.
    print("the callers of TWDB's www3 server")
    platform = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    reaches = re.compile(r"www3\.twdb\.texas\.gov|_pump\.BASE")
    opens = re.compile(r"\brequests\b|urlopen")
    plain = re.compile(r"requests\.Session\(\)|requests\.(?:get|post)\(|urlopen\(")
    found, bad = [], []
    for dirpath, dirs, files in os.walk(platform):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in sorted(files):
            p = os.path.join(dirpath, f)
            if not f.endswith(".py") or f.startswith("test_") or os.path.samefile(p, tlsextra.__file__):
                continue
            text = open(p, encoding="utf-8", errors="replace").read()
            if reaches.search(text) and opens.search(text):
                found.append(os.path.relpath(p, platform))
                if plain.search(text) or "tlsextra.session()" not in text:
                    bad.append(found[-1])
    check(f"each of the {len(found)} modules that reach it opens its session through tlsextra.session()",
          len(found) >= 6 and not bad, f"plain connections in {bad}" if bad else f"only {found}")
    print(f"{len(FAILS)} failed" if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
