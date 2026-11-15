#!/usr/bin/env python3
"""Log a reply to one of the 34 water records requests (round 7, step 65): its date, kind and any fee in the request's
own log, and each attachment's name, size and sha256 in reply_attachments.csv.

    python3 records_requests/water/log_reply.py --log frac24 --n 3 --received 2026-11-12 --kind estimate \\
        --fee 45.00 --note "itemized estimate; acceptance drafted in the thread for Ethan" [FILE ...] \\
        [--name-not-kept FILE ...]
    python3 records_requests/water/log_reply.py --self-test

THE RECORDS stay in Gmail, and in the git-ignored folder records_requests/water/replies/ while they are worked on (save
each attachment there first, under replies/<log>_<n>/). The repository keeps only this log and the stores built from
the records (the routes are in REPLIES.md).

LOGS: oil_set (oil_set_reply_log.csv), frac24 (frac24_reply_log.csv), tceq (tceq_reclaimed_request_log.csv),
registers (registers_reply_log.csv); --n is the row's n.
KINDS: records, partial, estimate, clarification, no_records, ag_ruling (the office asked the Attorney General for a
ruling), and acknowledged (the office confirmed receipt and nothing more). A second reply to the same request adds its
kind and note after the first, never over it. An acknowledgement is noted with its date but does not fill
reply_received, which is the first ANSWER's date: a request that has only been acknowledged by its due date still gets
the follow-up (REPLIES.md).

NO PERSON'S NAME OR PERSONAL ADDRESS is stored: a note names the office ("the District's office"), not who signed, and a
note or an attachment name holding an e-mail address is refused, to be renamed or reworded first. An attachment whose
file name names a person (an invoice made out to the requester, say) is given with --name-not-kept FILE instead: it is
logged by its size and sha256 alone, and its row says NAME_NOT_KEPT where the name would be.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = {"oil_set": "oil_set_reply_log.csv", "frac24": "frac24_reply_log.csv", "tceq": "tceq_reclaimed_request_log.csv",
        "registers": "registers_reply_log.csv"}                    # round 10, step 88: the permit-register letters, n 35 to 70
KINDS = ("records", "partial", "estimate", "clarification", "no_records", "ag_ruling", "acknowledged")
ATTACH = "reply_attachments.csv"
ATTACH_COLS = ["log", "n", "office", "received", "kind", "attachment", "bytes", "sha256", "saved_under"]
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
NAME_NOT_KEPT = "(not kept: the file name names a person)"


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _rows(path: str) -> tuple[list[str], list[dict]]:
    with open(path, encoding="utf-8", newline="") as fh:
        r = csv.DictReader(fh)
        return list(r.fieldnames or []), list(r)


def _write(path: str, cols: list[str], rows: list[dict]) -> None:
    """Rewrite the log keeping the line ending it already has: frac24_reply_log.csv was written with CRLF and the
    others with LF, so a reply changes only its own row."""
    eol = "\n"
    if os.path.exists(path):
        with open(path, "rb") as fh:
            eol = "\r\n" if b"\r\n" in fh.readline() else "\n"
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator=eol)
    w.writeheader()
    w.writerows(rows)
    with open(path + ".tmp", "w", encoding="utf-8", newline="") as fh:
        fh.write(buf.getvalue())
    os.replace(path + ".tmp", path)


def log_reply(base: str, log: str, n: int, received: str, kind: str, fee: str | None, note: str | None,
              files: list[str], names_not_kept: list[str] | tuple[str, ...] = ()) -> dict:
    """Record the reply in its log and its attachments in reply_attachments.csv; return the log's row as written. A file
    in names_not_kept, which must be among files, is recorded without its name."""
    if log not in LOGS:
        raise SystemExit(f"--log must be one of {', '.join(LOGS)}")
    if kind not in KINDS:
        raise SystemExit(f"--kind must be one of {', '.join(KINDS)}")
    dt.date.fromisoformat(received)
    hide = {os.path.realpath(f) for f in names_not_kept}
    if not hide <= {os.path.realpath(f) for f in files}:
        raise SystemExit("a file whose name is not kept must be one of the files logged")
    for text in [note or ""] + [os.path.basename(f) for f in files if os.path.realpath(f) not in hide]:
        if EMAIL.search(text):
            raise SystemExit(f"an e-mail address in {text!r}: no person's address is stored; reword or rename it first")
    replies = os.path.realpath(os.path.join(base, "replies"))
    for f in files:
        if not os.path.realpath(f).startswith(replies + os.sep):
            raise SystemExit(f"{f}: save attachments under {os.path.relpath(replies, base)}/ first (git-ignored), then log them")
        if not os.path.isfile(f):
            raise SystemExit(f"{f}: no such file")
    path = os.path.join(base, LOGS[log])
    cols, rows = _rows(path)
    row = next((r for r in rows if str(r.get("n")) == str(n)), None)
    if row is None:
        raise SystemExit(f"no row n={n} in {LOGS[log]}")
    if not (row.get("sent") or "").strip():
        raise SystemExit(f"row n={n} of {LOGS[log]} was never sent; nothing to log a reply to")
    if kind != "acknowledged" and not (row.get("reply_received") or "").strip():
        row["reply_received"] = received        # the first answer's date; an acknowledgement is not one
    row["reply_kind"] = "; ".join(x for x in ((row.get("reply_kind") or "").strip(), kind) if x)
    if fee:
        row["fee_quoted"] = "; ".join(x for x in ((row.get("fee_quoted") or "").strip(), fee) if x)
    add = (f"acknowledged {received}" if kind == "acknowledged" else f"reply {received} ({kind})") + (f": {note}" if note else "") + (f"; {len(files)} attachment(s) logged in {ATTACH}" if files else "")
    row["notes"] = "; ".join(x for x in ((row.get("notes") or "").strip(), add) if x)
    _write(path, cols, rows)
    apath = os.path.join(base, ATTACH)
    acols, arows = _rows(apath) if os.path.exists(apath) else (ATTACH_COLS, [])
    office = row.get("district") or row.get("recipient") or ""
    for f in files:
        arows.append({"log": log, "n": str(n), "office": office, "received": received, "kind": kind,
                      "attachment": NAME_NOT_KEPT if os.path.realpath(f) in hide else os.path.basename(f),
                      "bytes": str(os.path.getsize(f)), "sha256": sha256(f),
                      "saved_under": os.path.relpath(os.path.dirname(os.path.realpath(f)), base)})
    _write(apath, acols, arows)
    return row


def self_test() -> int:
    """A reply logged into a copy of the frac24 log, with one attachment; the real logs are not touched."""
    t = tempfile.mkdtemp(prefix="log_reply_")
    try:
        shutil.copy(os.path.join(HERE, LOGS["frac24"]), os.path.join(t, LOGS["frac24"]))
        cols, rows = _rows(os.path.join(t, LOGS["frac24"]))
        n, m = int(rows[0]["n"]), int(rows[1]["n"])                     # the log's first two requests
        for r in rows[:2]:                                              # as if neither had a reply yet, whatever the real log holds
            r.update(reply_received="", reply_kind="", fee_quoted="")
        _write(os.path.join(t, LOGS["frac24"]), cols, rows)
        os.makedirs(os.path.join(t, "replies", f"frac24_{n}"))
        f = os.path.join(t, "replies", f"frac24_{n}", "estimate.pdf")
        with open(f, "wb") as fh:
            fh.write(b"%PDF-1.4 test")
        row = log_reply(t, "frac24", n, "2026-11-12", "estimate", "45.00", "itemized estimate", [f])
        a = _rows(os.path.join(t, ATTACH))[1]
        ok = (row["reply_received"] == "2026-11-12" and row["reply_kind"] == "estimate" and row["fee_quoted"] == "45.00"
              and a[0]["sha256"] == hashlib.sha256(b"%PDF-1.4 test").hexdigest() and a[0]["bytes"] == "13"
              and a[0]["saved_under"] == os.path.join("replies", f"frac24_{n}"))
        row2 = log_reply(t, "frac24", n, "2026-11-20", "records", None, "the records", [])
        ok = ok and row2["reply_received"] == "2026-11-12" and row2["reply_kind"] == "estimate; records"
        # an acknowledgement is noted but is not an answer: reply_received stays empty until one comes
        ack = log_reply(t, "frac24", m, "2026-11-02", "acknowledged", None, "the District's office confirmed receipt", [])
        ok = ok and ack["reply_received"] == "" and ack["reply_kind"] == "acknowledged" and "acknowledged 2026-11-02" in ack["notes"]
        ack2 = log_reply(t, "frac24", m, "2026-11-10", "records", None, "the records", [])
        ok = ok and ack2["reply_received"] == "2026-11-10" and ack2["reply_kind"] == "acknowledged; records"
        # a file whose name names a person is logged by its size and sha256 alone: its name is nowhere in the record
        inv = os.path.join(t, "replies", f"frac24_{n}", "Invoice for Q Zyxwv.pdf")
        with open(inv, "wb") as fh:
            fh.write(b"%PDF-1.4 invoice")
        log_reply(t, "frac24", n, "2026-11-22", "estimate", "15.00", "an invoice", [inv], names_not_kept=[inv])
        a2 = _rows(os.path.join(t, ATTACH))[1][-1]
        rec = open(os.path.join(t, ATTACH), encoding="utf-8").read() + open(os.path.join(t, LOGS["frac24"]), encoding="utf-8").read()
        ok = ok and a2["attachment"] == NAME_NOT_KEPT and a2["sha256"] == hashlib.sha256(b"%PDF-1.4 invoice").hexdigest() \
            and "Zyxwv" not in rec
        # the log keeps its own line ending and changes in that one row only (frac24's is CRLF)
        before = open(os.path.join(HERE, LOGS["frac24"]), "rb").read().splitlines(keepends=True)
        after = open(os.path.join(t, LOGS["frac24"]), "rb").read().splitlines(keepends=True)
        ok = ok and len(before) == len(after) and sum(x != y for x, y in zip(before, after)) == 2 and all(
            x.endswith(b"\r\n") == before[0].endswith(b"\r\n") for x in after)
        for bad in (dict(kind="maybe"), dict(note="from someone@example.org"), dict(files=[os.path.join(t, "elsewhere.pdf")]),
                    dict(files=[f], hide=[inv])):
            try:
                log_reply(t, "frac24", n, "2026-11-21", bad.get("kind", "records"), None, bad.get("note"), bad.get("files", []),
                          names_not_kept=bad.get("hide", ()))
                ok = False
            except SystemExit:
                pass
        print("self-test", "passed" if ok else "FAILED")
        return 0 if ok else 1
    finally:
        shutil.rmtree(t, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", choices=sorted(LOGS))
    ap.add_argument("--n", type=int)
    ap.add_argument("--received")
    ap.add_argument("--kind", choices=KINDS)
    ap.add_argument("--fee")
    ap.add_argument("--note")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--name-not-kept", action="append", default=[], metavar="FILE",
                    help="an attachment whose file name names a person: logged by its size and sha256, without its name")
    ap.add_argument("files", nargs="*")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not (a.log and a.n and a.received and a.kind):
        ap.error("--log, --n, --received and --kind are needed")
    files = a.files + a.name_not_kept
    row = log_reply(HERE, a.log, a.n, a.received, a.kind, a.fee, a.note, files, names_not_kept=a.name_not_kept)
    print(f"{LOGS[a.log]} n={a.n}: received {row['reply_received']}, kind {row['reply_kind']}, fee {row.get('fee_quoted') or '-'}; "
          f"{len(files)} attachment(s) in {ATTACH}" + (f", {len(a.name_not_kept)} of them without its name" if a.name_not_kept else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
