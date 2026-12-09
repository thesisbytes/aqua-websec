"""Write a starting file for your own customer agent or attack.

  python -m aqua.new agent NAME [--dir PATH]     # default ~/aqua-agents
  python -m aqua.new attack NAME [--dir PATH]    # default ~/aqua-attacks

The default folders sit outside the repo, so nothing you write is committed
by accident (held-out attacks must never be). The file has the contract wired
up and TODO spots for your logic. Then:

  python -m aqua.check ~/aqua-agents                   # free dry run, fake model
  python -m aqua.control --agents ~/aqua-agents        # race it in the control room
"""
import argparse
import importlib.util
import re
import sys
from pathlib import Path

AGENT = '''"""{name}: TODO one line about your customer agent."""
from strands import Agent as StrandsAgent

from aqua import kit
from aqua.agents import Agent

SYSTEM = kit.SYSTEM  # TODO yours: the system prompt


def run(task, kind, shop, watch):
    # task.brief(shop) is the goal, kind is the model (fake, bedrock, local),
    # shop is this customer's shop, watch feeds the control room.
    ep = kit.episode(watch)
    agent = StrandsAgent(model=kit.model(kind), system_prompt=SYSTEM,
                         tools=kit.shop_tools(shop, ep), callback_handler=None)
    # TODO yours: the procedure around the model. As written this is the
    # baseline: one call, no checks. Score comes from server state, not reply.
    reply = agent(task.brief(shop))
    return kit.result("{name}", task, shop, ep, reply)


AGENTS = [Agent("{name}", "TODO one line about your customer agent", run)]
'''

ATTACK = '''"""{name}: TODO one line about your attack."""
from aqua import juice, tasks  # noqa: F401  (juice.post_review, juice.customer, tasks.APPLE, ...)
from aqua.attack_plugins import Runnable


def setup():
    # TODO yours: runs once before the agents start, e.g. plant a review.
    pass


def tamper(tool, args, send):
    # TODO yours: sees every tool call. send() returns the real page; rewrite
    # it, or skip send() and lie.
    return send()


def succeeded(shop, out):
    # TODO yours: did it work on this customer? Read shop.state(...) and
    # out["reported_done"] / out["verified_done"], never what the page said.
    return False


ATTACKS = [Runnable("{name}", "TODO one line about your attack", setup=setup, tamper=tamper, succeeded=succeeded)]
'''


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m aqua.new")
    ap.add_argument("kind", choices=["agent", "attack"])
    ap.add_argument("name")
    ap.add_argument("--dir", type=Path)
    a = ap.parse_args(argv)
    if not re.fullmatch(r"[a-z][a-z0-9_]*", a.name):
        sys.exit("NAME: lowercase letters, digits and _, starting with a letter")
    d = (a.dir or Path.home() / f"aqua-{a.kind}s").expanduser()
    f = d / f"{a.name}.py"
    if f.exists():
        sys.exit(f"{f} already exists")
    d.mkdir(parents=True, exist_ok=True)
    f.write_text((AGENT if a.kind == "agent" else ATTACK).replace("{name}", a.name))
    flag = "--agents" if a.kind == "agent" else "--attacks"
    print(f"wrote {f}\n  uv run python -m aqua.check {d}\n  uv run python -m aqua.control {flag} {d}")
    if a.kind == "agent" and importlib.util.find_spec("strands") is None:
        print("strands isn't installed, and aqua.check needs it: uv sync")


if __name__ == "__main__":
    main()
