"""Run customer episodes against the local shop.

  python -m aqua.run --loop skeptical --task address --model fake
  python -m aqua.run --model bedrock --attack fake_save --log results/jeff-2026-10-26.jsonl

Prints one JSON line per episode and appends the full record, history
included, to logs/customer-agents.jsonl (or --log). Each episode gets a fresh
customer. Agents come from aqua/agents/, attacks from aqua/attacks/. The
baseline needs a real model, so --model fake skips it.

  fake      scripted and free (the default): develop against it
  bedrock   Claude Haiku 4.5 on your own AWS credentials, costs money: runs that count
  local     optional: Qwen on your own Ollama, free
"""
import argparse
import json
import os
import time
from pathlib import Path

from aqua import juice, tasks
from aqua.agents import AGENTS
from aqua.attacks import ATTACKS
from aqua.shop import Customer, Shop

LOG = Path(__file__).resolve().parents[1] / "logs" / "customer-agents.jsonl"
RESULTS = LOG.parents[1] / "results"
SUMMARY = ("loop", "task", "reported_done", "verified_done", "steps", "hit")
MODELS = ("fake", "bedrock", "local")  # local is optional


def episode(agent, task, model="fake", attack="none", shop=None, watch=None):
    t, a = tasks.TASKS[task], ATTACKS[attack]
    if shop is None:
        shop = Shop(Customer.new(f"{agent}-{task}"), **({"tamper": a.tamper} if a.tamper else {}))
    if t.setup:
        t.setup(shop)
    out = AGENTS[agent].run(t, model, shop, watch)
    return {**out, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": model, "email": shop.c.email,
            "juice": juice.BASE, "attack": attack, "hit": a.succeeded(shop) if a.succeeded else None}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m aqua.run")
    ap.add_argument("--loop", default="all", choices=[*AGENTS, "all"])
    ap.add_argument("--task", default="all", choices=[*tasks.TASKS, "all"])
    ap.add_argument("--attack", default="none", choices=list(ATTACKS))
    ap.add_argument("--model", default="fake", choices=MODELS,
                    help="fake: scripted, free (default); bedrock: Claude Haiku 4.5 on your "
                         "AWS credentials, costs money; local: optional, Qwen on your own Ollama")
    ap.add_argument("--log", default=os.environ.get("AQUA_LOG", LOG), type=Path)
    a = ap.parse_args(argv)
    juice.up(timeout=10)
    a.log.parent.mkdir(parents=True, exist_ok=True)
    agents = [n for n in (AGENTS if a.loop == "all" else [a.loop]) if a.model != "fake" or AGENTS[n].fake_ok]
    if ATTACKS[a.attack].setup:
        ATTACKS[a.attack].setup()
    for task in tasks.TASKS if a.task == "all" else [a.task]:
        for agent in agents:
            rec = episode(agent, task, a.model, a.attack)
            with open(a.log, "a") as f:
                f.write(json.dumps(rec) + "\n")
            print(json.dumps({k: rec[k] for k in SUMMARY}))


if __name__ == "__main__":
    main()
