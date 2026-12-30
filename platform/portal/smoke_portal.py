#!/usr/bin/env python3
"""
smoke_portal — the portal's pages in a real browser: the app served by uvicorn
on the suite's two-parcel index, a demo workspace seeded through the API, and
headless Chromium driven over CDP through every page the rail lists — sign-in,
Home, AI Search (with the pipeline marks and their toggle), the Site
Intelligence page, the project board (with the bulk-move bar), Tasks, Digest,
Reports, Alerts, Knowledge, Data and Settings — with every uncaught script
error collected. The API suite cannot see a handler bound to the wrong page
or a route set during boot; this can. Then the same for the two presentations
(smoke_present.py), whose pages no other test opens.

    python3 platform/portal/smoke_portal.py

Skips (exit 0, one line) without the optional stack (duckdb, pyarrow, fastapi,
uvicorn), a Chromium or a node runtime — the pinned CI suite is not held to it;
the CI step installs the stack and the runner carries both browsers.
"""
from __future__ import annotations
import glob, http.cookiejar, io, json, os, re, shutil, signal, socket, sqlite3, subprocess, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request
from typing import Any
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk")); sys.path.insert(0, HERE); sys.path.insert(0, ROOT)


def skip(why: str) -> None:
    print(f"portal smoke skipped: {why}"); sys.exit(0)


try:
    import duckdb, pyarrow, fastapi, uvicorn                            # noqa: F401
except ImportError as e:
    skip(str(e))
os.environ.pop("ACRE_PRESENTATION", None)   # the ordinary portal's pages come first, whatever this shell is set to show
try:
    import test_portal as T                                             # sets the ACRE_* environment to a throwaway directory and builds the index on request
except SystemExit:
    skip("the portal suite's stack is not installed")
import smoke_app as SA                                                  # noqa: E402  — the app smoke's Chromium finder and target wait

NODE = shutil.which("node") or shutil.which("nodejs") or ""
CHROME = SA._chromium() or next((p for p in ["/opt/pw-browsers/chromium", *glob.glob("/opt/pw-browsers/chromium-*/chrome-linux/chrome")] if os.path.exists(p)), "")
if not NODE:
    skip("no node runtime for the CDP driver")
if not CHROME:
    skip("no Chromium on this host")

_fails = 0


def check(cond, msg: str) -> None:
    global _fails
    print(("  [PASS] " if cond else "  [FAIL] ") + msg)
    if not cond:
        _fails += 1


def wait_for_target(port: int, seconds: float = 60) -> str | None:
    """The page's CDP socket, polled without any proxy the environment names (the app smoke's poll honours one)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({})); end = time.time() + seconds
    while time.time() < end:
        try:
            with opener.open(f"http://127.0.0.1:{port}/json", timeout=3) as r:
                for t in json.loads(r.read() or b"[]"):
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                        return t["webSocketDebuggerUrl"]
        except Exception:
            pass
        time.sleep(0.5)
    return None


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); return s.getsockname()[1]


# The portal asks the State's parcel service, an imagery service, the USGS and FEMA for what its pages show of a
# tract. The smoke's tracts are made up, so its server is given a proxy that nothing listens at: each such request is
# refused on this machine, and the pages are read as they are when a service does not answer. (Until 2026-12-26 a run
# asked two of them.)
NO_OUTSIDE = {**{k: "http://127.0.0.1:9" for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY")},
              **{k: "127.0.0.1,localhost" for k in ("no_proxy", "NO_PROXY")}}
# The browser's driver: one process a browser. It reads an expression a line (as JSON), has the page work it out over
# the debugger's address, and writes what came of it as a line: its value, null where the page was left meanwhile, or
# an "__error" where it broke off or took more than half a minute. Between one expression and the next the page has a
# moment, in which it goes where the last one sent it. (Each had a process of its own until 2026-12-27, for a tenth of
# a second of a processor.)
DRIVER = r"""const ws = new WebSocket(process.argv[1]), asked = new Map(); let id = 0;
const ask = expression => new Promise(answer => {
  const late = setTimeout(() => answer({__error: 'TIMEOUT'}), 30000);
  asked.set(++id, x => { clearTimeout(late); answer(x); });
  ws.send(JSON.stringify({id, method: 'Runtime.evaluate',
                          params: {expression, returnByValue: true, awaitPromise: true}})); });
ws.onmessage = e => { const m = JSON.parse(e.data), broke = m.result?.exceptionDetails, answer = asked.get(m.id);
  asked.delete(m.id); if (!answer) return;
  answer(broke ? {__error: ('EXCEPTION: ' + (broke.exception?.description || broke.text)).slice(0, 300)}
               : m.result?.result?.value); };
ws.onclose = ws.onerror = () => process.exit(1);
ws.onopen = async () => {
  for await (const line of require('readline').createInterface({input: process.stdin})) {
    await new Promise(r => setTimeout(r, 50));
    process.stdout.write(JSON.stringify(await ask(JSON.parse(line)) ?? null) + '\n'); }
  process.exit(0); };"""
# the browser's window made another size, over the debugger's address
SIZE = """const [, url, width, height] = process.argv, ws = new WebSocket(url); let n = 0;
const send = (method, params) => ws.send(JSON.stringify({id: ++n, method, params}));
ws.onopen = () => send('Browser.getWindowForTarget');
ws.onmessage = e => { const m = JSON.parse(e.data);
  if (m.id === 1) send('Browser.setWindowBounds', {windowId: m.result.windowId,
                                                   bounds: {width: +width, height: +height}});
  else if (m.id === 2) ws.close(); };"""


class Api:
    """The seeded workspace, through the same HTTP API the pages call."""
    def __init__(self, base: str):
        self.base = base; self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar), urllib.request.ProxyHandler({}))

    def call(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method, headers={"content-type": "application/json"} if data is not None else {})
        with self.opener.open(req, timeout=120) as r:
            return json.loads(r.read() or b"null")


class Stage:
    """The portal served on a port of its own, its API as the pages call it, and headless Chromium with the portal
    open."""
    def __init__(self, env: dict | None = None, command: list[str] | None = None):
        self.port = free_port(); self.base = f"http://127.0.0.1:{self.port}"; self.api = Api(self.base)
        self.env = {**os.environ, "ACRE_HOOK_ALLOW_LOCAL": "1", **NO_OUTSIDE, **(env or {})}
        self.log = open(self.env["ACRE_REPORTS"] + "-smoke.log", "w+")
        run = [sys.executable, *(command or [os.path.join(HERE, "app.py")]), "--port", str(self.port)]
        self.server = subprocess.Popen(run, cwd=HERE, env=self.env, stdout=self.log, stderr=subprocess.STDOUT)
        self.chrome = None; self.driver: subprocess.Popen[str] | None = None; self.prof = None; self.ws = ""
        self.missed = 0

    def tail(self) -> str:
        self.log.flush(); self.log.seek(0); return self.log.read()[-1200:].strip()

    def up(self) -> bool:
        """Whether the portal answers, waited for."""
        for _ in range(120):
            try:
                self.api.call("GET", "/health"); print(f"portal up on :{self.port}"); return True
            except Exception:
                if self.server.poll() is not None:
                    break
                time.sleep(0.5)
        check(False, f"the portal did not come up on :{self.port} "
                     f"({self.tail().splitlines()[-1] if self.tail() else 'no output'})")
        return False

    def open(self) -> bool:
        """Whether Chromium has the portal open and answers."""
        cdp = free_port(); self.prof = tempfile.mkdtemp(prefix="acre-smoke-")
        run = [CHROME, "--headless", "--disable-gpu", "--no-sandbox", "--disable-dev-shm-usage",
               "--enable-unsafe-swiftshader", f"--user-data-dir={self.prof}", *SA.OFFLINE, "--proxy-server=direct://",
               "--proxy-bypass-list=*", "--window-size=1280,900", f"--remote-debugging-port={cdp}", self.base + "/"]
        # its own scratch files go into the profile, which close() takes away, unless a socket among them would have no
        # room there: its path may hold 103 bytes on a Mac (107 on Linux), and Chromium's own part of it is 45
        own = {"TMPDIR": self.prof} if len(self.prof.encode()) <= 58 else {}
        self.chrome = subprocess.Popen(run, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       env={**os.environ, **own})
        self.ws = wait_for_target(cdp, 90) or ""
        if not self.ws:
            check(False, "Chromium exposed no debug target within 90 seconds")
        return bool(self.ws)

    def ev(self, expr: str) -> Any:
        """What the page answers an expression with (DRIVER)."""
        if self.driver is None or self.driver.poll() is not None:
            self.driver = subprocess.Popen([NODE, "-e", DRIVER, self.ws], stdin=subprocess.PIPE, stderr=self.log,
                                           stdout=subprocess.PIPE, encoding="utf-8")
        asked, told = self.driver.stdin, self.driver.stdout; assert asked and told
        try:
            asked.write(json.dumps(expr) + "\n"); asked.flush(); line = told.readline()
        except BrokenPipeError:
            line = ""
        return json.loads(line or '{"__error": "the browser is gone"}')

    def size(self, width: int, height: int = 900) -> bool:
        """Whether the window has been made that wide, for every page from here on."""
        subprocess.run([NODE, "-e", SIZE, self.ws, str(width), str(height)], capture_output=True, timeout=60)
        return self.until(f"innerWidth === {width}", 10)

    def until(self, expr: str, seconds: float = 60) -> bool:
        """Whether an expression comes true in that time. After three in a row that did not, it is the app that is
        broken: the next ones get five seconds each, until one comes true again."""
        end = time.time() + (seconds if self.missed < 3 else min(seconds, 5))
        while time.time() < end:
            if self.ev(expr) is True:
                self.missed = 0
                return True
            time.sleep(0.1)
        self.missed += 1
        return False

    def go(self, hash_: str, ready: str, seconds: float = 60) -> bool:
        self.ev(f"location.hash = {json.dumps(hash_)}; true")
        return self.until(ready, seconds)

    def slow(self, path: str) -> None:
        """The page's next request of `path` is answered a second and a half late."""
        self.ev("(() => { const f = fetch; let n = 0; window.__late = false; window.fetch = (u, o) => "
                f"u === {json.dumps(path)} && !n++ ? new Promise(r => setTimeout(r, 1500)).then(() => f(u, o))"
                ".finally(() => { window.__late = true; }) : f(u, o); })(); true")

    def late(self, expr: str) -> object:
        """`expr` once the slowed answer has come and the page has had the time to draw it."""
        return (self.until("window.__late", 30)
                and self.ev(f"new Promise(r => setTimeout(r, 400)).then(() => {expr})"))

    def tap(self) -> None:
        """The page's requests written down from here on, and answered as the test has it (TAP)."""
        self.ev(TAP)

    def on_its_way(self, whats: list[str], press: str) -> bool:
        """Something pressed on the page, and the answers to what it sends on their way until free()."""
        self.ev("".join(f"next({json.dumps(w)}, 'held'); " for w in whats) + press + "; true")
        return self.until(f"__held === {len(whats)}", 30)

    def listen(self) -> None:
        """Every script error from here on is collected, until the page is loaded anew."""
        self.ev("if (!window.__errs) { window.__errs = []; "
                "addEventListener('error', e => __errs.push('error: ' + e.message)); "
                "addEventListener('unhandledrejection', e => { if (!e.defaultPrevented) __errs.push("
                "'rejection: ' + (e.reason && e.reason.message || e.reason)); }); } true")

    def sign_in(self, email: str, password: str, presses: int = 1) -> None:
        """The sign-in form filled and sent, with every script error from the page's first sign-in on collected."""
        self.listen()
        self.ev(f"document.querySelector('#email').value = {json.dumps(email)}; "
                f"document.querySelector('#pw').value = {json.dumps(password)}; "
                + "document.querySelector('#loginForm button[type=submit]').click(); " * presses + "true")

    def close(self) -> None:
        for p in (self.driver, self.chrome, self.server):
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    p.kill()
        if self.prof:                                       # the browser profile, 11-13 MB a run
            shutil.rmtree(self.prof, ignore_errors=True)
        self.log.close()


# The page's requests from here on are written down in `__asked`, each as [its method and address, its body]. next(re,
# how) says what comes of the next one that the pattern fits: "held" until free() is called, "broken" on its way, or an
# answer of the test's own, {status, body, wait}. What free() and idle() promise is a page whose requests are all in.
TAP = r"""(() => { if (window.idle) return; const f = window.fetch, rules = []; let out = 0, frees = [];
  const wait = ms => new Promise(r => setTimeout(r, ms));
  window.__asked = []; window.__held = 0;
  window.idle = async () => { for (let n = 0; n < 3;) { await wait(100); n = out ? 0 : n + 1; } return true; };
  window.free = () => { frees.forEach(ok => ok()); frees = []; __held = 0; return idle(); };
  window.next = (re, how) => { const rule = {re: new RegExp(re), how}; rules.push(rule);
    if (how === 'held') rule.until = new Promise(ok => frees.push(ok)); };
  window.fetch = async (u, o = {}) => { const asked = (o.method || 'GET') + ' ' + u; out++;
    __asked.push([asked, o.body ? JSON.parse(o.body) : null]);
    const at = rules.findIndex(r => r.re.test(asked)), own = at < 0 ? null : rules.splice(at, 1)[0];
    try {
      if (!own) return await f(u, o);
      if (own.how === 'held') { const r = await f(u, o); __held++; out--; await own.until; out++; return r; }
      if (own.how === 'broken') throw new TypeError('Failed to fetch');
      await wait(own.how.wait || 0);
      return new Response(JSON.stringify(own.how.body || {detail: 'no'}), {status: own.how.status || 200});
    } finally { out--; } }; })(); true"""
# the tract's outline as it comes after the page was drawn (here from nobody: no service is asked), with the rows that
# measure from the tract's own line read again; and every such row that the page shows, with the evidence register's
# copy of it
OUTLINED = r"""(() => {
  const real = api, tract = '/api/site/Bell/DEMO-1/', own = {
    'aerial.json': {aerial: {date: '2022-06-10', gsd_m: 0.6, side_m: 900, outline: true}, alt: 'a', url: 'data:,'},
    'outline.json?fetch=0': {outline: {}, facts: ['the drawn outline'], lines: {
      property_line: 'measured from the outline', property_line_wells: 'the wells likewise', environment: null}},
    'geometry.json': {geometry: null, why: 'Not measured.'}};
  api = async (at, o) => own[at.replace(tract, '')] || real(at, o);
  window.__real = () => { api = real; return true; };
  return true;
})()"""
ROWS = ("['line', 'claim'].map(k => Object.fromEntries([...document.querySelectorAll(`#view [data-${k}]`)]"
        ".map(e => [e.dataset[k], e.textContent])))")
DEMO = ("demo@acreai.com", "portal-test-pw")
LETTER = "SAMPLE LETTER, typed while another answer was on its way"


def stoppable() -> None:
    """A run that is stopped (a job past its time) closes its portals and its browsers on the way out, and every check
    that it came to stands in the log."""
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)


# what the pages send from here on, kept in window.__sent (a file asked for is not downloaded)
SENT = """window.__sent = []; (() => {
  const ask = api, load = download;
  api = (path, o) => { __sent.push([path, (o || {}).body || null]); return ask(path, o); };
  download = (path, body) => { __sent.push([path, body]); };
  window.__plain = () => { api = ask; download = load; };
})(); true"""


def read_anew(st: Stage) -> None:
    """A saved search whose sentence an earlier version took otherwise: its run says so in place of what entered and
    left, and so does an alert; and a project says what its criteria ask for and what of them is not read."""
    ev, until, call = st.ev, st.until, st.api.call
    text = "200 acres or more in Bell County, {}highway within 2 miles"
    made = call("POST", "/api/searches", {"text": text.format(""), "name": "Quiet land"})["id"]
    con = sqlite3.connect(os.environ["ACRE_PORTAL_DB"], timeout=30)
    con.execute("update saved_searches set text=?, last_run=1, last_keys_json='[\"Bell|GONE-1\"]' where id=?",
                (text.format("no "), made))
    con.commit(); con.close()
    st.go("#/searches", f"!!document.querySelector('#view .run[data-id=\"{made}\"]')", 60)
    ev(f"document.querySelector('#view .run[data-id=\"{made}\"]').click(); true")
    until("location.hash.startsWith('#/search/') && !!document.querySelector('#sinceLine')", 90)
    said = str(ev("(document.querySelector('#sinceLine') || {}).innerText"))
    check("Its sentence is read differently than at its last run (no longer asked: highway within 2 mi; asked now: at "
          "least 2 mi from a state highway" in said and "left" not in said.split("so the two are not compared")[0],
          f"a run of a sentence that is read anew says so, and not what entered and left ({said})")
    st.go("#/alerts/search_read", "document.querySelectorAll('#alList .al').length > 0", 60)
    said = ev("[...document.querySelectorAll('#alList .al')].map(a => a.innerText)")
    check(isinstance(said, list) and len(said) == 1 and "“Quiet land” is read differently now" in said[0]
          and said[0].lower().startswith("read differently"),
          f"the alerts tell it once, under a kind of its own ({said})")
    made = call("POST", "/api/projects", {"name": "Not homes", "criteria_text": "300 acres, not residential"})["id"]
    st.go(f"#/project/{made}", "!!document.querySelector('#view .chip.static')", 60)
    said = ev("[...document.querySelectorAll('#view .chip.static')].map(c => c.innerText)")
    check(isinstance(said, list) and "not read: not residential" in said
          and "the workspace default" in said[0], f"a project says how its criteria are read, and what is not ({said})")
    call("PATCH", f"/api/projects/{made}", {"archived": True})


def inside_a_circle(st: Stage, q: str) -> None:
    """A search saved with a map area: its run and its page keep to the area, and so does what is asked from there.
    (Until 2026-12-26 the export, the shortlist's memo and the what-if's comparison left it out, and answered for the
    whole State.)"""
    area = {"circle": [-97.45, 31.05, 3]}; ev, until = st.ev, st.until
    made = st.api.call("POST", "/api/searches", {"text": q, "name": "Inside a circle", "area": area})["id"]
    shown = "location.hash.startsWith('#/search/') && document.querySelectorAll('#view tbody tr').length > 0"
    for press, what in ((".run", "Run of"), (".ssOpen", "Open on")):
        button = f"document.querySelector('#view {press}[data-id=\"{made}\"]')"
        st.go("#/searches", f"!!{button}", 60); ev(f"{button}.click(); true")
        check(until(f"{shown} && !!document.querySelector('#areaClear')", 90)
              and ev("/undefined|NaN/.test(document.querySelector('#view').innerText)") is False,
              f"{what} a search saved with a map area lists its tracts under the area, and says no “undefined”")
    ev(SENT)
    ev("""(() => { const i = document.querySelector('#scForm .sc[data-k="acres_min"]'); i.value = '250';
              document.querySelector('#scForm').dispatchEvent(new Event('submit', {cancelable: true})); })(); true""")
    check(until("document.querySelector('#scOut').textContent.includes('Press Apply')", 60),
          "the what-if's comparison is drawn")
    ev("document.querySelector('#scApply').click(); true")
    until(f"{shown} && !!document.querySelector('#scClear')", 90)
    ev("""(() => { const q = s => document.querySelector(s); window.open = () => null;
              for (const s of ['#whereCard', '#edgeCard', '#whyCard']) q(s).open = true;
              q('#whyCounty').value = 'Bell'; q('#whyApn').value = 'FLOOD-1';
              q('#whyForm').dispatchEvent(new Event('submit', {cancelable: true}));
              for (const s of ['#listMemo', '#expAll', '#saveSearch']) q(s).click(); })(); true""")
    check(until("!!document.querySelector('#ssGo')", 20)
          and ev("document.querySelector('#drawer').innerText.includes('The scenario is not saved with it')") is True,
          "saving a what-if's result says that the search is kept as it was asked")
    ev("document.querySelector('#ssGo').click(); true"); until("document.querySelector('#drawer').hidden", 20)
    asks = [*(f"/api/search{part}" for part in ("", "/counties", "/explain", "/edge")), "/api/reports/search",
            "/api/export"]
    until(f"{json.dumps(asks)}.every(p => __sent.some(x => x[0] === p))", 20); sent = ev("__plain(); __sent")
    bodies = {p: b for p, b in sent if b} if isinstance(sent, list) else {}
    lost = [p for p in ("/api/search/scenarios", *asks, "/api/searches") if (bodies.get(p) or {}).get("area") != area]
    check(not lost, "the comparison, the scenario's result, every card under it, its memo, its export and the search "
                    f"saved all keep the area (without it: {lost})")
    lost = [p for p in asks if (bodies.get(p) or {}).get("overrides") != {"acres_min": 250}]
    kept = bodies.get("/api/searches") or {}
    check(not lost and kept.get("text") == q and not {"counts", "keys"} & set(kept),
          "they carry the scenario too, and the search saved from it neither the scenario's counts nor its tracts "
          f"(without it: {lost}; {sorted(kept)})")
    # the buttons that draw the page again, where the search is not answered (until 2026-12-26 it stood at "Screening")
    drawn = (f"AREA = {json.dumps({**area, 'for': q})}; "
             f"again(() => searchView({json.dumps(q)}, {{acres_min: 250}})); true")
    for button in ("#scClear", "#scApply", "#areaClear"):
        ev(drawn)
        ok = until(f"{shown} && !!document.querySelector('{button}')", 90)
        ev("(() => { const ask = api; api = async (p, o) => { if (p !== '/api/search') return ask(p, o); api = ask; "
           f"throw new Error('no answer'); }}; document.querySelector('{button}').click(); }})(); true")
        ok = ok and until("(document.querySelector('#view > .card.bad') || {}).innerText === 'no answer'", 20)
        check(ok, f"a page that its own button draws again ({button}) says why it could not be drawn")


def left_behind(st: Stage, q: str) -> None:
    """A search is asked by POST: one that answers after the reader went on to another page draws nothing there.
    (Until 2026-12-26 its results took that page.)"""
    check(st.go("#/nowhere", "!!document.querySelector('#homeForm')", 60), "an address no page has opens Home")
    st.slow("/api/search"); st.ev(f"location.hash = '#/search/' + encodeURIComponent({json.dumps(q)}); true")
    st.ev("new Promise(r => setTimeout(r, 300)).then(() => { location.hash = '#/reports'; return true; })")
    got = st.late("document.querySelector('#view h1').textContent")
    check(got == "Reports", f"a search that answers late does not take the page opened since ({got})")
    # a page left before its request broke off, and one left while the body of its answer was still coming
    broken = "new Promise((_, no) => setTimeout(() => { done(); no(new TypeError('Failed to fetch')); }, 1500))"
    body = ("Promise.resolve(new Response(new ReadableStream({start(c) { setTimeout(() => { c.enqueue(new TextEncoder()"
            ".encode('{\"reports\": []}')); c.close(); done(); }, 1500); }})))")
    for what, answer in (("the failure of a page that was left", broken), ("an answer whose body is slow", body)):
        st.ev("(() => { const f = fetch, done = () => { window.fetch = f; window.__late = true; }; "
              f"window.__late = false; window.fetch = (u, o) => u === '/api/reports' ? {answer} : f(u, o); "
              "location.hash = '#/home'; setTimeout(() => { location.hash = '#/reports'; "
              "setTimeout(() => { location.hash = '#/tasks'; }, 300); }, 300); })(); true")
        got = st.late("[document.querySelector('#view h1').textContent, !!document.querySelector('#view > .card.bad')]")
        check(got == ["Tasks", False], f"nor does {what} ({got})")
    # an address that only sends the reader on is not one that Back comes to
    ok = st.go("#/search/" + urllib.parse.quote("31.05, -97.45"), "location.hash.startsWith('#/locate/')", 20)
    st.ev("history.back(); true"); ok = ok and st.until("location.hash === '#/tasks'", 20)
    check(ok, f"Back leads past an address that sent the reader on ({st.ev('location.hash')})")
    st.until("(document.querySelector('#view h1') || {}).textContent === 'Tasks'", 20)
    # and the link past the rail, whose own address is no page
    # what came of a write is told wherever the reader is by then, unlike the answer of a read
    st.slow("/api/tasks/bulk")
    st.ev("window.__told = 0; (async () => { try { await api('/api/tasks/bulk', {body: {ids: [0], done: false}}); } "
          "finally { __told = 1; } })().catch(() => 0); location.hash = '#/reports'; "
          "setTimeout(() => { location.hash = '#/tasks'; }, 300); true")
    check(st.late("window.__told") == 1, "what came of a form is told after its page was left too")
    got = st.ev("(async () => { document.activeElement.blur(); document.querySelector('.skip').click(); "
                "await new Promise(r => setTimeout(r, 400)); return [location.hash, "
                "document.querySelector('#view h1').textContent, document.activeElement.id]; })()")
    check(got == ["#/tasks", "Tasks", "view"], f"“Skip to content” goes past the rail and keeps the page ({got})")


def a_letter_not_read(st: Stage) -> None:
    """The form of an offer saves the letter that it holds, so where the letter cannot be read no form opens. (Until
    2026-12-26 one opened on the words of the failure, and saved them as the letter.)"""
    made = st.api.call("POST", "/api/site/Bell/DEMO-1/offers", {"kind": "loi", "price": 900000})["id"]
    button = f"document.querySelector('#acqCard .oedit[data-id=\"{made}\"]')"
    st.go("#/home", "!!document.querySelector('#homeForm')"); ok = st.go("#/site/Bell/DEMO-1", f"!!{button}", 90)
    st.ev("(() => { const f = fetch; window.fetch = (u, o) => { if (!String(u).endsWith('/letter')) return f(u, o); "
          "window.fetch = f; return Promise.resolve(new Response('{\"detail\": \"no\"}', {status: 500})); }; "
          f"document.querySelector('#toast').textContent = ''; {button}.click(); }})(); true")
    ok = ok and st.until("document.querySelector('#toast').textContent.includes('letter could not be read')", 20)
    check(ok and st.ev("document.querySelector('#drawer').hidden") is True,
          "an offer whose letter cannot be read opens no form, and says so")
    st.ev(f"{button}.click(); true"); letter = "(document.querySelector('#oLetter') || {value: ''}).value"
    ok = st.until(f"{letter}.length > 200", 20)
    check(ok, f"and the next press opens it with the letter ({st.ev(letter + '.length')} characters)")
    st.ev("closeDrawer(); true"); st.api.call("PATCH", f"/api/offers/{made}", {"status": "withdrawn"})


def a_paper_with_a_no(st: Stage) -> None:
    """A paper filed from the tract's page: what it tells stands among the findings, and what it denies under them,
    with its sentence, in a fold."""
    text = ("SCHEDULE B. A pipeline easement granted to Sample Pipe Line Company. SCHEDULE C. We find no federal tax "
            "lien of record against the seller.")
    st.ev("(() => { const files = new DataTransfer(); "
          f"files.items.add(new File([{json.dumps(text)}], 'Commitment.txt')); "
          "document.querySelector('#docFile').files = files.files; document.querySelector('#docKind').value = 'title'; "
          "document.querySelector('#docForm').requestSubmit(); })(); true")
    st.until("!!document.querySelector('#docList details.passed')", 60)
    told = st.ev("(() => { const li = document.querySelector('#docList li'), "
                 "fold = li.querySelector('details.passed'); "
                 "const was = fold.open; fold.open = true; const parts = u => [...u.children].map(x => x.innerText); "
                 "return [parts(li.querySelector('ul')), was, fold.querySelector('summary').innerText, "
                 "parts(fold.querySelector('ul'))]; })()")
    check(isinstance(told, list) and "a pipeline easement" in "".join(told[0]) and len(told[0]) == 1
          and told[1:3] == [False, "Named, and not counted as a finding (1)"]
          and [x.split("\n") for x in told[3]] == [["a lien, judgment or lis pendens",
                                                    "“We find no federal tax lien of record against the seller.”"]],
          f"a paper's finding is told, and what the paper denies stands in a fold under it with its sentence ({told})")


def where_it_was_pressed(st: Stage) -> None:
    """What is typed stays, and what comes of a press belongs to where it was pressed. (Until 2026-12-27 a late answer
    closed the letter that was being typed since, drew one tract's letters under another's title, or took the reader
    off the page opened since; and a login that ran out took the typed letter with it.)"""
    ev, until, go, call = st.ev, st.until, st.go, st.api.call; tract = "/api/site/Bell/DEMO-1"
    call("POST", tract + "/investigate", {})                                    # (its plan's questions get their rows)
    one, two, three = (call("POST", tract + "/requests", {"kind": k})["id"] for k in ("zoning", "access", "title"))

    def of(kind: str, rid: int, state: str = "") -> str:
        return f"document.querySelector('.{kind}[data-id=\"{rid}\"]" + (f"[data-st={state}]" if state else "") + "')"

    def typing(rid: int, text: str) -> str:
        return of("vedit", rid) + f".click(); document.querySelector('#vb').value = {json.dumps(text)}; "

    drawer = "!document.querySelector('#drawer').hidden"; letter = "(document.querySelector('#vb') || {}).value"
    title = "(document.querySelector('#view h1') || {}).textContent"
    toast = "document.querySelector('#toast').textContent"
    out = "!document.querySelector('#login').hidden && !document.querySelector('#drawer').getClientRects().length"
    drawn = f"!!{of('vgo', one)} && !!document.querySelector('.rgo') && !!document.querySelector('#cmForm')"
    st.tap(); go("#/home", "!!document.querySelector('#homeForm')"); ok = go("#/site/Bell/DEMO-1", drawn, 90)
    check(ok and ev("idle().then(() => typed(document.querySelector('#view')))") is False,
          "nothing on a page that was just drawn counts as typed")

    ok = st.on_its_way([f"^PATCH /api/requests/{one}$"], of("vgo", one, "requested") + ".click()")
    ev(typing(two, LETTER) + "free()"); got = ev(f"[!!{of('vresp', one)}, {drawer}, {letter}]")
    check(ok and got == [True, True, LETTER], f"an answer that comes late leaves open the letter being typed ({got})")
    ok = st.on_its_way([f"^PATCH /api/requests/{three}$"],
                       typing(three, "SAMPLE ONE") + "document.querySelector('#vsave').click()")
    ev(typing(two, LETTER) + "free()"); got = ev(f"[{letter}, {toast}]")
    check(ok and got == [LETTER, "Saved"], f"and one opened in the place of a form that was saved ({got})")

    ev(f"next('^PATCH /api/requests/{two}$', {{status: 401}}); document.querySelector('#vsave').click(); true")
    ok = until(out, 20); st.sign_in(*DEMO); ok = ok and until(f"{toast} === 'Saved'", 20)
    got = [r["body"] for r in call("GET", tract + "/requests")["requests"] if r["id"] == two]
    check(ok and got == [LETTER], "a letter that is saved when the login has run out is hidden, and saved once the "
                                  f"same person has signed in again ({ev(toast)})")
    ok = until(f"!!{of('vedit', two)} && !({drawer})", 20)
    ev(typing(two, "SAMPLE ENDING") + "next('^GET /api/alerts', {status: 401}); api('/api/alerts').catch(() => 0); 1")
    ok = ok and until(out, 20); st.sign_in(*DEMO, presses=2); ok = ok and until(drawer, 20)
    got = ev(f"idle().then(() => [{letter}, location.hash])")
    check(ok and got == ["SAMPLE ENDING", "#/site/Bell/DEMO-1"], "and one that is only being typed when the login runs "
          f"out stands there again, though “Sign in” is pressed twice ({got})")
    ev("closeDrawer(); document.querySelector('#cmSum').value = 'half a line'; "
       "next('^GET /api/alerts', {status: 401}); api('/api/alerts').catch(() => 0); true")
    ok = until(out, 20); st.sign_in(*DEMO); ok = ok and until("!document.querySelector('#shell').hidden", 20)
    got = ev("document.querySelector('#cmSum').value")
    check(ok and got == "half a line", f"and so does what is typed in a card of the page ({got})")

    ev("document.querySelector('#tkTitle').value = 'Call the city'; "
       "document.querySelector('#taskForm button').click(); true")
    ok = until("document.querySelector('#acqCard').textContent.includes('Call the city')", 20)
    got = ev("idle().then(() => ['#cmSum', '#tkTitle'].map(x => document.querySelector(x).value))")
    check(ok and got == ["half a line", ""], f"a card that is drawn again keeps what stands typed in its forms ({got})")

    # a page that is to be drawn again waits until the form that stands open is closed
    ev("document.querySelector('#verifyCard').dataset.was = 1; "
       "document.querySelector('#cmSum').value = 'Called them'; true")
    ok = st.on_its_way(["^POST /api/site/Bell/DEMO-1/comms$"], "document.querySelector('#cmForm button').click()")
    ev(typing(three, LETTER) + "free()"); was = "document.querySelector('#verifyCard').dataset.was"
    got = ev(f"[{letter}, document.querySelector('#acqCard').textContent.includes('Called them'), {was}]")
    ev("document.querySelector('#drawerClose').click(); idle()"); ok = ok and until(f"!!{of('vedit', three)}", 60)
    check(ok and got == [LETTER, True, "1"] and ev(f"{was} === undefined") is True,
          f"a page is not drawn again over the form that stands open, but once that is closed ({got})")

    ok = st.on_its_way(["^GET /api/site/Bell/DEMO-1/requests"], of("vgo", three, "withdrawn") + ".click()")
    ev(of("vgo", one, "withdrawn") + ".click(); idle()"); here = f"[!!{of('vresp', one)}, !!{of('vedit', three)}]"
    was = ev(here); got = ev(f"free().then(() => {here})")
    check(ok and was == got == [False, False], f"an older answer is not drawn over a newer one ({was}, {got})")

    # three presses on one tract that are answered on another's page
    ok = st.on_its_way([f"^PATCH /api/requests/{two}$", "^PATCH /api/research/", "^POST /api/site/Bell/DEMO-1/tasks$"],
                       of("vgo", two, "requested") + ".click(); document.querySelector('.rgo').click(); document"
                       ".querySelector('#tkTitle').value = 'x'; document.querySelector('#taskForm button').click()")
    cards = "['verifyCard', 'researchCard', 'acqCard'].map(x => document.getElementById(x).textContent)"
    ok = ok and go("#/site/Bell/FLOOD-1", "['cmForm', 'invGo'].every(x => !!document.getElementById(x))", 90)
    was = ev(f"idle().then(() => {cards})"); now = ev(f"free().then(() => {cards})")
    check(ok and isinstance(was, list) and was == now and "No request on file" in was[0],
          "letters, questions and deadlines of one tract are not drawn on another's page")
    got = ev("document.querySelector('#cmSum').value")
    check(got == "", f"nor is what was typed on it ({got})")

    # the page is another by the time that the same person has signed in again
    ev(f"next('^PATCH /api/tasks/', {{status: 401}}); location.hash = '#/tasks'; {toast} = ''; true")
    ok = until("!!document.querySelector('.tdone')", 20); ev("document.querySelector('.tdone').click(); true")
    ok = ok and until(out, 20); ev("location.hash = '#/reports'; true"); st.sign_in(*DEMO)
    ok = ok and until(f"{title} === 'Reports'", 20); got = ev(toast)
    check(ok and got.endswith("was not saved."), f"what was not saved when the login ran out is told ({got})")
    ok = go("#/tasks", "!!document.querySelector('.tdone')")
    ev(f"next('^PATCH /api/tasks/', {{status: 401, wait: 500}}); next('^GET /api/reports$', {{status: 401}}); {toast} "
       "= ''; document.querySelector('.tdone').click(); location.hash = '#/reports'; true")
    ok = ok and until(out, 20); ev("idle()"); st.sign_in(*DEMO); ok = ok and until(f"{title} === 'Reports'", 20)
    got = ev(toast); check(ok and got.endswith("was not saved."),
                           f"also where the next page's own read was the first to be refused ({got})")

    for page, what, press in (("tasks", "^PATCH /api/tasks/", "tdone"),
                              ("searches", "^POST /api/searches/[0-9]+/run$", "run")):
        ok = go(f"#/{page}", f"!!document.querySelector('.{press}')")
        ok = ok and st.on_its_way([what], f"document.querySelector('.{press}').click()")
        ok = ok and go("#/reports", f"{title} === 'Reports'"); got = ev(f"free().then(() => [location.hash, {title}])")
        check(ok and got == ["#/reports", "Reports"],
              f"what was pressed on the {page} page does not take the reader off the page opened since ({got})")
    go("#/searches", "!!document.querySelector('.mon')")
    got = ev("(async () => { const box = document.querySelector('.mon'), was = box.checked; box.click(); await idle(); "
             "const on = box.checked; next('^PATCH /api/searches/', 'broken'); box.click(); await idle(); "
             "return [on !== was, box.checked === on, document.querySelector('#toast').textContent]; })()")
    check(got[:2] == [True, True] and "may not have been saved" in got[2],
          f"a box whose save fails shows what is on file again, and the reader is told ({got})")
    ev("document.querySelector('.mon').click(); idle()")


def pressed_twice(st: Stage, q: str) -> None:
    """One press at a time, of two questions the last one's answer, and an address that is asked for again."""
    ev, until, go = st.ev, st.until, st.go; title = "(document.querySelector('#view h1') || {}).textContent"
    go("#/site/Bell/DEMO-1", "!!document.querySelector('#sNoteGo')", 90)
    got = ev("(async () => { const b = document.querySelector('#sNoteGo'); document.querySelector('#sNote').value = "
             "'Pressed twice'; b.click(); b.click(); await idle(); return [__asked.filter(x => x[1] && x[1].note === "
             "'Pressed twice').length, document.querySelector('#sNote').value]; })()")
    check(got == [1, ""], f"two presses file one note, and its box is empty after ({got})")
    go("#/assemble", "!!document.querySelector('#asmForm')")
    made = [json.dumps({"assemblages": [], "radius_mi": mi, "acres": [400, 700], "candidates": 1, "polygons": 1})
            for mi in (5, 3)]
    got = ev(f"next('^POST /api/assemble$', {{wait: 900, body: {made[0]}}}); "
             f"next('^POST /api/assemble$', {{body: {made[1]}}}); "
             "[5, 3].forEach(mi => { document.querySelector('#asmR').value = mi; "
             "document.querySelector('#asmForm').requestSubmit(); }); "
             "idle().then(() => document.querySelector('#asmOut').textContent)")
    check("3.0 mi" in str(got) and "5.0 mi" not in str(got), f"of two assemblies asked for the last is shown ({got})")
    ev("next('^GET /api/reports$', 'broken'); true"); ok = go("#/reports", "!!document.querySelector('#view > .bad')")
    got = ev("document.querySelector('#view').textContent")
    ev("document.querySelector('#rail a[data-nav=reports]').click(); true")
    ok = ok and until(f"{title} === 'Reports'", 20)
    check(ok and got == "The portal did not answer. Try again in a moment.",
          f"a page that failed says so in words, and is asked for again by its own link ({got})")
    ev("next('^POST /api/search$', {status: 500}); true")
    ok = go("#/search/" + urllib.parse.quote(q), "!!document.querySelector('#view .bad')")
    ev(f"document.querySelector('#topQ').value = {json.dumps(q)}; "
       "document.querySelector('#topSearch').requestSubmit(); true")
    check(ok and until("document.querySelectorAll('#view tbody tr').length > 0", 60), "and a search by the same words")
    ev("(() => { const i = document.querySelector('#whyApn'); i.value = 'typed'; i.dataset.was = 1; })(); true")
    ok = go("#/search/" + urllib.parse.quote("300 acres in Bell County"),
            "!!document.querySelector('#whyApn') && !document.querySelector('#whyApn').dataset.was", 90)
    got = ev("idle().then(() => document.querySelector('#whyApn').value)")
    check(ok and got == "", f"what is typed on one search's page does not stand on another's ({got})")
    go("#/tasks", f"{title} === 'Tasks'"); ev("location.hash = '#/site/Bell/50%'; idle()")
    got = ev("document.querySelector('#view').textContent.trim()")
    check("malformed" not in str(got) and "Loading" not in str(got), f"an address with a bare % opens its page ({got})")
    got = ev("(async () => { const b = document.createElement('button'); document.querySelector('#view').append(b); "
             "b.onclick = press(async () => { throw new Error('made up'); }); b.click(); await idle(); "
             "return [document.querySelector('#toast').textContent, b.disabled]; })()")
    check(got == ["made up", False], f"a press that fails in the page itself is told, and can be made again ({got})")


def one_after_another(st: Stage, q: str) -> None:
    """A second thing typed or asked before the first is answered. What is filed leaves its box and what was typed
    since stays in it; of two questions the last one's answer is shown, and no row of a list is left out."""
    ev, go, call = st.ev, st.go, st.api.call; quoted = urllib.parse.quote(q)
    box = "document.querySelector('#tkTitle').value"; press = "document.querySelector('#taskForm button').click()"
    go("#/site/Bell/DEMO-1", "!!document.querySelector('#acqCard .tdone') && !!document.querySelector('#feasForm')", 90)
    filed = ["^POST /api/site/Bell/DEMO-1/tasks$"]; got = []
    ok = st.on_its_way(filed, f"{box} = 'One in the post'; {press}")
    ev("document.querySelector('#acqCard .tdone').click(); idle()"); got.append(ev(box))    # (the card is drawn again)
    got.append(ev(f"free().then(() => {box})"))
    ok = ok and st.on_its_way(filed, f"{box} = 'Two in the post'; {press}")
    got.append(ev(f"{box} = 'Three, typed since'; free().then(() => {box})"))
    ev(f"document.querySelector('#acqCard .tdone').click(); {press}; idle()")
    told = [t["title"] for t in call("GET", "/api/site/Bell/DEMO-1/acquisition")["tasks"]]
    check(ok and got == ["One in the post", "", "Three, typed since"] and all(told.count(t) == 1 for t in (
        "One in the post", "Two in the post", "Three, typed since")),
          f"what is typed after a press stays in its box until it is filed itself, and nothing is filed twice ({got})")
    got = ev("(async () => { const el = x => document.querySelector(x), put = (x, v) => { el(x).value = v; }; "
             "const deal = () => { put('#fOffer', '3000000'); put('#fDeal', 'develop'); "
             "el('#fDeal').dispatchEvent(new Event('change')); }; deal(); goTo(location.hash); await idle(); "
             "const kept = ['#fOffer', '#fDeal', '#fHold'].map(x => el(x).value).join(' '); deal(); "
             "put('#scMw', '100, 200'); el('#scenForm').requestSubmit(); put('#gisFmt', 'kml'); "
             "put('#fRate', '0.0875'); const takes = el('#feasForm').checkValidity(); "
             "el('#feasForm').requestSubmit(); await idle(); "
             "const drawn = !!el('#feasBody table') && !!el('#scenOut table'); put('#fName', 'SAMPLE MODEL'); "
             "el('#fSave').click(); await idle(); return [kept, takes, drawn, typed(el('#view'))]; })()")
    check(got == ["3000000 land 24", True, True, False], "a round offer is reckoned with and kept, though not what "
          f"picking a deal had set; and what was only worked out, or is filed, does not count as typed ({got})")

    go(f"#/search/{quoted}", "!!document.querySelector('#whyForm') && !!document.querySelector('#scForm')", 90)
    got = ev("(async () => { const el = x => document.querySelector(x), out = []; "
             "const twice = async (path, form, put, first, second, at) => { next(path, 'held'); "
             "for (const v of [first, second]) { put(v); el(form).requestSubmit(); } await idle(); await free(); "
             "out.push(el(at).textContent); }; el('#whyCounty').value = 'Bell'; "
             "await twice('^POST /api/search/explain$', '#whyForm', v => { el('#whyApn').value = v; }, 'DEMO-1', "
             "'FLOOD-1', '#whyOut'); "
             "await twice('^POST /api/search/scenarios$', '#scForm', v => { el('.sc[data-k=load_mw]').value = v; }, "
             "200, 300, '#scOut'); "
             "el('#scApply').click(); await idle(); return [...out, el('#whyApn').value]; })()")
    check("FLOOD-1" in got[0] and "DEMO-1" not in got[0] and "300 MW" in got[1] and "200 MW" not in got[1],
          f"of two parcels and of two scenarios asked about, the last one's answer is shown ({[x[:60] for x in got]})")
    check(got[2] == "FLOOD-1", f"and a page that is drawn again under a scenario keeps what is typed on it ({got[2]})")

    page = ("(n => ({alerts: Array.from({length: 50}, (_, i) => ({id: 9000 + n + i, kind: 'deadline', at: 1, read: 1, "
            "data: {}, text: 'SAMPLE ' + (n + i)})), total: 160, unread: 0, kinds: {deadline: 160}}))")
    ev(f"next('^GET /api/alerts.limit=50&offset=0$', {{body: {page}(0)}}); true")
    go("#/alerts", "!!document.querySelector('#alMore')")
    got = ev(f"(async () => {{ for (let i = 0; i < 2; i++) next('^GET /api/alerts.limit=50', {{body: {page}(50)}}); "
             "const b = document.querySelector('#alMore'), n = __asked.length; b.click(); b.click(); await idle(); "
             "return [__asked.slice(n).map(x => x[0].match(/offset=([0-9]+)/)[1]), "
             "document.querySelectorAll('#alList .al').length]; })()")
    check(got == [["50", "50"], 100], f"more of a list that is asked for twice leaves none of it out ({got})")

    two = [call("POST", "/api/searches", {"text": t, "name": t, "counts": {}, "keys": []})["id"]
           for t in ("310 acres in Bell County", "320 acres in Bell County")]
    go("#/searches", f"!!document.querySelector('.run[data-id=\"{two[1]}\"]')")
    ok = st.on_its_way(["^POST /api/searches/[0-9]+/run$"] * 2,
                       "; ".join(f"document.querySelector('.run[data-id=\"{i}\"]').click()" for i in two))
    got = ev("free().then(() => decodeURIComponent(location.hash))")
    check(ok and got == "#/search/320 acres in Bell County", f"of two saved searches run, the last one opens ({got})")
    go("#/alerts", "!!document.querySelector('#alList')")


def asked_inside(st: Stage, q: str) -> None:
    """What is made of a result is asked inside its map area and under its what-if. (Until 2026-12-27 the county brief
    and the map's shading were asked over the whole State, and with the plain search's figures.)"""
    ev, until, go = st.ev, st.until, st.go; circle = [-97.45, 31.05, 3]
    ev(f"AREA = {{circle: {json.dumps(circle)}, for: {json.dumps(q)}}}; true")
    ok = go("#/search/" + urllib.parse.quote(q), "!!document.querySelector('#areaClear')", 90)
    ev(f"searchView({json.dumps(q)}, {{substation_max_mi: 30}}); true")
    ok = ok and until("!!document.querySelector('#scClear') && !!document.querySelector('#whereCard')", 60)
    two = [{"county": c, "matched": 1, "acres_median": 9, "acres_max": 9, "rules": "own"} for c in ("Bell", "Coryell")]
    roll = {"counties": two, "matched": 2, "counties_all": 2, "rules_own": 2, "asked_counties": [], "note": ""}
    ev(f"next('^POST /api/search/counties$', {{body: {json.dumps(roll)}}}); "
       "document.querySelector('#whereCard').open = true; idle()")
    ev("document.querySelectorAll('.csel').forEach(i => i.click()); "
       "next('^POST /api/reports/counties$', {status: 400}); document.querySelector('#cmpGo').click(); idle()")
    ok = ok and go("#/data", "document.querySelectorAll('#covSel option').length > 1")
    ev("(() => { const s = document.querySelector('#covSel'); s.value = 'Bell'; s.dispatchEvent(new Event('change')); "
       "})(); idle()")
    ev("next('^POST /api/reports/county$', {status: 400}); document.querySelector('#covBrief').click(); idle()")
    ev("next('^POST /api/export$', {status: 400}); document.querySelector('#dxGo').click(); idle()")
    ok = ok and go("#/map", "!!document.querySelector('#mapAsk')", 90) and until("!!MAP && !!MAP.getSource('counties')")
    ev("next('^POST /api/search/counties$', {status: 400}); document.querySelector('#mapAsk').click(); idle()")
    asked = ev("__asked.filter(x => x[1] && x[1].area && x[1].overrides)"
               ".map(x => [x[0], x[1].area.circle, x[1].overrides])")
    want = ["search/counties", "reports/counties", "reports/county", "export", "search/counties"]
    check(ok and [a[0] for a in asked][-5:] == [f"POST /api/{x}" for x in want]
          and all(a[1:] == [circle, {"substation_max_mi": 30}] for a in asked[-5:]),
          "counties compared, a county's brief, the export and the map's shading are asked as the result was "
          f"({asked})")


def on_the_board(st: Stage, pid: int) -> None:
    """A site's drawer files one thing and keeps what else is typed in it; the board is drawn once it is closed."""
    ev, until, go = st.ev, st.until, st.go
    go(f"#/project/{pid}", "document.querySelectorAll('.scard').length >= 2")
    ev("document.querySelector('.scard').dataset.was = 1; document.querySelector('.scard b').click(); true")
    ok = until("!!document.querySelector('#stGo') && document.querySelectorAll('#asgSel option').length > 1", 20)
    got = ev("(async () => { const el = x => document.querySelector(x), was = el('#stSel').value; el('#stGo').click(); "
             "await idle(); const said = el('#toast').textContent; el('#note').value = 'half a note'; "
             "el('#stSel').value = was === 'contacted' ? 'interested' : 'contacted'; "
             "el('#stWhy').value = 'smoke: they called'; el('#stGo').click(); await idle(); "
             "return [said.endsWith(' already'), el('#note').value, el('#stWhy').value, "
             "el('#drawer').textContent.includes('smoke: they called'), !!el('.scard').dataset.was]; })()")
    check(ok and got == [True, "half a note", "", True, True],
          f"a site that is moved from its drawer keeps the note being typed there ({got})")
    ev("document.querySelector('#drawerClose').click(); idle()")
    check(ev("!!document.querySelector('.scard') && !document.querySelector('.scard').dataset.was") is True,
          "and the board shows the move once the drawer is closed")
    one, two = (f"document.querySelectorAll('.scard')[{n}].querySelector('b')" for n in (0, 1))
    name = ev(two + ".textContent.trim()"); ok = st.on_its_way(["^GET /api/sites/[0-9]+$"], one + ".click()")
    ev(two + ".click(); idle()")
    got = ev("free().then(() => document.querySelector('#drawer h2').textContent)")
    check(ok and str(name) in str(got), f"of two sites opened one after the other the second stays ({name}, {got})")
    other = st.api.call("POST", "/api/projects", {"name": "SAMPLE OTHER", "criteria_text": "300 acres"})["id"]
    st.api.call("POST", f"/api/projects/{other}/import", {"text": "Bell,FLOOD-1\n"}); kept = {}
    for asks, first, then, tick, press, box, typed in (
            ("projects/[0-9]+/move", f"#/project/{pid}", f"#/project/{other}", ".sel", "#bulkGo", "#bulkWhy", "typed"),
            ("sites/assign", "#/sites", "#/sites/all", ".ssel", "#asgGo", "#asgWho", ""),
            ("tasks/bulk", "#/tasks", "#/tasks/open", ".tsel", "#tkAsg", "#tkDue", "2031-01-02")):
        a, b, c = (f"document.querySelector('{x}')" for x in (tick, press, box))
        ok = go(first, f"!!{a} && !!{b}")
        ok = ok and st.on_its_way([f"^POST /api/{asks}$"], f"{b}.dataset.was = 1; {a}.click(); {b}.click()")
        ok = ok and go(then, f"!!{a} && !!{b} && !{b}.dataset.was")
        ev(f"idle().then(() => {{ {a}.click(); {c}.value = {json.dumps(typed)}; }})")
        kept[box] = ev(f"free().then(() => {c}.value)") if ok else ev("free().then(() => 'not opened')")
    check(kept == {"#bulkWhy": "typed", "#asgWho": "", "#tkDue": "2031-01-02"},
          f"what was pressed over several rows of a list empties no box of the list opened since ({kept})")


def told_once(st: Stage) -> None:
    """A password that is shown once is shown wherever the reader is by then, and a webhook hears what is ticked."""
    ev, go = st.ev, st.go; go("#/team", "!!document.querySelector('#inv')")
    ok = st.on_its_way(["^POST /api/team$"], "document.querySelector('#inv').click(); document.querySelector('#ie')"
                       ".value = 'once@example.com'; document.querySelector('#igo').click()")
    ok = ok and go("#/reports", "(document.querySelector('#view h1') || {}).textContent === 'Reports'"); ev("free()")
    got = ev("document.querySelector('#drawer').innerText")
    check(ok and re.search(r"Temporary password[^:]*: \S{8,}", str(got)),
          f"a password that is shown once is shown on the page opened since ({len(str(got))} characters)")
    who = next(p["id"] for p in st.api.call("GET", "/api/team")["users"] if p["email"] == "once@example.com")
    go("#/team", f"!!document.querySelector('.rp[data-id=\"{who}\"]')")
    ok = st.on_its_way(["^PATCH /api/team/"], f"document.querySelector('.rp[data-id=\"{who}\"]').click()")
    ev("document.querySelector('#inv').click(); document.querySelector('#ie').value = 'someone'; free()")
    got = ev("[(document.querySelector('#ie') || {}).value, document.querySelector('#toast').textContent]")
    check(ok and got[0] == "someone" and "Temporary password" in got[1],
          f"and beside a form that is being typed into ({got[0]}, {len(got[1])} characters)")
    got = ev("(async () => { const own = () => (document.querySelector('#ie') || {}).value, out = []; "
             "document.querySelector('#rail a[data-nav=team]').click(); await idle(); out.push(own()); "
             "goesOn('SAMPLE', {keys: [], webhooks: []}); out.push(own()); return out; })()")
    check(got == ["someone", "someone"], f"which neither the page's own link closes nor what else is told ({got})")
    st.api.call("POST", "/api/team", {"email": "twice@example.com", "name": "SAMPLE TWO", "role": "viewer"})
    ev("closeDrawer(); document.querySelector('#rail a[data-nav=team]').click(); true")
    ok = st.until("[...document.querySelectorAll('td')].some(x => x.textContent === 'twice@example.com')", 20)
    got = ev("(async () => { const of = who => [...document.querySelectorAll('tr')].find(x => "
             "x.textContent.includes(who)).querySelector('.rp'); of('once@example.com').click(); "
             "of('twice@example.com').click(); await idle(); return document.querySelector('#drawer').innerText; })()")
    check(ok and all(re.search(rf"Temporary password of {who}\s+\S{{8,}}", str(got)) for who in ("once", "SAMPLE TWO")),
          f"of two passwords reset one after the other both are shown, and whose each is ({len(str(got))} characters)")
    lines = "(t => ({activity: [{at: 1, user: '', text: 'SAMPLE ' + t}], total: 1}))"
    got = ev(f"(async () => {{ next('^GET /api/activity.*q=first', {{wait: 900, body: {lines}('first')}}); "
             f"next('^GET /api/activity.*q=second', {{body: {lines}('second')}}); "
             "for (const t of ['first', 'second']) { const i = document.querySelector('#acQ'); i.value = t; "
             "i.oninput(); await new Promise(r => setTimeout(r, 400)); } await idle(); "
             "return document.querySelector('#acList').textContent.trim(); })()")
    check(str(got).endswith("SAMPLE second"), f"the activity log shows what was asked for last ({got})")
    got = ev("(async () => { const line = {at: 1, user: '', text: 'SAMPLE'}, i = document.querySelector('#acQ'), "
             "page = {body: {activity: Array(100).fill(line), total: 250}}; next('^GET /api/activity', page); "
             "i.value = 'more'; i.oninput(); await new Promise(r => setTimeout(r, 400)); await idle(); "
             "const n = __asked.length, b = document.querySelector('#acMore'); "
             "for (let k = 0; k < 2; k++) { next('^GET /api/activity', page); b.click(); } await idle(); "
             "return [...__asked.slice(n).map(x => x[0].split('offset=')[1]), "
             "document.querySelectorAll('#acList p.small').length]; })()")
    check(got == ["100", "100", 200], f"and leaves none of its lines out where more is asked for twice ({got})")
    st.api.call("POST", "/api/keys", {"name": "SAMPLE OLD", "scope": "read"})
    go("#/settings", "document.querySelectorAll('.whk').length > 3")
    got = ev("(async () => { document.querySelectorAll('.whk').forEach(i => { i.checked = false; }); "
             "document.querySelector('#whUrl').value = 'http://127.0.0.1:9/none'; "
             "document.querySelector('#whGo').click(); await idle(); "
             "return [__asked.filter(x => x[0] === 'POST /api/webhooks').length, "
             "document.querySelector('#toast').textContent]; })()")
    check(got == [0, "Tick the events that it is to be told."],
          f"a webhook with no event ticked is not filed as one that is told of every event ({got})")
    name = st.api.call("GET", "/api/workspace")["workspace"]["name"]
    st.api.call("PATCH", "/api/workspace", {"name": "Renamed by a colleague"})
    ev("document.querySelector('#whUrl').dataset.was = 1; document.querySelector('#whUrl').focus(); "
       "for (let i = 0; i < 2; i++) document.querySelector('#rail a[data-nav=settings]').click(); true")
    ok = st.until("!!document.querySelector('#whUrl') && !document.querySelector('#whUrl').dataset.was", 20)
    got = ev("idle().then(() => [...['#whUrl', '#wn'].map(x => document.querySelector(x).value), "
             "document.activeElement.id])")
    check(ok and got == ["http://127.0.0.1:9/none", "Renamed by a colleague", "whUrl"], "a page that is drawn again, "
          f"twice in a row, keeps what stands typed on it and the cursor, and shows the rest as it is on file ({got})")
    got = ev("(async () => { const el = x => document.querySelector(x), said = () => (el('#kres').textContent.match("
             "/key “SAMPLE [A-Z]+” .shown once.: \\S{12,}/g) || []).length, out = []; "
             "for (const name of ['SAMPLE NEW', 'SAMPLE NEXT']) { el('#kn').value = name; el('#kgo').click(); "
             "await idle(); } out.push(said()); el('.rk').click(); await idle(); out.push(said()); return out; })()")
    check(got == [2, 2], f"two keys made one after the other are both shown, also once an older one is revoked ({got})")
    got = ev("(async () => { const el = x => document.querySelector(x), out = []; "
             "for (const x of ['#calGo', '#calGo', '#calOff']) { el(x).click(); await idle(); "
             "out.push(el('#calRes').querySelectorAll('.mono').length); } "
             "el('#whUrl').value = 'http://127.0.0.1:9/none'; el('#whGo').click(); await idle(); "
             "el('.whr').click(); await idle(); return [...out, el('#whRes').innerText]; })()")
    check(got[:3] == [2, 2, 0] and re.search(r"New secret of http://127\.0\.0\.1:9/none \(shown once\): \S{16}[^§]*"
                                             r"Its secret \(shown once\): \S{16}", got[3]), "a new calendar link takes "
          f"the old one's place and goes with it, and a new secret says whose it is ({got[:3]})")
    st.api.call("PATCH", "/api/workspace", {"name": name})


def its_own_line(st: Stage) -> None:
    """A page drawn before the tract's outline was on file measures two rows from a circle of its acres: the outline,
    once it has come, replaces them, in the evidence register too, and no other (2026-12-30)."""
    drawn = "!!document.querySelector('#acqCard') && !!document.querySelector('[data-line=\"property_line\"]')"
    st.go("#/site/Bell/DEMO-1", drawn, 90); was = st.ev(ROWS); st.ev(OUTLINED)
    st.go("#/home", "!!document.querySelector('#homeForm')")
    ok = st.go("#/site/Bell/DEMO-1", "!!document.querySelector('#outlineFacts')", 90)
    now = st.ev(ROWS); st.ev("__real()")
    want = {"property_line": "measured from the outline", "property_line_wells": "the wells likewise"}
    check(ok and [set(x) for x in now] == [set(x) for x in was] and min(map(len, was)) > 60
          and "so a circle of its" in was[0]["property_line"]
          and [{k: v for k, v in b.items() if v != a[k]} for a, b in zip(was, now)] == [want, want],
          f"the rows at the property line are drawn again once the tract's outline has come, in the evidence register "
          f"too, and no other of the page's {len(was[0])} rows and {len(was[1])} findings")


def in_plain_words(st: Stage) -> None:
    """The property report from the tract's page. A browser opens a tab only right after the click, so the tab is there
    first, says what it waits for and is led to the report; where none opens, a link stands beside the button, one
    however often it is pressed; and a refusal closes the tab and is told (2026-12-30)."""
    ev, button = st.ev, "document.querySelector('#btnProperty')"
    def reports() -> list[dict]:
        return [r for r in st.api.call("GET", "/api/reports")["reports"] if r["kind"] == "property"]
    st.go("#/home", "!!document.querySelector('#homeForm')"); ok = st.go("#/site/Bell/DEMO-1", f"!!{button}", 90)
    word = ev(f"{button}.textContent"); st.tap()
    ev(f"window.__open = window.open; window.open = () => null; {button}.click(); true")
    ok = ok and st.until("!!document.querySelector('#propertyLink')", 110); made = reports()
    got = ev("(a => [a.getAttribute('href'), a.textContent, document.querySelector('#toast').textContent])"
             "(document.querySelector('#propertyLink'))")
    check(ok and len(made) == 1 and got[:2] == [f"/r/{made[0]['token']}", "Open the property report"]
          and got[2].startswith("Property report ready in ") and "DEMO-1" in made[0]["title"]
          and ev(f"idle().then(() => [{button}.textContent, {button}.disabled])") == [word, False],
          f"the property report is written from the tract's page, and where the browser opens no tab a link beside the "
          f"button leads to it ({got}, {word})")
    ev("next('^POST /api/reports/property$', {body: {url: '/r/another', seconds: 1}}); "
       f"{button}.click(); idle()")
    links = ev("[...document.querySelectorAll('#propertyLink')].map(a => a.getAttribute('href'))")
    sites = ev("__asked.filter(x => x[0] === 'POST /api/reports/property').map(x => [x[1].county, x[1].apn, "
               "typeof x[1].site_id])")
    check(links == ["/r/another"] and sites == [["Bell", "DEMO-1", "number"]] * 2,
          f"  pressed again, the newer report's link takes the older one's place, and each names the saved site "
          f"({links}, {sites})")
    ev("window.open = () => window.__tab = {document: {title: '', body: {textContent: ''}}, closed: false, "
       "close() { this.closed = true; }}; next('^POST /api/reports/property$', "
       f"{{wait: 700, body: {{url: '/r/made-up', seconds: 1}}}}); {button}.click(); true")
    held = ev(f"[__tab.document.title, __tab.document.body.textContent, {button}.textContent, {button}.disabled]")
    led = st.until("__tab.location === '/r/made-up' && !__tab.closed", 20)
    ev("idle().then(() => { next('^POST /api/reports/property$', {status: 400}); "
       f"{button}.click(); return idle(); }})")
    shut = ev(f"[__tab.closed, __tab.location === undefined, {button}.textContent, "
              "document.querySelector('#toast').textContent]")
    check(led and held[0] == "Property report" and "take a minute" in held[1]
          and held[2:] == ["Writing the report…", True] and shut == [True, True, word, "no"],
          "a tab says what it waits for and is led to the report; a refusal closes it and is told "
          f"({held[2:]}, {shut})")
    ok = st.go("#/reports", "!!document.querySelector('#rpKind')", 60)
    ev("(s => { s.value = 'property'; s.dispatchEvent(new Event('change')); return true; })("
       "document.querySelector('#rpKind'))")
    said = ev("[document.querySelector('#rpKind').selectedOptions[0].textContent, "
              "[...document.querySelectorAll('#view tbody tr')].filter(r => r.offsetParent)"
              ".map(r => r.cells[1].textContent)]")
    check(ok and said == ["Property reports (1)", ["Property report"]],
          f"the Reports page lists it as its own kind ({said})")
    st.api.call("DELETE", f"/api/reports/{made[0]['id']}"); ev("window.open = __open; true")


def left_by_one(st: Stage) -> None:
    """What signing out leaves on the screen and in the browser: nothing of the person's. (Until 2026-12-27 the letter
    that stood open stayed readable, and the next person's Home offered the last one's searches.)"""
    ev = st.ev; st.go("#/site/Bell/DEMO-1", "!!document.querySelector('.vedit')", 90)
    ev("document.querySelector('.vedit').click(); localStorage.setItem('acre.privacy', 'off'); "
       "document.querySelector('#logout').click(); true")
    ok = st.until("typeof __asked === 'undefined' && !!document.querySelector('#login')"
                  " && !document.querySelector('#login').hidden", 20)
    check(ok, "sign out returns to the sign-in page")
    got = ev("[Object.keys(localStorage), ...['#drawer', '#view'].map(x => document.querySelector(x).innerHTML), "
             "document.querySelector('#pw').value]")
    check(got == [["acre.privacy"], "", "", ""],
          f"and leaves nothing of the person's on the page or in the browser ({got})")


def another_comes(st: Stage) -> None:
    """Someone else signs in where a login ran out with a form open: the page is loaded anew, for them."""
    ev = st.ev; st.tap()
    ev("window.__of = 1; openDrawer('<textarea id=t></textarea>'); document.querySelector('#t').value = 'typed'; "
       "next('^GET /api/alerts', {status: 401}); api('/api/alerts').catch(() => 0); true")
    ok = st.until("!document.querySelector('#login').hidden", 20); st.sign_in(*DEMO)
    ok = ok and st.until("typeof __of === 'undefined' && document.readyState === 'complete' && !!ME"
                         " && ME.user.role === 'admin' && !document.querySelector('#shell').hidden", 30)
    got = ev("[document.querySelector('#drawer').innerHTML, location.hash, store.get('user') === ME.user.id]")
    check(ok and got == ["", "#/home", True], f"another person who signs in there gets a page of their own ({got})")
    ev("window.__of = 1; store.set('user', 'another'); store.set('recent', ['SAMPLE SEARCH']); location.reload(); 1")
    ok = st.until("typeof __of === 'undefined' && document.readyState === 'complete' && !!ME"
                  " && !document.querySelector('#shell').hidden", 30)
    got = ev("[store.get('recent', null), store.get('user') === ME.user.id]")
    check(ok and got == [None, True], f"and so does one whose browser another person used last ({got})")


def on_file(st: Stage, sid: int) -> None:
    """What a save that changes nothing leaves on file, and what cannot be emptied. (Until 2026-12-27 a move to the
    stage a site has erased the reason on file and began its days anew, and a verified answer could be emptied.)"""
    call = st.api.call

    def site() -> dict:
        return call("GET", f"/api/sites/{sid}")

    def refused(path: str, body: dict) -> int:
        try:
            call("PATCH", path, body)
        except urllib.error.HTTPError as e:
            return e.code
        return 200
    was = site(); call("PATCH", f"/api/sites/{sid}", {"stage": was["stage"]}); now = site()
    same = ("stage", "stage_reason", "stage_at")
    check(was["stage_reason"] and [now[k] for k in same] == [was[k] for k in same]
          and len(now["events"]) == len(was["events"]), "a move to the stage a site has changes nothing on file")
    call("PATCH", f"/api/sites/{sid}", {"stage": was["stage"], "reason": "smoke: signed on Friday"}); now = site()
    new = [(e["kind"], e["text"]) for e in now["events"][:len(now["events"]) - len(was["events"])]]
    check((now["stage_reason"], now["stage_at"]) == ("smoke: signed on Friday", was["stage_at"])
          and new == [("note", "LOI: smoke: signed on Friday")],
          f"a reason alone takes the place of the one on file, and the days go on being counted ({new})")
    rid = call("POST", "/api/site/Bell/DEMO-1/requests", {"kind": "zoning"})["id"]; path = f"/api/requests/{rid}"
    for body in ({"status": "requested"}, {"status": "received", "response": "It is AG."},
                 {"status": "verified", "result": {"zoning": "AG"}}):
        call("PATCH", path, body)
    got = [refused(path, body) for body in ({"response": ""}, {"response": " \n"}, {"result": {}},
                                            {"result": {"zoning": " "}}, {"response": "It is AG-1."})]
    row = next(r for r in call("GET", "/api/site/Bell/DEMO-1/requests")["requests"] if r["id"] == rid)
    check(got == [400] * 4 + [200] and (row["status"], row["response"], row["result"]["zoning"]) ==
          ("verified", "It is AG-1.", "AG"), f"a verified answer can be corrected and not emptied ({got})")
    call("PATCH", path, {"status": "received"}); call("PATCH", path, {"status": "withdrawn"})


def main() -> None:
    stoppable(); T.make_index()
    st = Stage(); base, api, ev, until, go = st.base, st.api, st.ev, st.until, st.go
    try:
        if not st.up():
            sys.exit(1)
        # the demo workspace, seeded the way an analyst would: a project, a list, a stage, a deadline, a memo
        api.call("POST", "/api/login", {"email": "demo@acreai.com", "password": "portal-test-pw"})
        pid = api.call("POST", "/api/projects", {"name": "Smoke — Bell data center", "criteria_text": "Data center site 200 to 600 acres in Bell County, 150 MW"})["id"]
        imp = api.call("POST", f"/api/projects/{pid}/import", {"text": "Bell,DEMO-1\nBell,FLOOD-1\n"})
        sid = imp["ids"][0]
        api.call("PATCH", f"/api/sites/{sid}", {"stage": "loi", "reason": "smoke: owner signed"})
        api.call("POST", "/api/site/Bell/DEMO-1/tasks", {"title": "Order the survey", "due_at": "2020-01-01", "kind": "survey"})
        api.call("POST", "/api/reports", {"county": "Bell", "apn": "DEMO-1", "site_id": sid})
        api.call("POST", "/api/searches", {"text": "Data center site 200 to 600 acres in Bell County, 150 MW", "name": "Smoke search", "counts": {"analysed": 2, "matched": 0, "qualified": 0, "tier1": 0}, "keys": []})
        check(imp["added"] == 2, "seeded: a project with two sites, one at LOI, a deadline and a memo")
        # an alert of each of two kinds for the Alerts page's filters — written as the monitor writes them, into the store the server holds
        import sqlite3 as _sq
        _con = _sq.connect(os.environ["ACRE_PORTAL_DB"], timeout=30)
        _wsid = _con.execute("select workspace_id from sites where id=?", (sid,)).fetchone()[0]
        _con.execute("insert into alerts (workspace_id, site_id, at, kind, text, data_json, read) values (?,?,?,?,?,?,0)", (_wsid, sid, time.time() - 60, "deadline", "Overdue 2020-01-01: Order the survey — Bell DEMO-1", json.dumps({"county": "Bell", "apn": "DEMO-1"})))
        _con.execute("insert into alerts (workspace_id, site_id, at, kind, text, data_json, read) values (?,?,?,?,?,?,0)", (_wsid, sid, time.time() - 30, "site_changed", "Bell DEMO-1 moved 61 → 72 (INVESTIGATE → LIKELY GO)", json.dumps({"county": "Bell", "apn": "DEMO-1"})))
        # and what the monitor files of a county's rules, on a site and to a follower without one, and of a number gone
        _rules = {"county": "Bell", "was": {"standing": "own"},
                  "now": {"standing": "own", "lot": [], "nodes": 1, "verified": 1}}
        for _ago, _site, _kind, _text, _data in (
                (90, sid, "rules", "Bell County's rules changed", _rules),
                (95, None, "rules", "Bell County's rules changed", {**_rules, "followed": True}),
                (100, sid, "number_gone", "Bell DEMO-1: no tract has this number any more; its land is under DEMO-9",
                 {"county": "Bell", "apn": "DEMO-1", "now": "DEMO-9"})):
            _con.execute("insert into alerts (workspace_id, site_id, at, kind, text, data_json, read) "
                         "values (?,?,?,?,?,?,0)",
                         (_wsid, _site, time.time() - _ago, _kind, _text, json.dumps(_data)))
        _con.commit(); _con.close()

        # the browser
        if not st.open():
            sys.exit(1)
        check(until("!!document.querySelector('#email') && !!document.querySelector('#loginForm')", 60), "the sign-in page renders")
        st.sign_in("demo@acreai.com", "portal-test-pw")
        check(until("!document.querySelector('#rail').hidden && location.hash === '#/home' && !!document.querySelector('#homeForm')", 60), "signing in lands on Home with the rail")
        check(ev("document.querySelector('#wsName').textContent.trim().length > 0 && document.querySelectorAll('#rail a[data-nav]').length >= 14") is True, "the rail lists every page and the workspace is named")
        check(until("document.querySelector('#view').textContent.includes('Assigned to me')", 30), "Home carries the assigned-to-me card")
        # AI Search: the funnel, the table, the pipeline marks and their toggle
        q = "Data center site 200 to 600 acres in Bell County, 150 MW"
        check(go("#/search/" + urllib.parse.quote(q), "document.querySelectorAll('#view tbody tr').length > 0", 90), "a search renders its results")
        check(ev("document.querySelectorAll('#view .funnel .step').length >= 4 && document.querySelectorAll('#view .chip.static').length >= 2") is True, "the funnel's four counts and the chips are on the page")
        check(ev("!!document.querySelector('#hidePipe') && document.querySelectorAll('#view tr.inpipe').length >= 1 && [...document.querySelectorAll('#view thead th')].some(t => t.textContent === 'Stage')") is True,
              "the site already in a pipeline is marked with a Stage column and the hide toggle is offered")
        ev("document.querySelector('#hidePipe').click(); true")
        check(until("[...document.querySelectorAll('#view tr.inpipe')].every(t => t.hidden)", 5), "the toggle hides the marked rows")
        ev("document.querySelector('#hidePipe').click(); true")
        # where to look: the ask's hard requirements county by county, opened on demand
        ev("document.querySelector('#whereCard').open = true; document.querySelector('#whereCard').dispatchEvent(new Event('toggle')); true")
        check(until("document.querySelector('#whereOut').textContent.includes('meet the hard requirements')", 60)
              and ev("document.querySelectorAll('#whereOut tbody tr').length >= 1 && document.querySelector('#whereOut').textContent.includes('Bell')") is True,
              "the results page counts the matching parcels county by county")
        # the shortlist memo: the search's Tier 1 on one page under a share token
        check(ev("!!document.querySelector('#listMemo')") is True, "the results page offers the shortlist memo")
        _sl = api.call("POST", "/api/reports/search", {"text": q})
        _slh = api.call("GET", "/api/reports")
        check(_sl["sites"] >= 1 and any(r["id"] == _sl["id"] and r["kind"] == "shortlist" for r in _slh["reports"]), "the memo is written and listed as a shortlist memo")
        check(go("#/reports", "document.querySelectorAll('#rpBody tr').length >= 1", 60)
              and ev("[...document.querySelectorAll('#rpKind option')].some(o => o.value === 'shortlist') && [...document.querySelectorAll('#rpBody tr')].some(r => r.textContent.includes('Shortlist memo'))") is True,
              "the Reports page filters by kind and names the shortlist memo")
        check(go("#/search/" + urllib.parse.quote(q), "document.querySelectorAll('#view tbody tr').length > 0", 90), "the results come back after the Reports page")
        # the map's own screen: the results page carries the area as a chip, and the chip clears it
        ev("AREA = {bbox: [-97.6, 30.9, -97.3, 31.2], for: " + json.dumps(q) + "}; route(); true")
        check(until("!!document.querySelector('#areaClear') && document.querySelector('#areaClear').textContent.includes('inside the area on the map')", 60)
              and ev("document.querySelectorAll('#view tbody tr').length > 0") is True, "a search screened to a map area says so as a chip and still lists its parcels")
        ev("document.querySelector('#areaClear').click(); true")
        check(until("!document.querySelector('#areaClear') && document.querySelectorAll('#view tbody tr').length > 0", 60), "the chip clears the area and the whole state is screened again")
        # the ask painted county by county, on the map that already holds the county lines
        check(go("#/map", "!!document.querySelector('#mapAsk')", 90) and until("typeof MAP !== 'undefined' && !!MAP && !!MAP.getSource && !!MAP.getSource('counties')", 60),
              "the Map page offers to paint the ask by county, over the county lines it already draws")
        ev("document.querySelector('#mapAsk').click(); true")
        check(until("!!document.querySelector('#mapAskText table') && !!MAP.getLayer('county-fill')", 90)
              and ev("(() => { const g = MAP.getSource('counties')._data; const b = g.features.find(f => f.properties.name === 'Bell'); return g.features.length === 254 && !!b && b.properties.matched >= 1 && b.properties.per_1k > 0; })()") is True,
              "the shading and the table are the same count, joined onto every county in the state")
        check(ev("document.querySelector('#mapLegend').textContent.includes('none') && document.querySelector('#mapLegend').textContent.includes('A count, not a rate') && !document.querySelector('#mapAskM').disabled") is True,
              "the legend names its classes and the none class, and the rate can be asked for instead")
        ev("document.querySelector('#mapAsk').click(); true")
        check(until("!MAP.getLayer('county-fill') && document.querySelector('#mapLegend').hidden", 30), "unticking takes the shading and its legend away")
        check(go("#/search/" + urllib.parse.quote(q), "document.querySelectorAll('#view tbody tr').length > 0", 90), "the results come back after the map")
        # counties compared: ticking the county roll-up puts two side by side
        ev("document.querySelector('#whereCard').open = true; document.querySelector('#whereCard').dispatchEvent(new Event('toggle')); true")
        check(until("!!document.querySelector('#cmpGo') && document.querySelector('#cmpGo').disabled", 60), "the roll-up offers the comparison, refused until two counties are ticked")
        check(ev("!!document.querySelector('#whereOwn') && /own order|state floor/.test(document.querySelector('#whereOut').textContent)") is True,
              "each county in the roll-up carries the standing of its lot rules")
        ev("document.querySelector('#whereOwn').checked = true; document.querySelector('#whereOwn').dispatchEvent(new Event('change')); true")
        check(until("[...document.querySelectorAll('#whereOut tbody tr')].every(r => !r.hidden === /own order/.test(r.textContent))", 20),
              "the filter leaves only the counties read from their own order")
        ev("document.querySelector('#whereOwn').checked = false; document.querySelector('#whereOwn').dispatchEvent(new Event('change')); true")
        # why not this parcel: the card asks the index about one account
        ev("document.querySelector('#whyCard').open = true; document.querySelector('#whyCounty').value = 'Bell'; document.querySelector('#whyApn').value = 'FLOOD-1'; document.querySelector('#whyForm').dispatchEvent(new Event('submit')); true")
        check(until("document.querySelector('#whyOut').textContent.includes('hard requirements met')", 60)
              and ev("document.querySelectorAll('#whyOut tbody tr').length >= 3 && document.querySelector('#whyOut').textContent.includes('not met')") is True,
              "the card names the parcel, counts the requirements met and marks the ones it fails")
        ev("document.querySelector('#whyApn').value = 'NOPE-9'; document.querySelector('#whyForm').dispatchEvent(new Event('submit')); true")
        check(until("document.querySelector('#whyOut').textContent.includes('not in the index')", 40), "an account the index does not hold is answered in words, not an error")
        # the packet: each live site's memo bound into one document from the project page
        check(go(f"#/project/{pid}", "!!document.querySelector('#pktGo')", 60), "the project page offers the packet")
        ev("document.querySelector('#pktGo').click(); true")
        check(until("!!document.querySelector('#pkMake') && document.querySelectorAll('.pksel').length >= 1", 20)
              and ev("[...document.querySelectorAll('.pksel')].every(i => i.checked) && !document.querySelector('#pkMake').disabled") is True,
              "the drawer lists the live sites, ticked, ready to send")
        ev("document.querySelectorAll('.pksel').forEach(i => { i.checked = false; i.dispatchEvent(new Event('change')); }); true")
        check(until("document.querySelector('#pkMake').disabled && document.querySelector('#pkMsg').textContent.includes('at least one')", 20),
              "untick everything and the packet cannot be written")
        ev("(() => { const i = document.querySelector('.pksel'); i.checked = true; i.dispatchEvent(new Event('change')); })(); document.querySelector('#pkMake').click(); true")
        check(until("document.querySelector('#toast').textContent.includes('Packet ready')", 120), "one site ticked writes the packet and says so")
        _pkr = [r_ for r_ in api.call("GET", "/api/reports")["reports"] if r_["kind"] == "packet"]
        check(len(_pkr) == 1 and _pkr[0]["project_id"] == pid, f"the packet is listed as its own kind against the project ({_pkr[:1]})")
        api.call("DELETE", f"/api/reports/{_pkr[0]['id']}")
        check(go("#/search/" + urllib.parse.quote(q), "document.querySelectorAll('#view tbody tr').length > 0", 90), "the results come back after the packet")
        check(ev("(() => { const i = document.querySelector('#view .rsel'); if (!i) return 'no checkbox'; i.click(); const b = document.querySelector('#selBar'); return !b.hidden && document.querySelector('#selN').textContent === '1 selected' && location.hash.startsWith('#/search/'); })()") is True,
              "ticking a result shows the selection bar with the count and stays on the page")
        ev("document.querySelector('#selAdd').click(); true")
        check(until("document.querySelectorAll('#pp button').length >= 1", 20) and ev("document.querySelector('#pp button').click(); true") and until("document.querySelector('#toast').textContent.includes('already there')", 20),
              "Add to a project offers the projects and adds the ticked result, or says it is already there")
        # Saved searches: Run opens the results with what entered since the last run, the new row marked
        check(go("#/searches", "!!document.querySelector('#view .run')", 60), "Saved searches lists the seeded search with Run")
        ev("document.querySelector('#view .run').click(); true")
        check(until("location.hash.startsWith('#/search/') && !!document.querySelector('#sinceLine')", 90) and ev("document.querySelector('#sinceLine').innerText.includes('entered Tier 1') && document.querySelectorAll('#view .pill.new').length >= 1") is True,
              "Run opens the results, says what entered Tier 1 since the last run and marks the new row")
        inside_a_circle(st, q); left_behind(st, q); read_anew(st)
        # the Site Intelligence page
        check(go("#/site/Bell/DEMO-1", "document.querySelectorAll('#view .card').length > 3 && document.querySelector('#view').innerText.includes('ACRE SCORE')", 150), "the Site Intelligence page renders its cards and the score")
        check(ev("(t => t.includes('DEMO-1') && t.includes('Generate Report') && t.includes('Power') && t.includes('Water'))(document.querySelector('#view').innerText)") is True, "the page names the parcel, the memo button and the readiness reads")
        # a note from the site page itself, not only from the board's card drawer
        check(ev("!!document.querySelector('#noteCard') && !!document.querySelector('#sNoteGo')") is True, "the site page offers a note on a parcel already in a pipeline")
        ev("document.querySelector('#noteCard').open = true; document.querySelector('#noteCard').dispatchEvent(new Event('toggle')); document.querySelector('#sNote').value = 'Smoke note: the district was called.'; document.querySelector('#sNoteGo').click(); true")
        check(until("document.querySelector('#sNoteList').textContent.includes('the district was called')", 30), "the note lands on the parcel's record and the card lists it")
        a_letter_not_read(st); a_paper_with_a_no(st); its_own_line(st); in_plain_words(st)
        # the project board and the bulk-move bar
        check(go("#/projects", "!!document.querySelector('#funnel')", 60) and ev("document.querySelector('#funnel').textContent.includes('live') && document.querySelector('#funnel').textContent.includes('Identified')") is True, "the Projects page opens with the funnel across the pipelines")
        check(go(f"#/project/{pid}", "document.querySelectorAll('.scard').length >= 2", 60), "the project page renders the board with both sites")
        check(until("!!document.querySelector('#pjWeek') && document.querySelector('#pjWeek').innerText.includes('Digest for this project')", 30) and ev("document.querySelector('#pjWeek').innerText.includes('joined')") is True, "the project page reads its own week")
        check(ev("document.querySelector('#bulkBar') && document.querySelector('#bulkBar').hidden === true") is True, "the bulk bar is hidden until a card is ticked")
        ev("document.querySelector('.scard .sel').click(); true")
        check(until("document.querySelector('#bulkBar').hidden === false && document.querySelector('#bulkN').textContent.startsWith('1 selected')", 5), "ticking a card shows the bar with the count")
        # a project copied from the page: the drawer, the copy's page with the same board, then set aside again
        ev("document.querySelector('#copyProj').click(); true")
        check(until("!!document.querySelector('#cpName') && document.querySelector('#cpName').value.endsWith('(copy)') && document.querySelector('#cpSites').checked", 10), "Copy opens a drawer named for the copy with the sites coming along")
        ev("document.querySelector('#cpGo').click(); true")
        check(until("location.hash !== '#/project/" + str(pid) + "' && document.querySelector('#view h1') && document.querySelector('#view h1').textContent.includes('(copy)') && document.querySelectorAll('.scard').length >= 2", 30),
              "the copy opens on its own page with the same board")
        _cp_id = ev("+location.hash.split('/').pop()")
        if _cp_id:
            api.call("PATCH", f"/api/projects/{_cp_id}", {"archived": True})
        # the other pages
        # a card's drawer: who the site is assigned to, with the team listed (back on the live project — the copy above is set aside, and an archived project's sites leave the Sites list)
        check(go(f"#/project/{pid}", "document.querySelectorAll('.scard').length >= 2", 60), "the live project's board renders again after the copy was set aside")
        ev("document.querySelector('.scard b').click(); true")
        check(until("!!document.querySelector('#asgSel') && document.querySelectorAll('#asgSel option').length >= 2", 20), "a card's drawer offers who the site is assigned to, with the team listed")
        # follow the site from the same drawer: its moves and notes become alerts of the follower's own
        ev("document.querySelector('#watchBtn').click(); true")
        _apn_w = ev("document.querySelector('#drawer h2 a').textContent.trim().split(' ')[1]")
        check(until("!!document.querySelector('#watchBtn') && document.querySelector('#watchBtn').getAttribute('aria-pressed') === 'true'", 20)
              and [s["apn"] for s in api.call("GET", "/api/sites?watching=1")["sites"]] == [_apn_w], "Follow on the drawer makes the site one the caller follows, and the sites read says so")
        ev("document.querySelector('#watchBtn').click(); true")
        check(until("!!document.querySelector('#watchBtn') && document.querySelector('#watchBtn').getAttribute('aria-pressed') === 'false'", 20)
              and not api.call("GET", "/api/sites?watching=1")["sites"], "pressing it again stops following")
        ev("const c = document.querySelector('#drawerClose'); if (c) c.click(); true")
        _site = api.call("GET", "/api/site/Bell/DEMO-1")
        ev("document.querySelector('#topQ').value = " + json.dumps(f"{_site['lat']:.5f}, {_site['lon']:.5f}") + "; document.querySelector('#topSearch').requestSubmit(); true")
        check(until("location.hash.startsWith('#/locate/') && document.querySelectorAll('#view tbody tr').length >= 1", 60) and ev("document.querySelector('#view tbody tr').textContent.includes('DEMO-1') && document.querySelector('#view h1').textContent.includes('Find a parcel')") is True,
              "a pair of coordinates in the search box finds the parcel under it")
        # the same page where the index holds the outline of the tract under the point (the made-up index holds none)
        _words = ("[[...document.querySelectorAll('#view tbody tr')].map(r => r.lastElementChild.textContent), "
                  "document.querySelector('#view .tbl + p').textContent]")
        _by_centroid = ev(_words)
        ev("(() => { const ask = api; api = async (p, o) => { if (!p.startsWith('/api/locate')) return ask(p, o); "
           "api = ask; const r = await ask(p, o), first = r.parcels[0]; r.note = 'the point lies on the first tract'; "
           "r.parcels = [{...first, on_it: true}, first]; return r; }; "
           "location.hash = '#/locate/31.05,-97.45'; })(); true")
        until("document.querySelectorAll('#view tbody tr').length === 2", 20)
        _by_outline = ev(_words)
        check(_by_centroid[0][0].endswith(" ft") and "not always the parcel under the point" in _by_centroid[1]
              and _by_outline[0][0] == "the point is on it" and _by_outline[0][1].endswith(" ft")
              and _by_outline[1].startswith("The point lies on the first tract. The centroids within ")
              and "not always" not in _by_outline[1],
              f"the page says whether the point lies on the first tract or only near its centroid ({_by_outline})")
        check(go("#/sites", "document.querySelectorAll('.ssel').length >= 2 && !!document.querySelector('#asgBar') && document.querySelectorAll('#asgWho option').length >= 2", 60)
              and ev("(() => { document.querySelector('.ssel').click(); const b = document.querySelector('#asgBar'); return !b.hidden && document.querySelector('#asgN').textContent.startsWith('1 selected') && location.hash.startsWith('#/sites'); })()") is True,
              "the Sites page lists a checkbox per site; ticking one shows the assign bar with the team listed and does not open the site")
        check(ev("[...document.querySelectorAll('#view th')].some(t => t.textContent.trim() === 'At stage') && [...document.querySelectorAll('#stBody tr')].every(r => / d$|stale$/.test(r.children[7].textContent.trim()))") is True, "the Sites list says how many days each site has sat at its stage")
        check(ev("(() => { const q = document.querySelector('#stQ'); q.value = 'FLOOD'; q.dispatchEvent(new Event('input')); return document.querySelectorAll('#stBody tr').length === 1 && document.querySelector('#stN').textContent.startsWith('1 of 2') && document.querySelector('#asgBar').hidden; })()") is True
              and ev("(() => { const q = document.querySelector('#stQ'); q.value = ''; q.dispatchEvent(new Event('input')); const s = document.querySelector('#stSort'); s.value = 'acres'; s.dispatchEvent(new Event('change')); return document.querySelectorAll('#stBody tr').length === 2 && !!document.querySelector('#sexpGo'); })()") is True,
              "a word filters the list to the one site that carries it and drops the tick on the hidden one; clearing it and sorting by acres lists both again beside the export")
        check(go("#/tasks", "!!document.querySelector('nav[aria-label=\"Task scopes\"]')", 60) and ev("document.querySelector('#view').innerText.includes('Order the survey')") is True, "Tasks lists the seeded deadline")
        check(ev("(() => { const i = document.querySelector('#view .tsel'); if (!i) return 'no checkbox'; i.click(); const b = document.querySelector('#tkBar'); return !b.hidden && document.querySelector('#tkN').textContent === '1 selected' && !!document.querySelector('#tkDone') && !!document.querySelector('#tkDue') && !!document.querySelector('#tkDueGo') && !!document.querySelector('#tkWho'); })()") is True,
              "ticking a task shows the bar with Mark done and the assign choice")
        check(go("#/digest", "!!document.querySelector('#dgCopy')", 60) and ev("document.querySelector('#view').innerText.includes('joined a pipeline')") is True, "the Digest reads the week")
        check(go(f"#/digest/7/{pid}", "!!document.querySelector('#dgCopy') && document.querySelector('#view').innerText.includes('Whole workspace')", 60) and ev("!!document.querySelector('#view a[href=\"#/project/" + str(pid) + "\"]')") is True, "the Digest page reads one project and offers the whole workspace")
        check(go("#/reports", "document.querySelectorAll('#view tbody tr').length >= 1", 60) and ev("!!document.querySelector('#view .rv') && !!document.querySelector('#rpKind')") is True, "Reports lists the memo with Revoke and the kind filter")
        check(go("#/alerts", "!!document.querySelector('#readAll') && document.querySelectorAll('#alList .al').length >= 2", 60)
              and ev("!!document.querySelector('nav[aria-label=\"Alert kinds\"] a[aria-current=\"page\"]') && !!document.querySelector('#alUnread') && !!document.querySelector('#alQ')") is True,
              "Alerts lists the seeded alerts with the kind chips, the unread toggle and the filter box")
        _opens = ev("""[...document.querySelectorAll('#alList .al')].map(c => { const to = c.querySelector('a.ul');
            return [c.querySelector('.up').textContent, to ? to.getAttribute('href') : 'nothing',
                    c.querySelector('.alTask') ? 'a task' : 'no task'].join(' | '); })""") or []
        check([x for x in _opens if "rules" in x or "listed" in x] == [
            "a county's rules | #/site/Bell/DEMO-1 | a task", "a county's rules | nothing | no task",
            "number no longer listed | #/site/Bell/DEMO-9 | a task"],
              f"an alert opens its own site, a gone number's the tract that lists its land, one on no tract none "
              f"({_opens})")
        check(go("#/alerts/deadline", "document.querySelectorAll('#alList .al').length === 1", 60) and ev("document.querySelector('#alList .al .up').textContent.trim() === 'deadline' && document.querySelector('#alSum').textContent.includes('deadline')") is True,
              "the deadline chip keeps the deadline alert alone and the summary says so")
        ev("document.querySelector('#alQ').value = 'moved'; document.querySelector('#alQ').dispatchEvent(new Event('input')); true")
        check(until("document.querySelectorAll('#alList .al').length === 0 && document.querySelector('#alList').textContent.includes('Nothing matches')", 20), "a word that no deadline alert carries leaves the deadline list empty and says so")
        check(go("#/alerts", "document.querySelectorAll('#alList .al').length >= 1", 60) and until("!!document.querySelector('.alTask')", 20), "an alert on a site offers Make a task")
        ev("document.querySelector('.alTask').click(); true")
        check(until("!!document.querySelector('#atGo') && document.querySelector('#atTitle').value.length > 0 && document.querySelector('#atDue').value.length === 10", 10), "the drawer opens with the alert's words as the title and a date a week out")
        _tk0 = len(api.call("GET", "/api/tasks?scope=open")["tasks"])
        ev("document.querySelector('#atTitle').value = 'Smoke: from the alert'; document.querySelector('#atGo').click(); true")
        check(until("document.querySelector('#toast').textContent.includes('Task set')", 20) and any(t_["title"] == "Smoke: from the alert" and t_["assigned_to"] for t_ in api.call("GET", "/api/tasks?scope=open")["tasks"]) and len(api.call("GET", "/api/tasks?scope=open")["tasks"]) == _tk0 + 1,
              "Set the task writes it on the alert's site, assigned to the person, and says so")
        check(go("#/alerts/all/unread", "!!document.querySelector('#alUnread') && document.querySelector('#alUnread').checked", 60) and until("document.querySelector('#alList').textContent.includes('Nothing unread')", 20),
              "the unread-only view opens from the hash with the toggle on, and says nothing is unread once the page has been read")
        check(go("#/knowledge", "!!document.querySelector('#view h1') && document.querySelector('#view h1').textContent.includes('Knowledge')", 60), "Knowledge renders")
        check(go("#/data", "document.querySelector('#view').innerText.includes('Monitoring')", 60) and ev("document.querySelector('#view').innerText.includes('has not run') && !!document.querySelector('#wsExport')") is True, "Data says the monitor has not run yet and offers the workspace export")
        # what Acre knows about a county: the picker and the table on the Data page
        check(until("!!document.querySelector('#covSel') && document.querySelectorAll('#covSel option').length >= 2", 30), "the Data page offers the county picker")
        ev("(() => { const s = document.querySelector('#covSel'); s.value = 'Bell'; s.dispatchEvent(new Event('change')); return true; })()")
        check(until("document.querySelector('#covOut').textContent.includes('Flood zones') && document.querySelector('#covOut').textContent.includes('parcels indexed')", 30)
              and ev("document.querySelectorAll('#covOut tbody tr').length >= 8") is True, "picking a county lists every read with its share")
        check(ev("!!document.querySelector('#covRules') && /own order|state floor/.test(document.querySelector('#covRules').textContent) && /\\d+ of \\d+ cited nodes verified/.test(document.querySelector('#covRules').textContent)") is True,
              "the county's lot rules say whether they are its own or the state's floor, with the cited nodes counted")
        told = json.dumps({"encoded": True, "standing": "the county's own order", "lot_rules": [{
            "water": "individual_well", "sewer": "ossf_septic", "acres": 2.0, "place": "beside the lake"}],
            "well_minimums": [{"said": "3 acres for a well (Sample District)"}]})
        ev("(() => { const ask = api; api = async (p, o) => { const r = await ask(p, o); "
           "if (p.startsWith('/api/coverage?county=')) { api = ask; r.rules = " + told + "; } return r; }; "
           "document.querySelector('#covSel').dispatchEvent(new Event('change')); return true; })()")
        check(until("(document.querySelector('#covRules') || {textContent: ''}).textContent.includes("
                    "'individual well 2.00 ac beside the lake · the groundwater district asks 3 acres for a well "
                    "(Sample District)')", 30),
              "a rule written for a part of the county is told with the place, and the district's minimum beside it")
        # the county brief: the same county on one shareable page
        ev("window.__brief = null; window.open = u => { window.__brief = u; return null; }; true")
        check(until("!!document.querySelector('#covBrief') && !document.querySelector('#covBrief').disabled", 20), "the brief is offered once a county is picked")
        check(until("!!document.querySelector('#covFollow') && !document.querySelector('#covFollow').disabled", 20)
              and ev("document.querySelector('#covFollow').textContent === 'Follow this county'") is True, "the county can be followed from the Data page")
        ev("document.querySelector('#covFollow').click(); true")
        check(until("document.querySelector('#toast').textContent.includes('Following Bell')", 20)
              and ev("document.querySelector('#covFollow').textContent === 'Following'") is True
              and any(x_["county"] == "Bell" for x_ in api.call("GET", "/api/counties/watching")["counties"]),
              "following says so, marks the button and is on the list")
        ev("document.querySelector('#covFollow').click(); true")
        check(until("document.querySelector('#toast').textContent.includes('No longer following')", 20)
              and not api.call("GET", "/api/counties/watching")["counties"], "unfollowing takes it off again")
        ev("document.querySelector('#covBrief').click(); true")
        check(until("document.querySelector('#toast').textContent.includes('County brief ready')", 60) and ev("(window.__brief || '').startsWith('/r/')") is True,
              "the brief is written and opened under its own share link")
        _cbr = [r_ for r_ in api.call("GET", "/api/reports")["reports"] if r_["kind"] == "county"]
        check(len(_cbr) == 1 and _cbr[0]["county"] is None and _cbr[0]["apn"] is None and "Bell" in _cbr[0]["title"], f"the brief is listed as its own kind of memo ({_cbr[:1]})")
        api.call("DELETE", f"/api/reports/{_cbr[0]['id']}")
        check(go("#/", "document.querySelector('#view').textContent.includes('Waiting the longest')", 60) and ev("document.querySelector('#view').textContent.includes('No live site has sat') || document.querySelector('#view').textContent.includes(' d at ')") is True, "Home carries the sites waiting the longest, or says none has")
        check(go("#/settings", "!!document.querySelector('#whList') && !!document.querySelector('#whGo')", 60) and ev("document.querySelector('#view').innerText.includes('API keys') && !!document.querySelector('#ks') && !!document.querySelector('#tfa') && !!document.querySelector('#wreq')") is True, "Settings shows the keys with their scope, the two-factor card with the workspace requirement, and the webhooks card")
        check(ev("!!document.querySelector('#sess') && document.querySelectorAll('#sess tbody tr').length >= 1 && document.querySelector('#sess').textContent.includes('this device') && document.querySelector('#sess').textContent.includes('Chrome')") is True,
              "Settings lists where this person is signed in, with this device marked and named")
        check(ev("!!document.querySelector('#cal') && !!document.querySelector('#calGo') && document.querySelector('#cal').textContent.includes('No link yet')") is True, "Settings offers the calendar feed, not yet issued")
        ev("document.querySelector('#calGo').click(); true")
        check(until("document.querySelector('#calRes').textContent.includes('shown once') && document.querySelectorAll('#calRes .mono').length === 2 && !!document.querySelector('#calOff')", 20),
              "issuing a link shows the two feed addresses once and offers the removal")
        _cal_url = ev("document.querySelector('#calRes .mono b').textContent")
        _cal = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(_cal_url), timeout=30) if isinstance(_cal_url, str) and _cal_url else None
        check(_cal is not None and _cal.status == 200 and _cal.headers.get_content_type() == "text/calendar" and b"BEGIN:VCALENDAR" in _cal.read(), "the feed address answers a calendar app with an iCalendar document")
        check(go("#/team", "document.querySelectorAll('#view tbody tr').length >= 1", 60) and ev("[...document.querySelectorAll('#view th')].some(t => t.textContent.trim() === 'Signed in') && [...document.querySelectorAll('#view th')].some(t => t.textContent.trim() === 'Deadlines') && [...document.querySelectorAll('#view tbody tr td')].some(t => /\\d+ devices?/.test(t.textContent))") is True,
              "Team counts each person's devices")
        check(until("!!document.querySelector('#acList p') && document.querySelector('#acSum').textContent.includes('line')", 20) and ev("!!document.querySelector('#acQ') && !!document.querySelector('#acCsv') && document.querySelector('#acList').textContent.includes('signed in')") is True,
              "Team lists the audit log with its filters and the CSV download")
        ev("document.querySelector('#acQ').value = 'zzz-no-such-line'; document.querySelector('#acQ').dispatchEvent(new Event('input')); true")
        check(until("document.querySelector('#acList').textContent.includes('Nothing matches') && document.querySelector('#acSum').textContent.startsWith('0 ')", 20), "a word no line carries empties the log and the count says nought")
        # a read that returns after the page has moved on never lands: bump the navigation token under a live read and watch it stay pending
        check(ev("(async () => { const n0 = NAV; const p = api('/api/me'); NAV++; const r = await Promise.race([p.then(() => 'landed'), new Promise(res => setTimeout(() => res('held'), 1500))]); NAV = n0; return r; })()") == "held",
              "a read that comes back after a route change is held, so a slow page never paints over the next one")
        st.tap(); on_file(st, sid); where_it_was_pressed(st); pressed_twice(st, q)
        one_after_another(st, q); asked_inside(st, q)
        on_the_board(st, pid); told_once(st)
        # the portal as an external consultant: Home renders with no refusal and the rail keeps to their pages
        _cx = api.call("POST", "/api/team", {"email": "consult-smoke@example.com", "name": "Smoke Consultant", "role": "external"})
        api.call("PATCH", f"/api/projects/{pid}", {"members": [_cx["id"]]})
        _ca = Api(base); _ca.call("POST", "/api/login", {"email": "consult-smoke@example.com", "password": _cx["temporary_password"]}); _ca.call("POST", "/api/password", {"password": "consult-smoke-pw-1"})
        errs = ev("__errs"); left_by_one(st)                    # (signing out loads the page anew, and its list goes)
        st.sign_in("consult-smoke@example.com", "consult-smoke-pw-1")
        check(until("!!document.querySelector('#view h1') && document.querySelector('#view h1').textContent.length > 0 && document.querySelector('#whoami').textContent.includes('external')", 60)
              and ev("!document.querySelector('#toast').textContent.includes('needs one of') && [...document.querySelectorAll('#rail a[data-nav]')].filter(a => !a.hidden).map(a => a.dataset.nav).join(',')") == "home,assemble,projects,searches,sites,reports,alerts,digest,settings",
              "a consultant signs in to a page that renders with no refusal, and the rail keeps to their pages")
        check(go(f"#/site/Bell/DEMO-1", "!!document.querySelector('#acqH')", 90) and ev("document.querySelector('#acqCard').textContent.includes('the client')") is True, "a consultant's site page says the negotiation is the client's without asking for it")
        copies = {r["guest_token"] for r in api.call("GET", "/api/reports")["reports"]} - {None}
        read = go("#/reports", "document.querySelectorAll('#rpBody a[href^=\"/r/\"]').length > 0", 60)
        links = ev("[...document.querySelectorAll('#rpBody a[href^=\"/r/\"]')].map(a => a.getAttribute('href').split(/[/.]/)[2])")
        check(read and set(links) <= copies and ev("document.querySelector('#view').textContent.includes('is not in it')")
              is True, "of a project's memos a consultant is given the links of the copies alone, and is told what they are")
        api.call("PATCH", f"/api/projects/{pid}", {"members": []})
        check(go("#/site/Bell/DEMO-1", "(document.querySelector('#verifyCard') || {textContent: ''}).textContent"
                                       ".includes('is not shown to you')", 90)
              and ev("['#researchCard', '#acqCard', '#roomCard', '#kbCard'].every(c => document.querySelector(c).hidden)") is True,
              "off the project one card of the tract's page says that the client's file of it is not shown to them")
        errs = [*errs, *ev("__errs")]
        check(not errs, f"no uncaught script error on any page ({errs})"); another_comes(st)
    finally:
        st.close()
    import smoke_present
    smoke_present.held(Stage, check)
    print("portal smoke passed" if not _fails else f"{_fails} portal smoke check(s) failed")
    sys.exit(1 if _fails else 0)


if __name__ == "__main__":
    main()
