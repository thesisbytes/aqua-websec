"""Customer agents, found by file.

Every module in this folder lists AGENTS, each an Agent with a name, a one-line
about, and run(task, kind, shop, watch) returning the episode dict (loop, task,
reported_done, verified_done, steps, refused, history). Drop a file in and it
gets a lane in the control room and a --loop choice in aqua.run.

Folders outside the repo load the same way: --agents PATH or AQUA_AGENTS
(aqua/plugins.py). python -m aqua.new agent NAME writes a starting file and
python -m aqua.check PATH tries it for free.
"""
import importlib
import pkgutil
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Agent:
    name: str
    about: str
    run: Callable
    fake_ok: bool = True  # can it run on the scripted fake model?


def packaged():
    found = {}
    names = sorted((m.name for m in pkgutil.iter_modules(__path__)), key=lambda n: (n != "builtin", n))
    for n in names:
        for a in getattr(importlib.import_module(f"{__name__}.{n}"), "AGENTS", []):
            found[a.name] = a
    return found


AGENTS, FOLDERS, REPORT = {}, [], []


def reload(dirs=None):
    from aqua import plugins
    if dirs is not None:
        FOLDERS[:] = dirs
    extra, report = plugins.load_dirs([*plugins.env_dirs("AQUA_AGENTS"), *FOLDERS], "AGENTS", Agent)
    AGENTS.clear()
    AGENTS.update({**packaged(), **extra})
    REPORT[:] = report
    return report


reload()
