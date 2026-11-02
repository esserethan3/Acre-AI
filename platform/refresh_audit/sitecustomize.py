"""The refresh's input audit (oilfield-water round 8, step 75). platform/refresh.sh puts this folder first on PYTHONPATH,
so Python imports it at start-up in every builder the refresh runs. It logs, one JSON line each, to REFRESH_AUDIT_LOG:

  open    a file under the repository opened, with its mode and whether it was there;
  stat    a path under the repository looked for and not found (os.path.exists, isfile, getsize, lexists, glob);
  list    a directory under the repository listed or walked that is not there;
  write   a file renamed into place, a directory made, a file removed or a parquet table written;
  exec    a program started, with whether it is on PATH;
  import  a module the repository's own code imports that Python cannot find.

No audit event fires for a stat, nor for a file pyarrow opens in C++, so os.stat, os.lstat and pyarrow.parquet's
readers and writer are wrapped to log them too: a builder that carries on without an input usually asks os.path.exists() first, or
reads the parquet inside a try. A module that is missing is caught by a finder placed last on sys.meta_path, and logged
only when the import came from the repository (a library's own optional imports are its business).
platform/bulk/refresh_inputs.py reads the log into the source's inputs record.

It does nothing but run the sitecustomize it shadows unless REFRESH_AUDIT_LOG is set, and it never raises: a fault here
is swallowed rather than allowed to break a builder.
"""
import json
import os
import shutil
import sys

_LOG = os.environ.get("REFRESH_AUDIT_LOG")
_ROOT = os.path.abspath(os.environ.get("REFRESH_AUDIT_ROOT") or os.getcwd())
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC


def _chain() -> None:
    """Run the sitecustomize this one shadows, if there is one (Debian's Python ships an empty one; setup-python's none)."""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        for d in sys.path:
            if not d or os.path.abspath(d) == here:
                continue
            p = os.path.join(d, "sitecustomize.py")
            if os.path.isfile(p):
                with open(p, encoding="utf-8") as fh:
                    exec(compile(fh.read(), p, "exec"), {"__name__": "sitecustomize", "__file__": p})
                return
    except Exception:                                   # noqa: BLE001  (the audit must never break a builder)
        pass


def _by() -> str:
    """The builder: the script and its first argument, as refresh.sh starts it."""
    try:
        a = list(sys.argv[:2]) or ["?"]
        a[0] = os.path.relpath(a[0], _ROOT) if os.path.isabs(a[0]) and a[0].startswith(_ROOT + os.sep) else a[0]
        return " ".join(a) if a[0] != "-c" else "python -c (refresh.sh)"
    except Exception:                                   # noqa: BLE001
        return "?"


def _w(rec: dict) -> None:
    try:
        with open(_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({**rec, "by": _by()}) + "\n")
    except Exception:                                   # noqa: BLE001
        pass


def _under(p):
    """p as an absolute path when it lies under the repository (and is neither the log nor a bytecode cache), else None."""
    try:
        if p is None or isinstance(p, int):
            return None
        a = os.path.abspath(os.fsdecode(p))
        return a if a.startswith(_ROOT + os.sep) and a != _LOG and "__pycache__" not in a else None
    except Exception:                                   # noqa: BLE001
        return None


def _hook(event, args):
    try:
        if event == "open":                             # builtins.open, io.open, os.open (whose mode is None: its flags say)
            p = _under(args[0])
            if p:
                mode = args[1]
                if mode is None:
                    mode = "w" if len(args) > 2 and isinstance(args[2], int) and args[2] & _WRITE_FLAGS else "r"
                writes = any(c in str(mode) for c in "wax+")    # a file about to be written is not looked for
                _w({"ev": "open", "path": p, "mode": str(mode), "exists": True if writes else os.path.exists(p)})
        elif event in ("os.listdir", "os.scandir"):        # os.walk and glob list through os.scandir
            p = _under(args[0]) if args and isinstance(args[0], (str, bytes, os.PathLike)) else None
            if p and not os.path.isdir(p):
                _w({"ev": "list", "path": p, "exists": False})
        elif event in ("os.rename", "os.mkdir", "os.remove", "shutil.rmtree"):
            p = _under(args[1] if event == "os.rename" else args[0])
            if p:
                _w({"ev": "write", "path": p, "op": event})
        elif event == "subprocess.Popen":
            exe, a = args[0], args[1]
            first = exe if exe else (a[0] if isinstance(a, (list, tuple)) and a else str(a).split()[0])
            prog = os.path.basename(os.fsdecode(first))
            _w({"ev": "exec", "prog": prog, "found": bool(shutil.which(os.fsdecode(first)))})
    except Exception:                                   # noqa: BLE001
        pass


def _wrap_stat() -> None:
    """os.stat and os.lstat, each logging a path under the repository it does not find: exists, isfile, getsize and the
    like call the first, glob's literal parts and lexists the second."""
    for name in ("stat", "lstat"):
        real = getattr(os, name)

        def logged(path, *a, _real=real, **k):
            try:
                return _real(path, *a, **k)
            except FileNotFoundError:
                p = _under(path) if k.get("dir_fd") is None else None
                if p:
                    _w({"ev": "stat", "path": p, "exists": False})
                raise
        setattr(os, name, logged)


class _ParquetFinder:
    """Wraps pyarrow.parquet's readers and its writer once it is imported, to log the file each one opens: pyarrow opens
    files in C++, where no audit event fires. A meta-path finder that only ever answers for that one module."""

    READ = ("read_table", "read_schema", "read_metadata")
    WRITE = ("write_table",)

    def find_spec(self, name, path=None, target=None):
        if name != "pyarrow.parquet":
            return None
        try:
            import importlib.util
            sys.meta_path.remove(self)
            try:
                spec = importlib.util.find_spec(name)
            finally:
                sys.meta_path.insert(0, self)
            if spec is None or spec.loader is None or not hasattr(spec.loader, "exec_module"):
                return spec
            loader, finder = spec.loader, self

            class _Loader:
                def create_module(self, s):
                    return loader.create_module(s)

                def exec_module(self, module):
                    loader.exec_module(module)
                    finder._patch(module)
            spec.loader = _Loader()
            return spec
        except Exception:                               # noqa: BLE001
            return None

    def _patch(self, module):
        for n in self.READ + self.WRITE:
            f = getattr(module, n, None)
            if f is None:
                continue

            def wrapped(*a, _f=f, _write=n in self.WRITE, **k):
                try:
                    src = (a[1] if len(a) > 1 else k.get("where")) if _write else (a[0] if a else k.get("source"))
                    p = _under(src) if isinstance(src, (str, bytes, os.PathLike)) else None
                    if p and _write:
                        _w({"ev": "write", "path": p, "op": "pyarrow.parquet.write_table"})
                    elif p:
                        _w({"ev": "open", "path": p, "mode": "r", "exists": os.path.exists(p)})
                except Exception:                       # noqa: BLE001
                    pass
                return _f(*a, **k)
            try:
                setattr(module, n, wrapped)
            except Exception:                           # noqa: BLE001
                pass


class _MissingModule:
    """Last on sys.meta_path, so it is asked only when every finder before it found nothing. It asks any finder added
    after it, and logs the module only if none finds it and the import came from the repository's own code: the
    nearest Python frame is under the repository AND its line imports the module. A compiled library's own optional
    import (pyarrow's of pandas, from Cython) leaves no frame of its own, so without the second test it was pinned on the
    builder line that called the library, and failed the first gwdb run on the runner (round 8, step 75)."""

    def find_spec(self, name, path=None, target=None):
        try:
            after = sys.meta_path[sys.meta_path.index(self) + 1:]
            for f in after:
                spec = f.find_spec(name, path, target) if hasattr(f, "find_spec") else None
                if spec is not None:
                    return spec
            fr = sys._getframe(1)
            while fr is not None and ("importlib" in fr.f_code.co_filename or fr.f_code.co_filename.startswith("<")):
                fr = fr.f_back
            fn = os.path.abspath(fr.f_code.co_filename) if fr is not None else ""
            if fn.startswith(_ROOT + os.sep) and "refresh_audit" not in fn and _imports(fn, fr.f_lineno, name):
                _w({"ev": "import", "module": name, "found": False, "from": os.path.relpath(fn, _ROOT)})
        except Exception:                               # noqa: BLE001
            pass
        return None


def _imports(path: str, line_no: int, name: str) -> bool:
    """Whether the source line imports the module by name: `import x`, `from x import`, or import_module/__import__."""
    import linecache
    import re
    line = linecache.getline(path, line_no)
    top = re.escape(name.split(".")[0])
    return bool(re.search(rf"\b(import|from)\s+[\w., ]*\b{top}\b", line) or "import_module(" in line
                or "__import__(" in line)


_chain()
if _LOG:
    try:
        sys.addaudithook(_hook)
        _wrap_stat()
        sys.meta_path.insert(0, _ParquetFinder())
        sys.meta_path.append(_MissingModule())
    except Exception:                                   # noqa: BLE001
        pass
