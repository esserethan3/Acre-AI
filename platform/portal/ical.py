"""The open deadlines as a calendar feed.

One iCalendar document (RFC 5545) with an all-day event per open task that
has a date, for Outlook, Google Calendar or Apple Calendar to subscribe to
under a person's own link. An event carries the task's title, the parcel's
county and account, the project, the stage, the kind and the assignee, and
the site page's address — never a contact, an owner, a letter or a price.

The document is text: CRLF line ends, lines folded at 75 octets, the four
characters RFC 5545 escapes escaped. Nothing here reads the store; the
routes hand the rows in.
"""
from __future__ import annotations
import time

PRODID = "-//Acre//Portal//EN"
FOLD_AT = 75                      # octets per physical line, RFC 5545 §3.1
TTL = "PT1H"                      # what a calendar app is told about re-reading the feed

KIND_LABEL = {"follow_up": "Follow up", "send": "Send", "respond": "Respond", "earnest": "Earnest money", "feasibility": "Feasibility",
              "title": "Title", "survey": "Survey", "closing": "Closing", "custom": "Task"}


def escape(s) -> str:
    """A text value: backslash, semicolon, comma and line ends escaped as the format asks."""
    return str(s if s is not None else "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


def fold(line: str) -> str:
    """One content line folded so no physical line passes 75 octets, breaking on character bounds only."""
    out: list[str] = []; cur = ""; width = FOLD_AT
    for ch in line:
        b = len(ch.encode("utf-8"))
        if len(cur.encode("utf-8")) + b > width:
            out.append(cur); cur = " " + ch; width = FOLD_AT
        else:
            cur += ch
    out.append(cur)
    return "\r\n".join(out)


def date(ts: float) -> str:
    """The calendar day of an epoch time, in UTC, as the format's DATE (a due date is the end of that day, UTC)."""
    return time.strftime("%Y%m%d", time.gmtime(ts))


def stamp(ts: float) -> str:
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(ts))


def next_day(ymd: str) -> str:
    t = time.mktime(time.strptime(ymd, "%Y%m%d")) + 36 * 3600     # noon the next day, then its date: safe across a leap second or a DST edge
    return time.strftime("%Y%m%d", time.localtime(t))


def event(t: dict, base: str, slug: str, at: float) -> list[str]:
    """The VEVENT lines of one task row (id, title, county, apn, due_at, kind, project, stage, assignee, done_at)."""
    day = date(t["due_at"])
    where = f"{t.get('county') or ''} {t.get('apn') or ''}".strip()
    bits = [KIND_LABEL.get(t.get("kind") or "", "Task")]
    if t.get("project"):
        bits.append(str(t["project"]))
    if t.get("stage"):
        bits.append(str(t["stage"]))
    bits.append(f"assigned to {t['assignee']}" if t.get("assignee") else "unassigned")
    desc = " · ".join(bits) + (f"\n{base}/#/site/{t.get('county')}/{t.get('apn')}" if base and where else "")
    return ["BEGIN:VEVENT", f"UID:acre-task-{t['id']}@{slug or 'acre'}", f"DTSTAMP:{stamp(at)}", f"DTSTART;VALUE=DATE:{day}", f"DTEND;VALUE=DATE:{next_day(day)}",
            f"SUMMARY:{escape(t.get('title') or 'Task')}{(' — ' + escape(where)) if where else ''}", f"DESCRIPTION:{escape(desc)}",
            *([f"URL:{base}/#/site/{t.get('county')}/{t.get('apn')}"] if base and where else []), "CATEGORIES:Acre", "STATUS:CONFIRMED", "TRANSP:TRANSPARENT", "END:VEVENT"]


def feed(name: str, tasks: list[dict], base: str = "", slug: str = "", at: float | None = None) -> str:
    """The whole document for a calendar named `name` over the task rows given (those with a date; a done task or one without is skipped)."""
    at = at or time.time()
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{escape(name)}",
             f"X-PUBLISHED-TTL:{TTL}", f"REFRESH-INTERVAL;VALUE=DURATION:{TTL}"]
    for t in tasks:
        if t.get("due_at") and not t.get("done_at"):
            lines += event(t, base.rstrip("/"), slug, at)
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(ln) for ln in lines) + "\r\n"
