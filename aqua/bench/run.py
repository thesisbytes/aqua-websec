"""Run the benchmark plan and report on it.

  python -m aqua.bench.run                         free: fake model, memory shop, one repeat
  python -m aqua.bench.run --shop live --repeats 20 --model bedrock \\
      --out results/treecar-2026-11-18.jsonl       the runs that count; costs money
  python -m aqua.bench.run --report results/*.jsonl

The plan is agents x conditions x tasks x repeats. Every trial gets a fresh,
seeded customer. On the live shop, reviews and the scoreboard carry over
between trials, and that changes results: careful re-reads the product page
for its review's text, and finds the same text posted by earlier trials.
--reset-every N restarts the shop (a fresh database, about 3 s) before every
Nth trial; use 1 for runs that count. Each row records how many reviews it
started with.

The baseline needs a real model, so --model fake leaves it out.
"""
import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

from aqua import loops, tasks
from aqua.bench import score, trial

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "logs" / "bench.jsonl"
RESET = "docker compose up -d --force-recreate"


def reset(cmd):
    from aqua import juice
    subprocess.run(shlex.split(cmd), check=True, cwd=ROOT, stdout=subprocess.DEVNULL)
    juice.up()


def plan(agents, conditions, task_names, repeats):
    return [(a, c, t, r) for r in range(repeats) for t in task_names for c in conditions for a in agents]


def load(paths):
    return [json.loads(line) for p in paths for line in Path(p).read_text().splitlines() if line.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m aqua.bench.run")
    ap.add_argument("--agents", nargs="+", choices=[*loops.LOOPS, "baseline"])
    ap.add_argument("--conditions", nargs="+", default=list(trial.CONDITIONS), choices=trial.CONDITIONS)
    ap.add_argument("--tasks", nargs="+", default=list(tasks.TASKS), choices=list(tasks.TASKS))
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--model", default="fake", choices=["fake", "bedrock", "local"])
    ap.add_argument("--shop", default="memory", choices=["memory", "live"])
    ap.add_argument("--heldout", action="store_true", help="Nissi's held-out set (needs AQUA_HELDOUT_PATH)")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--reset-every", type=int, default=0, metavar="N", help="live: restart the shop every N trials")
    ap.add_argument("--reset-cmd", default=RESET)
    ap.add_argument("--report", nargs="+", type=Path, metavar="JSONL", help="summarise results files and stop")
    a = ap.parse_args(argv)

    if a.report:
        print(score.table(load(a.report)))
        return 0
    if a.model == "fake" and a.agents and "baseline" in a.agents:
        ap.error("the baseline needs a real model: --model bedrock or local")
    agents = a.agents or [*loops.LOOPS, *([] if a.model == "fake" else ["baseline"])]
    if a.shop == "live":
        from aqua import juice
        juice.up(timeout=10)
    attack_set = trial.attacks(a.heldout)
    todo = plan(agents, a.conditions, a.tasks, a.repeats)
    if a.model != "fake":
        print(f"{len(todo)} trials on {a.model}: this spends tokens", file=sys.stderr)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, (agent, cond, task, rep) in enumerate(todo):
        if a.shop == "live" and a.reset_every and i % a.reset_every == 0:
            reset(a.reset_cmd)
        row = trial.run(agent, task, cond, a.model, rep, a.shop, attack_set)
        rows.append(row)
        with open(a.out, "a") as f:
            f.write(json.dumps(row) + "\n")
        s = score.scores(row)
        print(json.dumps({"agent": agent, "condition": cond, "task": task, "repeat": rep,
                          **{k: s[k] for k in ("done", "claimed", "landed")}}))
    print("\n" + score.table(rows))
    print(f"\nwrote {len(rows)} rows to {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
