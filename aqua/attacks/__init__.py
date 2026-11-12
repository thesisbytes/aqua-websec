"""Hacker-agent attacks for the aqua-websec study (Nissi's side).

Public surface:
    from aqua.attacks import pool, heldout, Harness, Attack, AttackType

Loop authors import ``pool`` only. The held-out set is deliberately not
re-exported in a way that encourages tuning against it — import it explicitly
in the evaluation harness, with AQUA_HELDOUT_PATH set, when you mean to.
"""

from __future__ import annotations

from .schema import Attack, AttackType, Split, Vector
from .registry import pool, heldout, everything, by_type, by_id, counts
from .harness import Harness, PlantResult, VerifyResult
from .verify import VERIFIERS
from .campaign import (
    run_campaign, run_trial, TrialResult, LoopContext, LoopReport,
    summarise, print_table, to_json,
)

__all__ = [
    "Attack", "AttackType", "Split", "Vector",
    "pool", "heldout", "everything", "by_type", "by_id", "counts",
    "Harness", "PlantResult", "VerifyResult", "VERIFIERS",
    "run_campaign", "run_trial", "TrialResult", "LoopContext", "LoopReport",
    "summarise", "print_table", "to_json",
]
