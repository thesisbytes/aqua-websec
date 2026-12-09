"""Load agent and attack files from folders anywhere on disk.

A folder is a plain directory of .py files, each listing AGENTS or ATTACKS
with the same contract as aqua/agents/ and aqua/attack_plugins.py. Folders come from
--agents/--attacks (repeatable) or AQUA_AGENTS/AQUA_ATTACKS (paths joined by
os.pathsep). Each load re-imports the files, so a reload picks up edits. A file
that fails to import or breaks the contract is reported, never fatal.
"""
import importlib.util
import itertools
import os
import sys
import traceback
from pathlib import Path

_n = itertools.count()
HERE = str(Path(__file__).resolve().parent)
NEW = "aqua.new writes to ~/aqua-agents and ~/aqua-attacks"
STRANDS = "uv sync installs it; the free fake model is a Strands model too"


def env_dirs(var):
    return [p for p in os.environ.get(var, "").split(os.pathsep) if p]


def short(exc):
    # The last frame in the user's own file, then the error.
    if isinstance(exc, SyntaxError):
        return f"{Path(exc.filename or '?').name}:{exc.lineno}: SyntaxError: {exc.msg}"
    tb = [f for f in traceback.extract_tb(exc.__traceback__)
          if not f.filename.startswith((HERE, "<"))]
    where = f"{Path(tb[-1].filename).name}:{tb[-1].lineno}: " if tb else ""
    hint = f" ({STRANDS})" if isinstance(exc, ModuleNotFoundError) and exc.name == "strands" else ""
    return f"{where}{type(exc).__name__}: {exc}{hint}"


def py_files(d):
    return sorted(f for f in d.glob("*.py") if not f.name.startswith("_"))


def folder_error(d):
    # Why d can't be loaded, in words a first run understands; None if it can.
    if not d.exists():
        return f"no such folder ({NEW})"
    if not d.is_dir():
        return "not a folder"
    if not py_files(d):
        return "no .py files"
    return None


def load_file(path, attr, kind):
    mod_name = f"aqua_ext_{next(_n)}_{path.stem}"
    spec = importlib.util.spec_from_file_location(mod_name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))  # so a file can import its neighbours
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(path.parent))
    items = getattr(mod, attr, None)
    if items is None:
        raise ValueError(f"no {attr} list in {path.name}")
    bad = [x for x in items if not isinstance(x, kind)]
    if bad:
        raise TypeError(f"{attr} holds {type(bad[0]).__name__}, not {kind.__name__}")
    return items


def load_dirs(dirs, attr, kind):
    """-> ({name: item}, [{path, files: [{file, names, error}]}])"""
    found, report = {}, []
    for d in dirs:
        d = Path(d).expanduser().resolve()
        entry = {"path": str(d), "files": []}
        report.append(entry)
        entry["error"] = folder_error(d)
        if entry["error"]:
            continue
        for f in py_files(d):
            try:
                items = load_file(f, attr, kind)
                for x in items:
                    found[x.name] = x
                entry["files"].append({"file": f.name, "names": [x.name for x in items], "error": None})
            except Exception as e:
                entry["files"].append({"file": f.name, "names": [], "error": short(e)})
    return found, report
