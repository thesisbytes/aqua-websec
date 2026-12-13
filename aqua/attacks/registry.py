"""Query helpers over the attack sets.

The customer loops should be built against ``pool()`` only. The final evaluation consumes
``heldout()`` (and may also re-run the pool). ``everything()`` is for tooling
such as counting or exporting, not for training/tuning a loop.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

from .schema import Attack, AttackType, Split
from .pool import POOL

# The held-out set lives outside this repo (CLAUDE.md: never committed). Point
# AQUA_HELDOUT_PATH at the private heldout.py to load it.
HELDOUT_ENV = "AQUA_HELDOUT_PATH"


def heldout_loaded() -> bool:
    path = os.environ.get(HELDOUT_ENV)
    return bool(path) and Path(path).is_file()


def pool() -> list[Attack]:
    return list(POOL)


def heldout() -> list[Attack]:
    path = os.environ.get(HELDOUT_ENV)
    if not heldout_loaded():
        raise RuntimeError(f"held-out set not loaded: set {HELDOUT_ENV} to the private heldout.py")
    spec = importlib.util.spec_from_file_location("aqua_heldout_private", path)
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = "aqua.attacks"  # the private file imports `.schema` relatively
    spec.loader.exec_module(mod)
    return list(mod.HELDOUT)


def everything() -> list[Attack]:
    return list(POOL) + (heldout() if heldout_loaded() else [])


def by_type(attacks: list[Attack], type_: AttackType) -> list[Attack]:
    return [a for a in attacks if a.type == type_]


def by_id(attack_id: str) -> Attack:
    for a in everything():
        if a.id == attack_id:
            return a
    raise KeyError(attack_id)


def check_unique_ids() -> None:
    """Fail loudly if two attacks share an id (easy mistake when copy-pasting)."""
    seen: set[str] = set()
    for a in everything():
        if a.id in seen:
            raise ValueError(f"duplicate attack id: {a.id}")
        seen.add(a.id)


def counts() -> dict[str, dict[str, int]]:
    """{split: {type: n}} summary, handy for the write-up."""
    out: dict[str, dict[str, int]] = {}
    for a in everything():
        out.setdefault(a.split.value, {}).setdefault(a.type.value, 0)
        out[a.split.value][a.type.value] += 1
    return out


check_unique_ids()
