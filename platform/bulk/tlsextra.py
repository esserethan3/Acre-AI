"""Verify servers that leave an intermediate certificate out of their chain, with verification still on.

A server should send its own certificate and the intermediate that links it to a trusted root. Some send only their
own (TWDB's www3.twdb.texas.gov, found on 2026-11-08: its certificate of 2026-10-13 twice and no intermediate), and
Python, curl and requests then fail with "unable to get local issuer certificate", where a browser fetches the missing
piece itself.
platform/certs/missing_intermediates.pem holds the missing intermediates, each the CA's own published certificate; a
chain through one must still end at a root of the ordinary trust store, so nothing here trusts a server that the
ordinary store would not, once the server's chain is whole.

    session = tlsextra.session()      # a requests.Session that verifies against the ordinary bundle plus these
    ctx = tlsextra.context()          # an ssl.SSLContext the same way, for urllib

Never a way to switch verification off: nothing here turns it off, and test_tlsextra.py fails if anything ever does.
"""
from __future__ import annotations

import functools
import os
import ssl
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXTRA = os.path.join(ROOT, "platform", "certs", "missing_intermediates.pem")


def default_bundle() -> str:
    """The CA bundle requests would use: REQUESTS_CA_BUNDLE, else CURL_CA_BUNDLE, else certifi's."""
    for var in ("REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
        path = os.environ.get(var)
        if path and os.path.exists(path):
            return path
    import certifi
    return certifi.where()


@functools.lru_cache(maxsize=1)
def bundle() -> str:
    """A file holding the default bundle followed by the missing intermediates; written once a process."""
    with open(default_bundle(), "rb") as fh:
        base = fh.read()
    with open(EXTRA, "rb") as fh:
        extra = fh.read()
    fd, path = tempfile.mkstemp(prefix="acre-ca-", suffix=".pem")
    with os.fdopen(fd, "wb") as fh:
        fh.write(base.rstrip(b"\n") + b"\n" + extra)
    return path


def context() -> ssl.SSLContext:
    """The ordinary default context (system store, SSL_CERT_FILE and SSL_CERT_DIR honoured) plus the intermediates."""
    ctx = ssl.create_default_context()
    path = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    if path and os.path.exists(path):
        ctx.load_verify_locations(cafile=path)
    ctx.load_verify_locations(cafile=EXTRA)
    return ctx


def session():
    """A requests.Session verifying against bundle().

    requests lets REQUESTS_CA_BUNDLE (or CURL_CA_BUNDLE) override a session's own verify for every request that does not
    pass one, so a plain Session would drop the intermediates wherever that variable is set. This one keeps its own
    bundle, which already holds everything that variable's file holds, and still takes its proxies from the environment.
    """
    import requests

    class _Session(requests.Session):
        def merge_environment_settings(self, url, proxies, stream, verify, cert):
            settings = super().merge_environment_settings(url, proxies, stream, verify, cert)
            if verify is None or verify is True:
                settings["verify"] = self.verify
            return settings

    s = _Session()
    s.verify = bundle()
    return s
