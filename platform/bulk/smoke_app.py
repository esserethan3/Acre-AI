#!/usr/bin/env python3
"""
smoke_app — load the real map in a real browser and prove it renders.

    python3 platform/bulk/smoke_app.py

The test suites check that the app's JavaScript PARSES. Parsing is not
running: a page can parse perfectly and still show nothing because a fetch
404s, a manifest key is misspelled, or a runtime error kills boot(). Nothing
in this repo caught that class until this script, because the exports look
correct on disk either way.

So: serve platform/app on a scratch port, drive headless Chromium at it,
dump the rendered DOM, and assert what a user would actually see —

  * both manifests merged into the dataset dropdown (scored AND leads)
  * the ranked list populated with real rows
  * no dataset advertising more leads than its geojson contains

Chromium ships with this environment (PLAYWRIGHT_BROWSERS_PATH); if it is
absent the script says so and exits 0, because a smoke test that cannot run
must not masquerade as one that passed.

Slow (~15s) and needs a browser, so it is deliberately NOT part of
test_tx_map — run it before shipping a change to app/index.html.
"""

from __future__ import annotations
import glob, http.server, json, os, re, shutil, socketserver, subprocess
import sys, tempfile, threading

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP = os.path.join(ROOT, "platform", "app")
PORT = 8099
BUDGET_MS = 12000

_fails: list[str] = []


def check(cond: bool, label: str) -> None:
    print(f"  {'ok  ' if cond else 'FAIL'}  {label}")
    if not cond:
        _fails.append(label)


def _chromium() -> str | None:
    for pat in ("/opt/pw-browsers/chromium-*/chrome-linux/chrome",
                "/opt/pw-browsers/chromium_headless_shell-*/chrome-linux/*"):
        for p in sorted(glob.glob(pat), reverse=True):
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return p
    return shutil.which("chromium") or shutil.which("google-chrome")


def _serve() -> socketserver.TCPServer:
    def handler(*a, **k):
        return http.server.SimpleHTTPRequestHandler(*a, directory=APP, **k)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main() -> None:
    chrome = _chromium()
    if not chrome:
        print("skip: no Chromium available to render the app")
        return
    srv = _serve()
    try:
        with tempfile.TemporaryDirectory() as prof:
            r = subprocess.run(
                [chrome, "--headless", "--disable-gpu", "--no-sandbox",
                 "--enable-unsafe-swiftshader", f"--user-data-dir={prof}",
                 f"--virtual-time-budget={BUDGET_MS}", "--dump-dom",
                 f"http://127.0.0.1:{PORT}/index.html"],
                capture_output=True, text=True, timeout=120)
        dom = r.stdout
    finally:
        srv.shutdown()

    print("app smoke")
    check(len(dom) > 5000, f"the page rendered ({len(dom):,} bytes of DOM)")
    # NOTE: option tags share lines, so count MATCHES, never lines. Counting
    # lines here reported 8 datasets where 29 had rendered.
    opts = re.findall(r'<option value="([^"]+)"[^>]*>([^<]*)', dom)
    keys = {k for k, _ in opts}

    for man, kind in (("datasets.json", "scored"), ("leads.json", "leads")):
        path = os.path.join(APP, man)
        if not os.path.exists(path):
            print(f"  --    {man} absent, nothing to merge")
            continue
        with open(path, encoding="utf-8") as fh:
            entries = json.load(fh)
        missing = [e["key"] for e in entries if e["key"] not in keys]
        check(not missing,
              f"every {kind} dataset reached the dropdown "
              f"({len(entries)} in {man}; missing: {missing[:3]})")

    rows = len(re.findall(r'class="item"', dom))
    check(rows > 0, f"the ranked list rendered {rows} rows")

    # a label that overstates its own layer is how a demo dies on stage
    over = []
    for key, label in opts:
        m = re.search(r"\((\d[\d,]*)\)\s*$", label)
        if not m:
            continue
        claimed = int(m.group(1).replace(",", ""))
        for cand in (f"{key}.geojson", f"scored_{key}.geojson"):
            p = os.path.join(APP, cand)
            if os.path.exists(p):
                with open(p, encoding="utf-8") as fh:
                    actual = len(json.load(fh).get("features", []))
                if claimed > actual:
                    over.append(f"{key}: says {claimed}, has {actual}")
                break
    check(not over, f"no dataset advertises more than it holds ({over[:2]})")

    print()
    if _fails:
        print(f"{len(_fails)} FAILED")
        sys.exit(1)
    print("app smoke passed")


if __name__ == "__main__":
    main()
