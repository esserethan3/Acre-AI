"""A second factor at sign-in: time-based one-time codes (RFC 6238) on the
standard library.

A person turns it on under Settings: the portal makes a secret, the person
adds it to any authenticator app, and the first code from the app turns the
factor on. From then on a sign-in needs the password and the current code.
A code is accepted once — the counter it came from is kept and anything at
or before it is refused — and one thirty-second step of drift either side is
allowed. Turning it off takes the password; an admin can reset a locked-out
colleague from the Team page.
"""
from __future__ import annotations
import base64, hashlib, hmac, secrets, struct, time, urllib.parse

STEP = 30            # seconds a code lives (the RFC's default)
DIGITS = 6
WINDOW = 1           # steps either side of now accepted, for a phone's clock
ISSUER = "Acre"


def new_secret() -> str:
    """A fresh base32 secret — 20 random bytes, the size the RFC recommends for SHA-1."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def _key(secret: str) -> bytes:
    s = "".join(secret.split()).upper()
    return base64.b32decode(s + "=" * (-len(s) % 8), casefold=True)


def code_at(secret: str, counter: int, digits: int = DIGITS) -> str:
    """The code for one counter (HOTP, RFC 4226, with SHA-1)."""
    mac = hmac.new(_key(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    o = mac[-1] & 0x0F
    n = (struct.unpack(">I", mac[o:o + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(n).zfill(digits)


def counter_at(t: float | None = None) -> int:
    return int((time.time() if t is None else t) // STEP)


def code(secret: str, t: float | None = None) -> str:
    """The code an authenticator shows at time t (now by default)."""
    return code_at(secret, counter_at(t))


def verify(secret: str, given: str | None, t: float | None = None, last: int | None = None) -> int | None:
    """The counter the code matches within the window, or None.

    A counter at or before `last` — the last one accepted for this person —
    is refused, so a code that has signed someone in once cannot again.
    """
    digits = "".join(ch for ch in str(given or "") if ch.isdigit())
    if not secret or len(digits) != DIGITS:
        return None
    now = counter_at(t)
    for c in range(now - WINDOW, now + WINDOW + 1):
        if hmac.compare_digest(code_at(secret, c), digits):
            return None if (last is not None and c <= last) else c
    return None


def uri(secret: str, email: str, issuer: str = ISSUER) -> str:
    """The otpauth link an authenticator app reads (as a QR code or typed)."""
    label = urllib.parse.quote(f"{issuer}:{email}", safe=":@")
    return f"otpauth://totp/{label}?secret={secret}&issuer={urllib.parse.quote(issuer)}&algorithm=SHA1&digits={DIGITS}&period={STEP}"
