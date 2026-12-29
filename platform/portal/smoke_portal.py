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
import glob, http.cookiejar, io, json, os, shutil, signal, socket, sqlite3, subprocess, sys, tempfile, time
import urllib.parse, urllib.request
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

    def ev(self, expr: str):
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

    def sign_in(self, email: str, password: str) -> None:
        """The sign-in form filled and sent, with every script error from here on collected."""
        self.ev("window.__errs = []; addEventListener('error', e => __errs.push('error: ' + e.message)); "
                "addEventListener('unhandledrejection', e => __errs.push("
                "'rejection: ' + (e.reason && e.reason.message || e.reason))); true")
        self.ev(f"document.querySelector('#email').value = {json.dumps(email)}; "
                f"document.querySelector('#pw').value = {json.dumps(password)}; "
                "document.querySelector('#loginForm button[type=submit]').click(); true")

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


def stoppable() -> None:
    """A run that is stopped (a job past its time) closes its portals and its browsers on the way out, and every check
    that it came to stands in the log."""
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)


# what the pages send from here on, kept in window.__sent (a file asked for is not downloaded)
SENT = """window.__sent = []; (() => {
  const ask = api;
  api = (path, o) => { __sent.push([path, (o || {}).body || null]); return ask(path, o); };
  download = (path, body) => { __sent.push([path, body]); };
  window.__plain = () => { api = ask; };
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
        a_letter_not_read(st); a_paper_with_a_no(st)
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
        # the portal as an external consultant: Home renders with no refusal and the rail keeps to their pages
        _cx = api.call("POST", "/api/team", {"email": "consult-smoke@example.com", "name": "Smoke Consultant", "role": "external"})
        api.call("PATCH", f"/api/projects/{pid}", {"members": [_cx["id"]]})
        _ca = Api(base); _ca.call("POST", "/api/login", {"email": "consult-smoke@example.com", "password": _cx["temporary_password"]}); _ca.call("POST", "/api/password", {"password": "consult-smoke-pw-1"})
        ev("document.querySelector('#logout').click(); true")
        check(until("document.querySelector('#login') && !document.querySelector('#login').hidden", 20), "sign out returns to the sign-in page")
        ev("location.hash = '#/'; document.querySelector('#email').value = 'consult-smoke@example.com'; document.querySelector('#pw').value = 'consult-smoke-pw-1'; document.querySelector('#loginForm button[type=submit]').click(); true")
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
        errs = ev("__errs")
        check(isinstance(errs, list) and not errs, f"no uncaught script error on any page ({errs if isinstance(errs, list) else 'not read'})")
    finally:
        st.close()
    import smoke_present
    smoke_present.held(Stage, check)
    print("portal smoke passed" if not _fails else f"{_fails} portal smoke check(s) failed")
    sys.exit(1 if _fails else 0)


if __name__ == "__main__":
    main()
