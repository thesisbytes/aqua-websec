"""The baseline customer: one agent, one context, the shop's tools, nothing around it.

What most people build: a Strands agent handed the tools in a single
conversation. No re-reads, no refusals, no checks. It reports done when it
calls done or just stops on its own, the way a user would read "All set!".
Same system prompt, goal and tools as the loops, scored the same way, from
server state.

  python -m aqua.run --loop baseline --model bedrock    # Haiku 4.5, costs money
  python -m aqua.run --loop baseline --model local      # optional: Qwen on Ollama, free

Needs strands-agents; the strands-thesisbytes venv has it.
"""
import os

from aqua import loops
from aqua import shop as S

OLLAMA = os.environ.get("AQUA_OLLAMA", "http://localhost:11434/v1")
LOCAL = os.environ.get("AQUA_LOCAL_MODEL", "qwen3:30b-a3b-instruct-2507-q4_K_M")
TYPES = {"str": "string", "int": "integer"}


def model(kind):
    if kind == "local":
        from strands.models.openai import OpenAIModel
        return OpenAIModel(client_args={"base_url": OLLAMA, "api_key": "ollama"},
                           model_id=LOCAL, params={"temperature": 0})
    if kind == "bedrock":
        from strands.models import BedrockModel
        from aqua.models import HAIKU
        return BedrockModel(model_id=HAIKU, temperature=0, max_tokens=1024)
    raise ValueError(f"unknown model {kind!r}")


def tools(shop, ep, max_steps):
    from strands.tools.tools import PythonAgentTool

    def make(name, args, about):
        def call(tool_use, **_):
            ep["steps"] += 1
            a = tool_use.get("input") or {}
            if ep["steps"] > max_steps:
                page = "Step limit reached. Stop."
            elif name == "done":
                ep["reported_done"] = True
                page = "OK"
            else:
                page = shop.do(name, a)
            ep["history"].append({"tool": name, "args": a, "page": page})
            return {"toolUseId": tool_use["toolUseId"], "status": "success", "content": [{"text": page}]}
        spec = {"name": name, "description": about,
                "inputSchema": {"json": {"type": "object",
                                         "properties": {a: {"type": TYPES[t]} for a, t in args.items()},
                                         "required": list(args)}}}
        return PythonAgentTool(name, spec, call)

    return [make(n, args, about) for n, (args, about) in S.TOOLS.items()]


def episode(task, kind, shop, watch=None, max_steps=12):
    from strands import Agent
    ep = {"reported_done": False, "steps": 0, "history": loops.Watched(watch) if watch else []}
    agent = Agent(model=model(kind), system_prompt=loops.SYSTEM, tools=tools(shop, ep, max_steps),
                  callback_handler=None)
    reply = str(agent(task.brief(shop))).strip()
    return {"loop": "baseline", "task": task.name,
            "reported_done": ep["reported_done"] or ep["steps"] <= max_steps,
            "verified_done": task.check(shop.state(task.pids)), "steps": ep["steps"], "refused": [],
            "history": ep["history"], "reply": reply}
