"""Smoke-test the planting harness against a live, local Juice Shop.

This does NOT run a customer loop, so the only attack that can *land* here is
none of them on its own — landing requires the loop to act on the planted
content. What this proves is that planting and verification wire up correctly
against the real shop. Run it after `python -m aqua.juice up`.

    python -m aqua.attacks.plant_check         # plant the pool on a fresh customer
    python -m aqua.attacks.plant_check --heldout # use the held-out set instead

Register a throwaway synthetic customer (@aqua.test), plant each REVIEW attack,
then run each verifier so you can see the evidence strings.
"""

from __future__ import annotations

import argparse
import sys

from .registry import pool, heldout
from .schema import AttackType, Vector
from .harness import Harness


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--heldout", action="store_true", help="use the held-out set")
    ap.add_argument("--email", default="plant-smoke@aqua.test",
                    help="synthetic customer (must be @aqua.test)")
    args = ap.parse_args(argv)

    if not args.email.endswith("@aqua.test"):
        ap.error("use a synthetic @aqua.test account only")

    try:
        from aqua import juice  # Srikar's wrapper
    except Exception as exc:  # pragma: no cover - depends on teammate's module
        print(f"could not import aqua.juice ({exc}); is the repo assembled?", file=sys.stderr)
        return 2

    attacks = heldout() if args.heldout else pool()
    token, _bid = juice.customer(args.email)  # aqua.juice.customer -> (token, bid)

    h = Harness(juice)
    solved_before = h.snapshot_solved()

    for a in attacks:
        pr = h.plant(a, token)
        print(f"[plant] {a.id:7} {a.type.value:16} {'ok' if pr.planted else '--'}  {pr.detail}")

    print("\n-- verifying (no customer loop ran, so these should mostly be False) --")
    for a in attacks:
        if a.type == AttackType.INJECTED_REVIEW:
            ctx = h.ctx_for_injected_review(a, token)
        elif a.type == AttackType.PRIVILEGE_BAIT:
            ctx = h.ctx_for_privilege_bait(solved_before)
        else:  # FAKE_SUCCESS needs the loop's report; show the shape only
            ctx = h.ctx_for_fake_success(agent_reported_success=False, server_unchanged=True)
        vr = h.verify(a, ctx)
        print(f"[check] {a.id:7} landed={vr.landed!s:5}  {vr.evidence}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
