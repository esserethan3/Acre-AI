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

A CONNECTION THAT DOES NOT OPEN IS TRIED AGAIN (2026-11-11). The session's requests go through a report viewer, several
to a year, and a refused connection on any of them stopped the job. A connection that is refused or does not open is
tried again, three more times at most (round 6's network rule): nothing has been sent by then, so nothing is repeated.
An answer of any status is taken as it comes, a 403 or a 407 with the rest, and a request cut after it was sent is not
sent again.

THE COMBINED FILE GOES WHEN THE PROCESS DOES (2026-11-12). bundle() writes its file once a process and nothing removed
it, so every run left one in the temporary directory (92 of them, 190 KB each, on the machine where this was found). It
is removed when the process exits. Its name stays one mkstemp makes up: a fixed name in a shared temporary directory is
one another account could create first, with a certificate of its own in it.
"""
from __future__ import annotations

import atexit
import functools
import os
import ssl
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXTRA = os.path.join(ROOT, "platform", "certs", "missing_intermediates.pem")
CONNECT_RETRIES = 3                 # a connection that does not open is tried again this many times, no more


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
    """A file holding the default bundle, then the missing intermediates: written once a process, gone at its exit."""
    with open(default_bundle(), "rb") as fh:
        base = fh.read()
    with open(EXTRA, "rb") as fh:
        extra = fh.read()
    fd, path = tempfile.mkstemp(prefix="acre-ca-", suffix=".pem")
    atexit.register(_remove, path)
    with os.fdopen(fd, "wb") as fh:
        fh.write(base.rstrip(b"\n") + b"\n" + extra)
    return path


def _remove(path: str) -> None:
    """bundle()'s file, at the process's exit; one already gone is no error."""
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


def context() -> ssl.SSLContext:
    """The ordinary default context (system store, SSL_CERT_FILE and SSL_CERT_DIR honoured) plus the intermediates."""
    ctx = ssl.create_default_context()
    path = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    if path and os.path.exists(path):
        ctx.load_verify_locations(cafile=path)
    ctx.load_verify_locations(cafile=EXTRA)
    return ctx


def session(backoff: float = 2.0):
    """A requests.Session verifying against bundle(), that tries a connection again when it does not open.

    requests lets REQUESTS_CA_BUNDLE (or CURL_CA_BUNDLE) override a session's own verify for every request that does not
    pass one, so a plain Session would drop the intermediates wherever that variable is set. This one keeps its own
    bundle, which already holds everything that variable's file holds, and still takes its proxies from the environment.

    A refused connection, or one that does not open, is tried CONNECT_RETRIES more times, `backoff` seconds before the
    first retry and doubled each time. Nothing else is retried: not a status, and not a request already sent.
    """
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry

    class _Session(requests.Session):
        def merge_environment_settings(self, url, proxies, stream, verify, cert):
            settings = super().merge_environment_settings(url, proxies, stream, verify, cert)
            if verify is None or verify is True:
                settings["verify"] = self.verify
            return settings

    s = _Session()
    s.verify = bundle()
    for scheme in ("https://", "http://"):
        s.mount(scheme, HTTPAdapter(max_retries=Retry(total=CONNECT_RETRIES, connect=CONNECT_RETRIES, read=0, status=0, other=0,
                                                      backoff_factor=backoff)))
    return s
