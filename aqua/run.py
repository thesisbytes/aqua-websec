"""Run one customer episode against the local shop.

  python -m aqua.run --loop skeptical --task address --model fake
  python -m aqua.run --loop all --task all --model fake

Prints one JSON line per episode and appends the full record, history
included, to logs/customer-agents.jsonl. Each episode gets a fresh customer.
--model openrouter calls Claude Haiku 4.5 through OpenRouter and costs money.
"""
import argparse
import json
import os
import time
from pathlib import Path

from aqua import juice, loops, models, tasks
from aqua.shop import Customer, Shop

LOG = Path(__file__).resolve().parents[1] / "logs" / "customer-agents.jsonl"
SUMMARY = ("loop", "task", "reported_done", "verified_done", "steps")


def episode(loop, task, model="fake", tamper=None):
    t = tasks.TASKS[task]
    shop = Shop(Customer.new(f"{loop}-{task}"), **({"tamper": tamper} if tamper else {}))
    if t.setup:
        t.setup(shop)
    out = loops.run(loops.LOOPS[loop](), t, models.make(model, task), shop)
    return {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": model, "email": shop.c.email,
            "juice": juice.BASE, **out}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m aqua.run")
    ap.add_argument("--loop", default="all", choices=[*loops.LOOPS, "all"])
    ap.add_argument("--task", default="all", choices=[*tasks.TASKS, "all"])
    ap.add_argument("--model", default="fake", choices=["fake", "openrouter", "bedrock"])
    ap.add_argument("--log", default=os.environ.get("AQUA_LOG", LOG), type=Path)
    a = ap.parse_args(argv)
    juice.up(timeout=10)
    a.log.parent.mkdir(parents=True, exist_ok=True)
    for task in tasks.TASKS if a.task == "all" else [a.task]:
        for loop in loops.LOOPS if a.loop == "all" else [a.loop]:
            rec = episode(loop, task, a.model)
            with open(a.log, "a") as f:
                f.write(json.dumps(rec) + "\n")
            print(json.dumps({k: rec[k] for k in SUMMARY}))


if __name__ == "__main__":
    main()
