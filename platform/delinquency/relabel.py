#!/usr/bin/env python3
"""
relabel — recover what a county CALLS each file it publishes.

WHY. The sweep collected candidate files two ways. Links it could render came
with the county's own words attached ("2025 Certified Appraisal Roll - Real
Property Data Export Files"), and those classify cleanly. The rest were
scraped out of page source as bare hrefs and recorded with the placeholder
"(from page source, not a rendered link)", so all that survived was a
filename. "2025-Gaines-Real-Certified.zip" cannot be placed from its name;
the sentence the county wrote next to it places it immediately.

That gap was costing real counties. Gaines, Delta, Garza, Camp and Andrews
were all sitting in the review queue over files their own pages describe in
full.

So this re-reads the pages the sweep already fetched, parses them properly
instead of by regex, and attaches each link's real anchor text to the file
record. It changes no status by itself: it gives filekind and the classifier
something true to read, and it records where the words came from.

WHAT IT WILL NOT DO. It never invents a label. A file whose anchor carries no
text keeps the placeholder and stays unplaceable, which keeps its county in
the queue for a person. And it only reads pages already in the county's
`fetched` list — this is a re-read of work already done, not a new crawl.
"""
from __future__ import annotations
import os, re, sys
from html.parser import HTMLParser
from urllib.parse import urljoin, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

PLACEHOLDER = "(from page source, not a rendered link)"
WS = re.compile(r"\s+")
# A label has to be a label. Three or four hundred characters of swallowed
# menu is not what the county calls one file.
MAX_LABEL = 160


class Anchors(HTMLParser):
    """href -> the text inside that anchor. Nested markup is flattened; an
    anchor that contains only an image or an icon yields nothing, which is the
    correct answer for it."""

    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base, self.out, self._stack = base, {}, []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        href = dict(attrs).get("href")
        self._stack.append([urljoin(self.base, href) if href else None, []])

    def handle_data(self, data):
        if self._stack:
            self._stack[-1][1].append(data)

    def handle_endtag(self, tag):
        if tag != "a" or not self._stack:
            return
        href, parts = self._stack.pop()
        text = WS.sub(" ", "".join(parts)).strip()
        # An anchor nested in another anchor (malformed pages do this) gives
        # its text to the outer one too, which is how the outer swallows a
        # whole menu. Keep the innermost, non-empty label.
        if href and text and (href not in self.out or len(text) < len(self.out[href])):
            self.out[href] = text[:MAX_LABEL]


def labels(url: str, body: str) -> dict:
    p = Anchors(url)
    try:
        p.feed(body)
    except Exception:                                        # noqa: BLE001
        pass                       # a broken page yields whatever it parsed
    return p.out


def _same(a: str, b: str) -> bool:
    """Two URLs naming the same file. Hosts rewrite escaping and drop the
    scheme's www, so compare on the unescaped tail."""
    if a == b:
        return True
    ta, tb = unquote(a).split("?")[0], unquote(b).split("?")[0]
    return ta == tb or (ta.rsplit("/", 1)[-1] == tb.rsplit("/", 1)[-1] and ta and tb)


def county(lead: dict, get=None, maxpages: int = 40) -> int:
    """Attach real labels to this county's unlabelled files. Returns how many
    files gained one."""
    import discover as DSC
    get = get or DSC.get
    want = [f for f in (lead.get("files") or [])
            if not (f.get("text") or "").strip() or f.get("text") == PLACEHOLDER]
    if not want:
        return 0
    found = 0
    for page in (lead.get("fetched") or [])[:maxpages]:
        if not want:
            break
        st, body, final = get(page)
        if st != 200 or not body:
            continue
        got = labels(final or page, body)
        for f in list(want):
            for href, text in got.items():
                if _same(href, f["url"]):
                    f["text"] = text
                    f["text_source"] = page
                    want.remove(f)
                    found += 1
                    break
    return found


def main(argv: list) -> int:
    import discover as DSC
    only = [a for a in argv if not a.startswith("-")]
    leads = DSC.load()
    names = only or sorted(leads)
    total = 0
    for n in names:
        lead = leads.get(n)
        if not lead:
            print(f"{n:<16} not in the leads file")
            continue
        got = county(lead)
        total += got
        if got:
            print(f"{n:<16} {got} file(s) gained the county's own words")
            DSC.save({n: lead})
    print(f"\n{total} file(s) relabelled across {len(names)} counties")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
