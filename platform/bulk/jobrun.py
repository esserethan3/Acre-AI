#!/usr/bin/env python3
"""
jobrun — what a long job is actually doing, and whether it is actually alive.
    python3 platform/bulk/jobrun.py --list
    python3 platform/bulk/jobrun.py --show <run_id>
    python3 platform/bulk/jobrun.py --wait <run_id> [--timeout 7200]
    python3 platform/bulk/jobrun.py --reap          # mark dead runs stalled/failed

THE BUG THIS EXISTS FOR. Waiting on a job by pattern-matching the process
table — `pgrep -f taxroll_recheck` — matches the WAITER'S OWN command line,
because the waiter's shell command contains the pattern. The loop therefore
never ends: it sees itself, reports the job still running, and sleeps forever
while the job has been finished for hours. That is not a cosmetic bug. It
turns "the job is running" into a statement with no evidence behind it, and
every decision downstream inherits the error.

So liveness here is never a pattern. A run records its pid AND that pid's
start time, read from /proc; a pid that has been recycled has a different
start time and is correctly reported dead. Nothing matches on text.

A HEARTBEAT IS NOT PROGRESS. The two are recorded separately and mean
different things: `beat` says the worker is still executing, `progress` says
it finished a unit of work. A worker that beats for an hour without its
progress counter moving is STALLED, which is a different failure from a
crash and needs a different response. Terminal success additionally requires
the run's own validator to pass, so a process that exits 0 having written
nothing usable is `failed`, not `succeeded`.

States: queued, running, stalled, succeeded, failed, blocked.
  blocked — an external dependency refused (a district serving a challenge
  page); the work is not broken and retrying it on a timer is not useful.
"""
from __future__ import annotations
import argparse, errno, json, os, socket, sys, time, uuid

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CAD = os.path.join(ROOT, "cad_local")
RUNS = os.path.join(CAD, "jobs", "runs.json")
LOCKS = os.path.join(CAD, "jobs", "locks")

QUEUED, RUNNING, STALLED, SUCCEEDED, FAILED, BLOCKED = (
    "queued", "running", "stalled", "succeeded", "failed", "blocked")
TERMINAL = (SUCCEEDED, FAILED, BLOCKED)
STALL_AFTER = 1800.0          # no heartbeat for this long: the worker is gone or wedged
NO_PROGRESS_AFTER = 5400.0    # beating but no completed unit for this long: stalled


# ---------------------------------------------------------------- process identity
def _start_ticks(pid: int) -> int | None:
    """Field 22 of /proc/<pid>/stat: when this pid started, in clock ticks.

    The pid alone is not an identity — pids are reused, and a waiter that
    trusts a bare pid will eventually watch an unrelated process. The pair
    (pid, start time) is unique for the life of the machine."""
    try:
        with open(f"/proc/{pid}/stat", "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    # the comm field may contain spaces and parentheses; everything after the
    # last ')' is fixed-width, so count from there rather than splitting naively
    tail = data[data.rfind(b")") + 2:].split()
    return int(tail[19]) if len(tail) > 19 else None


def whoami() -> dict:
    pid = os.getpid()
    return {"pid": pid, "start_ticks": _start_ticks(pid), "host": socket.gethostname(),
            "argv": " ".join(sys.argv)[:300]}


def alive(worker: dict) -> bool:
    """Is THAT worker still running — not 'is something with a similar name'."""
    pid, ticks = worker.get("pid"), worker.get("start_ticks")
    if not pid:
        return False
    if worker.get("host") and worker["host"] != socket.gethostname():
        return False                      # another machine: cannot tell, do not claim alive
    now = _start_ticks(pid)
    if now is None:
        return False                      # the pid is gone
    return ticks is None or now == ticks   # a different start time means the pid was reused


# ---------------------------------------------------------------- the run file
def _read() -> dict:
    try:
        with open(RUNS, encoding="utf-8") as fh:
            return json.load(fh) or {}
    except (OSError, ValueError):
        return {}


def _write(data: dict) -> None:
    os.makedirs(os.path.dirname(RUNS), exist_ok=True)
    tmp = RUNS + f".{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
    os.replace(tmp, RUNS)


def _update(run_id: str, **fields):
    """Read-modify-write under the runs lock, so two workers cannot clobber."""
    import fcntl
    os.makedirs(os.path.dirname(RUNS), exist_ok=True)
    with open(RUNS + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = _read()
        run = data.setdefault(run_id, {})
        run.update(fields)
        _write(data)
        return run


class Run:
    """One long job's state, durable across a restart of anything."""

    def __init__(self, name: str, run_id: str | None = None, total: int | None = None,
                 outputs: tuple = (), max_retries: int = 2):
        self.id = run_id or f"{name}-{time.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}"
        self.name = name
        _update(self.id, name=name, state=QUEUED, started=time.time(), stage="starting",
                worker=whoami(), beat=time.time(), progress=0, total=total,
                progress_at=time.time(), done=[], retries={}, outputs=list(outputs),
                exit_code=None, why=None, checkpoint=None)

    # -- what the worker reports -------------------------------------------
    def stage(self, stage: str) -> None:
        _update(self.id, stage=stage, state=RUNNING, beat=time.time())

    def beat(self) -> None:
        """Still executing. NOT a claim that anything has been accomplished."""
        _update(self.id, beat=time.time())

    def completed(self, unit: str, checkpoint: str | None = None) -> None:
        """A unit of work is finished and its output is on disk. This is the
        only call that moves `progress`, and the only thing a resume trusts."""
        import fcntl
        with open(RUNS + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            data = _read(); run = data.setdefault(self.id, {})
            done = run.setdefault("done", [])
            if unit not in done:
                done.append(unit)
            run.update(progress=len(done), progress_at=time.time(), beat=time.time(),
                       state=RUNNING, checkpoint=checkpoint or unit)
            _write(data)

    def retry(self, unit: str) -> int:
        """Count an attempt at `unit`; the caller decides when to stop."""
        import fcntl
        with open(RUNS + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            data = _read(); run = data.setdefault(self.id, {})
            r = run.setdefault("retries", {})
            r[unit] = r.get(unit, 0) + 1
            run["beat"] = time.time()
            _write(data)
            return r[unit]

    def blocked(self, unit: str, why: str) -> None:
        _update(self.id, beat=time.time())
        import fcntl
        with open(RUNS + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            data = _read(); run = data.setdefault(self.id, {})
            run.setdefault("blockers", {})[unit] = why[:300]
            _write(data)

    def finish(self, ok: bool, exit_code: int = 0, why: str | None = None,
               validate=None) -> str:
        """Terminal state. Success needs the OUTPUTS to be good, not just the
        exit code: a worker that exits 0 having written nothing usable has
        failed, and calling that success is how a broken pipeline looks fine."""
        state = SUCCEEDED if ok else FAILED
        if ok and validate is not None:
            try:
                good, detail = validate()
            except Exception as e:                      # noqa: BLE001
                good, detail = False, f"{type(e).__name__}: {e}"
            if not good:
                state, why = FAILED, f"outputs did not validate: {detail}"
        run = _read().get(self.id, {})
        if state == SUCCEEDED and run.get("blockers"):
            why = why or f"{len(run['blockers'])} unit(s) blocked by an external source"
        _update(self.id, state=state, exit_code=exit_code, why=why,
                finished=time.time(), beat=time.time())
        return state

    def done_units(self) -> list:
        return list(_read().get(self.id, {}).get("done") or [])


# ---------------------------------------------------------------- observation
def observed_state(run: dict, now: float | None = None) -> str:
    """What the run IS, as opposed to what it last wrote about itself. A
    crashed worker never gets to write `failed`, so the reader has to infer
    it — from process identity, then from the clock."""
    now = now or time.time()
    state = run.get("state", QUEUED)
    if state in TERMINAL:
        return state
    if not alive(run.get("worker") or {}):
        return FAILED if state == RUNNING else STALLED
    if now - (run.get("beat") or 0) > STALL_AFTER:
        return STALLED                               # alive but not beating
    if now - (run.get("progress_at") or 0) > NO_PROGRESS_AFTER:
        return STALLED                               # beating, but nothing finished
    return RUNNING


def wait(run_id: str, timeout: float = 7200.0, poll: float = 15.0) -> str:
    """Block until the run reaches a terminal or stalled state. Never matches
    on a command line, so it cannot see itself and wait forever."""
    end = time.time() + timeout
    while time.time() < end:
        run = _read().get(run_id)
        if not run:
            return "unknown"
        st = observed_state(run)
        if st in TERMINAL or st == STALLED:
            return st
        time.sleep(poll)
    return "timeout"


# ---------------------------------------------------------------- writer locks
class Held(Exception):
    pass


class lock_unit:
    """Exclusive claim on one county's artifacts, so two runs cannot rewrite
    the same file at once. O_EXCL, with the holder's identity inside, so a
    stale lock from a dead worker can be told apart from a live one."""

    def __init__(self, unit: str, steal_dead: bool = True):
        self.path = os.path.join(LOCKS, unit.replace(os.sep, "_") + ".lock")
        self.steal = steal_dead

    def __enter__(self):
        os.makedirs(LOCKS, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, json.dumps(whoami()).encode()); os.close(fd)
                return self
            except OSError as e:
                if e.errno != errno.EEXIST:
                    raise
                try:
                    with open(self.path, encoding="utf-8") as fh:
                        holder = json.load(fh)
                except (OSError, ValueError):
                    holder = {}
                if self.steal and not alive(holder):
                    os.unlink(self.path); continue      # the holder is dead; take it
                raise Held(f"{self.path} is held by pid {holder.get('pid')}")
        raise Held(self.path)

    def __exit__(self, *exc):
        try:
            os.unlink(self.path)
        except OSError:
            pass
        return False


# ---------------------------------------------------------------- CLI
def _fmt(run_id: str, run: dict) -> str:
    st = observed_state(run)
    n, tot = run.get("progress", 0), run.get("total")
    age = time.time() - (run.get("beat") or time.time())
    bits = [f"{st.upper():<9}", f"{run_id:<44}", f"{run.get('stage', '?')[:22]:<22}",
            f"{n}/{tot if tot is not None else '?'}"]
    if st in TERMINAL:
        bits.append(f"exit={run.get('exit_code')}")
    else:
        bits.append(f"last beat {age / 60:.0f}m ago")
    if run.get("why"):
        bits.append(str(run["why"])[:80])
    if run.get("blockers"):
        bits.append(f"{len(run['blockers'])} blocked")
    return "  ".join(bits)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--show")
    ap.add_argument("--wait")
    ap.add_argument("--timeout", type=float, default=7200.0)
    ap.add_argument("--reap", action="store_true", help="write the observed state of dead runs into the file")
    a = ap.parse_args()
    data = _read()
    if a.show:
        print(json.dumps(data.get(a.show, {}), indent=1, sort_keys=True)); return
    if a.wait:
        st = wait(a.wait, a.timeout); print(st)
        raise SystemExit(0 if st == SUCCEEDED else 1)
    if a.reap:
        n = 0
        for rid, run in data.items():
            st = observed_state(run)
            if st != run.get("state") and st in (FAILED, STALLED):
                _update(rid, state=st, why=run.get("why") or "the worker is gone; no terminal state was ever written")
                n += 1
        print(f"{n} run(s) reaped"); return
    for rid, run in sorted(data.items(), key=lambda kv: -(kv[1].get("started") or 0)):
        print(_fmt(rid, run))
    if not data:
        print("no runs recorded")


if __name__ == "__main__":
    main()
