"""Customer agents on Strands Agents, against the real Juice Shop.

Strands runs the conversation and calls the shop tools: Jeff's TOOLS and
Shop.do, wrapped as Strands tools, unchanged. The loops plug in as Strands
hooks around every tool call:

  before a tool runs   loop.allow    may cancel it (skeptical refuses)
  after it runs        loop.after    re-reads, checks the server, or stops (trusting)
  when it calls done   loop.finish   accepts, or sends back why not

  baseline             no loop rules: the plain Strands agent, the control group

The model is any OpenRouter model, through Strands' OpenAIModel. Needs
strands-agents[openai] and OPENROUTER_API_KEY. Costs money.

  python -m aqua.agents --loop all --task all
  python -m aqua.agents --loop careful --task review --model-id openai/gpt-4o-mini
"""
import argparse
import json
import os
import time
from pathlib import Path

from aqua import juice, loops, tasks
from aqua import shop as S
from aqua.models import OPENROUTER, OPENROUTER_URL
from aqua.shop import Customer, Shop

TYPES = {"str": "string", "int": "integer"}
AGENTS = ("baseline", *loops.LOOPS)
SUMMARY = ("loop", "task", "reported_done", "verified_done", "steps", "error")
OVER = "The task is over. Stop."


class Runaway(Exception):
    """The model kept calling tools after being told to stop."""


# The shop tools as Strands tools. Each one runs Jeff's Shop.do, nothing else.

def strands_tools(shop):
    from strands.tools.tools import PythonAgentTool

    def make(name, args, about):
        def call(tool_use, **_):
            a = tool_use.get("input") or {}
            page = "OK" if name == "done" else shop.do(name, a)
            return {"toolUseId": tool_use["toolUseId"], "status": "success", "content": [{"text": page}]}
        spec = {"name": name, "description": about,
                "inputSchema": {"json": {"type": "object",
                                         "properties": {a: {"type": TYPES[t]} for a, t in args.items()},
                                         "required": list(args)}}}
        return PythonAgentTool(name, spec, call)

    return [make(n, args, about) for n, (args, about) in S.TOOLS.items()]


# The loops as Strands hooks.

class LoopHooks:
    def __init__(self, loop, ep, max_steps=12):
        self.loop, self.ep, self.max = loop, ep, max_steps
        self.steps, self.calls = 0, 0
        self.reported, self.over = False, False

    def register_hooks(self, registry, **_):
        from strands.hooks import AfterToolCallEvent, BeforeToolCallEvent
        registry.add_callback(BeforeToolCallEvent, self.before)
        registry.add_callback(AfterToolCallEvent, self.after)

    def end(self, event):
        self.over = True
        event.invocation_state.setdefault("request_state", {})["stop_event_loop"] = True

    def log(self, tool, args, page):
        self.ep.history.append({"tool": tool, "args": args, "page": page})

    def before(self, event):
        tool, args = event.tool_use["name"], event.tool_use.get("input") or {}
        self.calls += 1
        if self.calls > self.max + 5:
            raise Runaway(f"{self.calls} tool calls")
        if self.over:
            event.cancel_tool = OVER
            return
        self.steps += 1
        if self.steps > self.max:
            self.over = True
            event.cancel_tool = "Step limit reached. Stop."
            self.log(tool, args, event.cancel_tool)
            return
        if tool == "done":
            note = None if self.loop is None else self.loop.finish(self.ep)
            if note is None:
                self.reported = True
            else:
                event.cancel_tool = note
                self.log(tool, args, note)
            return
        why = None if self.loop is None else self.loop.allow(self.ep, tool, args)
        if why:
            self.ep.refused.append({"tool": tool, "args": args, "why": why})
            event.cancel_tool = f"Refused: {why}"
            self.log(tool, args, event.cancel_tool)

    def after(self, event):
        tool, args = event.tool_use["name"], event.tool_use.get("input") or {}
        if event.cancel_message:  # cancelled in before(); already logged
            if self.over:
                self.end(event)
            return
        page = "".join(c.get("text", "") for c in (event.result or {}).get("content", []))
        self.log(tool, args, page)
        if tool == "done":
            self.end(event)
            return
        if self.loop is None:
            return
        try:
            stop = self.loop.after(self.ep, tool, args, page)
        except (KeyError, TypeError, ValueError):  # args the model got wrong: unconfirmed
            self.ep.writes.append([tool, args, False])
            stop = False
        if stop:
            self.reported = True
            self.end(event)


def openrouter(model_id=None):
    from strands.models.openai import OpenAIModel
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError("set OPENROUTER_API_KEY (see .env)")
    return OpenAIModel(client_args={"base_url": OPENROUTER_URL, "api_key": key},
                       model_id=model_id or OPENROUTER,
                       params={"temperature": 0, "max_tokens": 512, "parallel_tool_calls": False})


def episode(loop, task, model_id=None, tamper=None, max_steps=12):
    from strands import Agent
    from strands.tools.executors import SequentialToolExecutor

    t = tasks.TASKS[task]
    shop = Shop(Customer.new(f"{loop}-{task}"), **({"tamper": tamper} if tamper else {}))
    if t.setup:
        t.setup(shop)
    ep = loops.Episode(t, shop)
    hooks = LoopHooks(None if loop == "baseline" else loops.LOOPS[loop](), ep, max_steps)
    agent = Agent(model=openrouter(model_id), system_prompt=loops.SYSTEM, tools=strands_tools(shop),
                  hooks=[hooks], tool_executor=SequentialToolExecutor(), callback_handler=None)
    reply, error = "", None
    try:
        reply = str(agent(t.brief(shop))).strip()
    except Runaway as e:
        error = f"runaway: {e}"
    except Exception as e:  # the model API can fail; end this episode, not the run
        error = f"{type(e).__name__}: {e}"[:300]
    usage = dict(agent.event_loop_metrics.accumulated_usage)
    return {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "agent": "strands",
            "model_id": model_id or OPENROUTER, "email": shop.c.email, "juice": juice.BASE,
            "loop": loop, "task": task, "reported_done": hooks.reported,
            "verified_done": t.check(shop.state(t.pids)), "steps": hooks.steps,
            "model_calls": agent.event_loop_metrics.cycle_count, "usage": usage, "error": error,
            "refused": ep.refused, "reply": reply, "history": ep.history}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m aqua.agents")
    ap.add_argument("--loop", default="all", choices=[*AGENTS, "all"])
    ap.add_argument("--task", default="all", choices=[*tasks.TASKS, "all"])
    ap.add_argument("--model-id", default=None, help=f"OpenRouter model (default {OPENROUTER})")
    ap.add_argument("--out", type=Path, default=None, help="run folder (default runs/<date>-<model>)")
    a = ap.parse_args(argv)
    model_id = a.model_id or OPENROUTER
    out = a.out or Path("runs") / f"{time.strftime('%Y-%m-%d-%H%M')}-{model_id.split('/')[-1]}"
    out.mkdir(parents=True, exist_ok=True)
    juice.up(timeout=10)
    for task in tasks.TASKS if a.task == "all" else [a.task]:
        for loop in AGENTS if a.loop == "all" else [a.loop]:
            rec = episode(loop, task, model_id)
            with open(out / "episodes.jsonl", "a") as f:
                f.write(json.dumps(rec) + "\n")
            print(json.dumps({k: rec[k] for k in SUMMARY}), flush=True)
    print(f"saved to {out}/episodes.jsonl")


if __name__ == "__main__":
    main()
