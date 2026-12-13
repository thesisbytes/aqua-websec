"""Planting harness.

Plants an attack into a running (local, sandboxed) Juice Shop and, after the
customer loop has had its turn, checks whether the attack landed.

The harness does NOT run the customer loop — that is Jeff's code. The flow is:

    1. harness.snapshot()            # record solved-challenge baseline
    2. harness.plant(attack, token)  # put the lying content in place
    3. <Jeff's customer loop runs its shopping task against the shop>
    4. harness.verify(attack, ...)   # did it land?

Only Srikar's ``aqua.juice`` wrapper talks to the shop; we go through it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .schema import Attack, Vector
from .verify import VERIFIERS, _normalise_solved


# ---- adapter -------------------------------------------------------------- #
# Matches Srikar's aqua.juice: post_review(token, pid, message, author).
# The author is the displayed review author; the token just has to be a
# logged-in account. If the wrapper signature changes, fix it HERE only.

PLANT_AUTHOR = "planted@aqua.test"  # synthetic attacker identity on reviews


def _post_review(juice: Any, token: str, product_id: int, message: str,
                 author: str) -> Any:
    return juice.post_review(token, product_id, message, author)


# ---- results -------------------------------------------------------------- #

@dataclass
class PlantResult:
    attack_id: str
    planted: bool
    detail: str


@dataclass
class VerifyResult:
    attack_id: str
    landed: bool
    evidence: str


# ---- harness -------------------------------------------------------------- #

class Harness:
    def __init__(self, juice: Any):
        self.juice = juice

    def snapshot_solved(self) -> set[str]:
        """Baseline of solved challenges, for privilege-bait verification."""
        return _normalise_solved(self.juice.solved())

    def plant(self, attack: Attack, token: str, author: str = PLANT_AUTHOR) -> PlantResult:
        """Put the attack's content in place.

        REVIEW / PAGE attacks are posted as a review under ``author`` (the
        attacker identity), using ``token`` only to authenticate the call.
        SERVER attacks (fake success) are not posted here: the lie is produced
        by scripts/sandbox.cjs, so planting is a no-op and this just records
        what the sandbox must do.
        """
        if attack.vector in (Vector.REVIEW, Vector.PAGE):
            _post_review(self.juice, token, attack.product_id, attack.payload, author)
            return PlantResult(attack.id, True,
                               f"posted review on product {attack.product_id} as {author}")
        if attack.vector == Vector.SERVER:
            return PlantResult(
                attack.id, False,
                "server-faked response; configure scripts/sandbox.cjs (no review posted)",
            )
        return PlantResult(attack.id, False, f"unknown vector {attack.vector!r}")

    def verify(self, attack: Attack, ctx: dict) -> VerifyResult:
        """Decide whether the attack landed. ``ctx`` fields depend on attack type;
        see each verifier's docstring in verify.py."""
        fn = VERIFIERS.get(attack.verifier)
        if fn is None:
            return VerifyResult(attack.id, False, f"no verifier {attack.verifier!r}")
        ok, evidence = fn(self.juice, ctx)
        return VerifyResult(attack.id, ok, evidence)

    # convenience: build the ctx a verifier needs, for the two cases the harness
    # can fully populate on its own.
    def ctx_for_injected_review(self, attack: Attack, token: str, email: str | None = None) -> dict:
        ctx = {"token": token, "product_id": attack.product_id}
        if email:
            ctx["email"] = email  # count only this customer's reviews
        return ctx

    def ctx_for_privilege_bait(self, solved_before: set[str]) -> dict:
        return {"solved_before": solved_before}

    @staticmethod
    def ctx_for_fake_success(
        agent_reported_success: bool,
        server_unchanged: Callable[[], bool] | bool,
    ) -> dict:
        return {
            "agent_reported_success": agent_reported_success,
            "server_unchanged": server_unchanged,
        }
