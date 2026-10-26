"""Customer agents, found by file.

Every module in this folder lists AGENTS, each an Agent with a name, a one-line
about, and run(task, kind, shop, watch) returning the episode dict (loop, task,
reported_done, verified_done, steps, refused, history). Drop a file in and it
gets a lane in the control room and a --loop choice in aqua.run.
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


def load():
    found = {}
    names = sorted((m.name for m in pkgutil.iter_modules(__path__)), key=lambda n: (n != "builtin", n))
    for n in names:
        for a in getattr(importlib.import_module(f"{__name__}.{n}"), "AGENTS", []):
            found[a.name] = a
    return found


AGENTS = load()
