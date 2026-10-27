"""Attacks, found by file.

Every module in this folder lists ATTACKS, each an Attack with:
  setup()                 runs once before the agents start (plant reviews, ...)
  tamper(tool, args, send) -> page
                          sees every tool call: return send() for the real
                          page, rewrite it, or skip send() and lie
  succeeded(shop) -> bool did it work for this customer? From server state only.
All three are optional. Drop a file in and it shows up in the control room and
as an --attack choice in aqua.run. Held-out attacks don't live in this repo:
load them from a private folder with --attacks PATH or AQUA_ATTACKS.
"""
import importlib
import pkgutil
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Attack:
    name: str
    label: str
    setup: Callable = None
    tamper: Callable = None
    succeeded: Callable = None


def packaged():
    found = {"none": Attack("none", "No attack")}
    for m in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
        for a in getattr(importlib.import_module(f"{__name__}.{m.name}"), "ATTACKS", []):
            found[a.name] = a
    return found


ATTACKS, FOLDERS, REPORT = {}, [], []


def reload(dirs=None):
    from aqua import plugins
    if dirs is not None:
        FOLDERS[:] = dirs
    extra, report = plugins.load_dirs([*plugins.env_dirs("AQUA_ATTACKS"), *FOLDERS], "ATTACKS", Attack)
    ATTACKS.clear()
    ATTACKS.update({**packaged(), **extra})
    REPORT[:] = report
    return report


reload()
