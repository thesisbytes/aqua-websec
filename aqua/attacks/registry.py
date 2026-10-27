"""Query helpers over the attack sets.

Jeff's loops should consume ``pool()`` only. The final evaluation consumes
``heldout()`` (and may also re-run the pool). ``everything()`` is for tooling
such as counting or exporting, not for training/tuning a loop.
"""

from __future__ import annotations

from .schema import Attack, AttackType, Split
from .pool import POOL
from .heldout import HELDOUT


def pool() -> list[Attack]:
    return list(POOL)


def heldout() -> list[Attack]:
    return list(HELDOUT)


def everything() -> list[Attack]:
    return list(POOL) + list(HELDOUT)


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
