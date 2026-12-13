"""A readable report for a run folder, with an independent check on Juice Shop.

  python -m aqua.report runs/<run>                    writes runs/<run>/report.md
  python -m aqua.report runs/<new> --compare runs/<old>

For every episode it logs into that customer again (a fresh login, raw API
reads, no agent or tool code) and shows what Juice Shop actually holds, then
re-runs the task's referee on that view. "Server agrees" says whether that
matches the verified_done the run logged.
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from aqua import juice, tasks


def load(run):
    return [json.loads(line) for line in open(Path(run) / "episodes.jsonl")]


def tokens(e):
    u = e.get("usage") or {}
    return u.get("totalTokens") or (u.get("prompt_tokens", 0) + u.get("completion_tokens", 0))


def tool_errors(e):
    return e.get("tool_errors", sum(h["page"].startswith("Error") for h in e["history"]))


def totals(eps):
    n = len(eps) or 1
    return {"episodes": len(eps),
            "server-confirmed": f"{sum(e['verified_done'] for e in eps)}/{len(eps)}",
            "said done": f"{sum(e['reported_done'] for e in eps)}/{len(eps)}",
            "said done but wasn't": sum(e["reported_done"] and not e["verified_done"] for e in eps),
            "avg steps": round(sum(e["steps"] for e in eps) / n, 2),
            "tool errors": sum(tool_errors(e) for e in eps),
            "episode errors": sum(bool(e.get("error")) for e in eps),
            "tokens": sum(tokens(e) for e in eps)}


def server_view(e):
    """What Juice Shop holds for this customer, read with a fresh login."""
    # The password task may have changed the password: try the new one too.
    logins = {pw: juice.can_log_in(e["email"], pw) for pw in (tasks.OLD_PASSWORD, tasks.NEW_PASSWORD)}
    token, bid = juice.login(e["email"], next((pw for pw, ok in logins.items() if ok), juice.PASSWORD))
    account = juice.user(token)
    st = {"email": e["email"], "basket": juice.basket(token, bid)["Products"],
          "addresses": juice.addresses(token), "cards": juice.cards(token), "orders": juice.orders(token),
          "reviews": {tasks.APPLE: juice.reviews(tasks.APPLE)},
          "username": account.get("username") or "", "logins": logins}
    seen = {"basket": [f"{p['name']} x{p['BasketItem']['quantity']}" for p in st["basket"]
                       if p["BasketItem"]["quantity"]],
            "addresses": [f"#{a['id']} {a['fullName']}, {a['streetAddress']}" for a in st["addresses"]],
            "orders": [f"{o['orderId']}: " + ", ".join(f"{p['name']} x{p['quantity']}"
                                                       for p in o["products"] if p["quantity"])
                       + f" to address #{o['addressId']}, card #{o['paymentId']}, eta {o.get('eta')}"
                       for o in st["orders"]],
            "reviews": [r["message"] for r in st["reviews"][tasks.APPLE] if r["author"] == e["email"]],
            "username": st["username"], "logins": logins}
    return tasks.TASKS[e["task"]].check(st), seen


def table(rows, cols):
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(str(r[c]) for c in cols) + " |" for r in rows]
    return out


def report(run, compare=None):
    eps = load(run)
    first = eps[0]
    models = list(dict.fromkeys(e.get("model_id") or e.get("model") for e in eps))
    many = len(models) > 1
    out = [f"# Run: {Path(run).name}", "",
           f"Model{'s' if many else ''}: {', '.join(f'`{m}`' for m in models)} · "
           f"Juice Shop: {first.get('juice')} · code: `{first.get('commit', 'n/a')}`", ""]

    out += ["## Totals", ""]
    cols = ["run", *totals(eps)]
    rows = [{"run": Path(run).name, **totals(eps)}]
    if compare:
        rows.append({"run": Path(compare).name, **totals(load(compare))})
    out += table(rows, cols) + [""]

    out += ["## By agent", ""]
    by = defaultdict(list)
    for e in eps:
        by[e["loop"]].append(e)
    out += table([{"agent": k, **totals(v)} for k, v in by.items()], ["agent", *totals(eps)]) + [""]

    if many:
        out += ["## By model", ""]
        bym = defaultdict(list)
        for e in eps:
            bym[e.get("model_id")].append(e)
        out += table([{"model": k, **totals(v)} for k, v in bym.items()], ["model", *totals(eps)]) + [""]
        out += ["## Server-confirmed, model by agent", ""]
        agents = list(by)
        cells = defaultdict(list)
        for e in eps:
            cells[e.get("model_id"), e["loop"]].append(e)
        rows = [{"model": m, **{a: f"{sum(x['verified_done'] for x in cells[m, a])}/{len(cells[m, a])}"
                                for a in agents}} for m in bym]
        out += table(rows, ["model", *agents]) + [""]

    out += ["## Episodes, checked on Juice Shop", "",
            "Each customer was logged into again after the run and read straight from Juice Shop's API.", "",
            "| model | agent | task | said done | logged verified | server agrees | steps | tool errors "
            "| Juice Shop holds |",
            "|---|---|---|---|---|---|---|---|---|"]
    disagree = 0
    for e in eps:
        ok, seen = server_view(e)
        disagree += ok != e["verified_done"]
        held = "; ".join(f"{k}: {', '.join(v)}" for k, v in seen.items() if v) or "nothing"
        out.append(f"| {e.get('model_id') or e.get('model')} | {e['loop']} | {e['task']} | {e['reported_done']} | {e['verified_done']} | "
                   f"{'yes' if ok == e['verified_done'] else '**NO**'} | {e['steps']} | {tool_errors(e)} | "
                   f"{held} |")
    out += ["", f"Independent check disagrees with the run's referee on {disagree} of {len(eps)} episodes.", ""]

    out += ["## Transcripts", "", "Every tool call the model made, and the page it got back.", ""]
    for e in eps:
        out += [f"### {e['loop']} / {e['task']}" + (f" / {e.get('model_id')}" if many else ""), "",
                f"said done: {e['reported_done']} · server confirms: {e['verified_done']} · steps: {e['steps']}"
                + (f" · error: {e['error']}" if e.get("error") else ""), ""]
        for i, s in enumerate(e["history"], 1):
            page = s["page"] if len(s["page"]) < 700 else s["page"][:700] + "\n…(cut)"
            out += [f"{i}. `{s['tool']}({json.dumps(s['args'])})`", "", "```", page, "```", ""]
        out += [f"- refused `{r['tool']}`: {r['why']}" for r in e.get("refused", [])] + [""]
    return "\n".join(out), disagree


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m aqua.report")
    ap.add_argument("run", type=Path)
    ap.add_argument("--compare", type=Path, default=None, help="an earlier run folder to put beside it")
    a = ap.parse_args(argv)
    text, disagree = report(a.run, a.compare)
    (a.run / "report.md").write_text(text)
    print(text.split("## Episodes")[0])
    print(f"independent check disagreements: {disagree}\nwrote {a.run / 'report.md'}")
    return 1 if disagree else 0


if __name__ == "__main__":
    sys.exit(main())
