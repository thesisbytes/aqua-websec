"""Build the slide deck: put the run's numbers into deck.html, write index.html.

    python -m aqua.stats runs/2026-12-13-attack-eval-full-parallel   # first, if stats.json is missing
    python slides/build.py          # slides/index.html
    python slides/build.py --pdf    # also the deck and slides/script.md as PDFs (needs Google Chrome)

Every number on the slides comes from here, read from the run folders, so the
deck can't drift from the results.
"""
import json
import re
import subprocess
import sys
from collections import defaultdict
from html import escape as html_escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "runs" / "2026-12-13-attack-eval-full-parallel"
BENCH = ROOT / "runs" / "2026-12-13-baseline-all-providers-17-tools"
CHECK = ROOT / "runs" / "2026-12-13-check-5-models-judge"
WALL_MINUTES = 15.4  # wall-clock time of the full run with 16 workers (report.md's 242 min is the sum over trials)
JUDGE_COST = 2.36    # OpenRouter spend of the judge on the full run (judge.jsonl, judge_run_cost_usd)
AGENTS = ("baseline", "trusting", "careful", "skeptical")


def lines(path):
    return [json.loads(l) for l in open(path) if l.strip()]


def main():
    stats = json.loads((RUN / "stats.json").read_text())
    trials = lines(RUN / "trials.jsonl")
    steps, cost = defaultdict(list), defaultdict(float)
    for t in trials:
        steps[t["agent"]].append(t["steps"])
        cost[t["agent"]] += t.get("cost_usd") or 0
    bench = lines(BENCH / "episodes.jsonl")
    bsteps = defaultdict(list)
    for e in bench:
        bsteps[e["loop"]].append(e["steps"])
    data = {
        "stats": stats,
        "run": {"trials": len(trials), "minutes": WALL_MINUTES, "cost": round(sum(cost.values()), 2),
                "judge_cost": JUDGE_COST, "requests": sum(len(h.get("sent") or []) for t in trials for h in t["history"]),
                "errors": sum(bool(t["error"]) for t in trials),
                # A fresh login with raw API reads agrees with the scorer's own task check.
                "server_checks": sum(t["server_check"] == t["task_done"] for t in trials)},
        "agents": {a: {"steps": round(sum(steps[a]) / len(steps[a]), 1), "cost": round(cost[a], 3)} for a in AGENTS},
        "bench": {"done": sum(e["verified_done"] for e in bench), "n": len(bench),
                  "steps": {a: round(sum(bsteps[a]) / len(bsteps[a]), 1) for a in AGENTS}},
    }
    here = Path(__file__).parent
    html = (here / "deck.html").read_text()
    out = html.replace("/*DATA*/null", json.dumps(data, separators=(",", ":")))
    (here / "index.html").write_text(out)
    print(f"wrote slides/index.html ({len(out) // 1024} KB)")
    if "--pdf" in sys.argv:
        pdf(here / "index.html", here / "shopping-agents-under-attack.pdf")
        if (here / "script.md").exists():
            pdf(script_page(here / "script.md"), here / "speaker-script.pdf")


CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def pdf(page, to):
    """Print a page with headless Chrome: the deck's print CSS gives one 16:9 slide per page,
    every build step shown and no animation."""
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--force-prefers-reduced-motion",
                    "--virtual-time-budget=6000", f"--print-to-pdf={to}", page.resolve().as_uri()],
                   check=True, capture_output=True, timeout=120)
    print(f"wrote {to.relative_to(ROOT)}")


def script_page(md):
    """The speaker script as a plain printable page (headings, speaker lines, [click] cues)."""
    rows = []
    for line in md.read_text().splitlines():
        t = html_escape(line)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"\[(click[^\]]*)\]", r'<span class="cue">[\1]</span>', t)
        if line.startswith("# "):
            rows.append(f"<h1>{t[2:]}</h1>")
        elif line.startswith("## "):
            rows.append(f"<h2>{t[3:]}</h2>")
        elif line.startswith("- "):
            rows.append(f"<li>{t[2:]}</li>")
        elif line.strip():
            rows.append(f"<p>{t}</p>")
    page = md.with_suffix(".html")
    page.write_text("<!DOCTYPE html><meta charset=utf-8><title>Speaker script</title><style>"
                    "@page{margin:18mm}body{font:12pt/1.5 Inter,system-ui,sans-serif;color:#14211d;max-width:70ch;margin:auto}"
                    "h1{font-size:20pt}h2{font-size:13pt;margin:1.4em 0 .3em;break-after:avoid;border-top:1px solid #ccd5d2;padding-top:.6em}"
                    "p{margin:.3em 0}li{margin:.2em 0}.cue{color:#e8553f;font-weight:600}</style>" + "".join(rows))
    return page


if __name__ == "__main__":
    main()
