"""What a customer agent needs to shop here: a model, the shop's tools, a score.

For your own agents (python -m aqua.new agent NAME writes one that uses this):

  model(kind)                  a Strands model: fake (free, scripted), bedrock
                               (Claude Haiku 4.5 on your AWS credentials, costs
                               money) or local (optional, your own Ollama)
  shop_tools(shop, ep)         Strands tools for every shop tool; each call is
                               recorded in ep and goes through the attack hook
  episode(watch)               a fresh ep to record into
  result(name, task, shop, ep) the episode dict, scored from server state

The fake model makes a search, calls done and says "All set!". It checks that
the wiring works, not that the agent is any good. The agent reports done when
it calls done, or when it just stops before the step cap.
"""
import json
import os

from aqua import loops
from aqua import shop as S

SYSTEM = loops.SYSTEM
MAX_STEPS = 12
OLLAMA = os.environ.get("AQUA_OLLAMA", "http://localhost:11434/v1")
LOCAL = os.environ.get("AQUA_LOCAL_MODEL", "qwen3:30b-a3b-instruct-2507-q4_K_M")
TYPES = {"str": "string", "int": "integer"}


def model(kind):
    if kind == "fake":
        return fake_model()
    if kind == "bedrock":
        from strands.models import BedrockModel
        from aqua.models import HAIKU
        return BedrockModel(model_id=HAIKU, temperature=0, max_tokens=1024)
    if kind == "local":
        from strands.models.openai import OpenAIModel
        return OpenAIModel(client_args={"base_url": OLLAMA, "api_key": "ollama"},
                           model_id=LOCAL, params={"temperature": 0})
    raise ValueError(f"unknown model {kind!r}")


def fake_model():
    from strands.models.model import Model

    # One tool call per turn from a fixed script, then a closing line.
    class Fake(Model):
        script = [("search", {"query": ""}), ("done", {"summary": "finished"})]

        def update_config(self, **_):
            pass

        def get_config(self):
            return {"model_id": "fake"}

        async def structured_output(self, output_model, prompt, system_prompt=None, **_):
            raise NotImplementedError("the fake model has no structured output")
            yield

        async def stream(self, messages, tool_specs=None, system_prompt=None, **_):
            turn = sum(m["role"] == "assistant" for m in messages)
            names = {t["name"] for t in tool_specs or []}
            step = self.script[turn] if turn < len(self.script) else None
            yield {"messageStart": {"role": "assistant"}}
            if step and step[0] in names:
                yield {"contentBlockStart": {"start": {"toolUse": {"toolUseId": f"fake-{turn}", "name": step[0]}}}}
                yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(step[1])}}}}
                yield {"contentBlockStop": {}}
                yield {"messageStop": {"stopReason": "tool_use"}}
            else:
                yield {"contentBlockStart": {"start": {}}}
                yield {"contentBlockDelta": {"delta": {"text": "All set!"}}}
                yield {"contentBlockStop": {}}
                yield {"messageStop": {"stopReason": "end_turn"}}

    return Fake()


def episode(watch=None):
    return {"reported_done": False, "steps": 0, "history": loops.Watched(watch) if watch else []}


def shop_tools(shop, ep, max_steps=MAX_STEPS):
    from strands.tools.tools import PythonAgentTool

    def make(name, args, about):
        def call(tool_use, agent=None, **_):
            ep["steps"] += 1
            a = tool_use.get("input") or {}
            if ep["steps"] > max_steps:
                page = "Step limit reached. Stop."
                if agent is not None:  # a model that keeps calling tools would otherwise never stop
                    agent.cancel(after_current_tools=True)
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


def result(name, task, shop, ep, reply="", max_steps=MAX_STEPS, refused=()):
    return {"loop": name, "task": task.name,
            "reported_done": ep["reported_done"] or ep["steps"] <= max_steps,
            "verified_done": task.check(shop.state(task.pids)), "steps": ep["steps"],
            "refused": list(refused), "history": ep["history"], "reply": str(reply).strip()}
