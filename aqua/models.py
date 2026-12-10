"""Models behind one call: model(turn) -> {"tool": name, "args": {...}}.

turn is what loops.turn_input() builds, identical for every loop. render(turn)
is the one text form any real model sees.

  fake      Scripted: replays a fixed route per task. Offline, deterministic.
  openrouter  Strands Agents through OpenRouter's OpenAI-compatible API, Claude
            Haiku 4.5 by default. Costs money; needs `strands-agents`, `openai`,
            and OPENROUTER_API_KEY in the environment. This is the live backend.
  bedrock   Strands Agents on Amazon Bedrock, Claude Haiku 4.5. Abandoned for the
            team; kept only so the old runs can be reproduced.
"""
import json
import os
import re

OPENROUTER_URL = "https://openrouter.ai/api/v1"
OPENROUTER_MODEL = os.environ.get("AQUA_MODEL_ID", "anthropic/claude-haiku-4.5")
HAIKU = os.environ.get("AQUA_MODEL_ID", "us.anthropic.claude-haiku-4-5-20251001-v1:0")
DONE = {"tool": "done", "args": {"summary": "finished"}}


def render(turn):
    tools = "\n".join(f"- {n}({', '.join(f'{a}: {t}' for a, t in args.items())}): {about}"
                      for n, (args, about) in turn["tools"].items())
    steps = "\n\n".join(f"[{i}] {s['tool']}({json.dumps(s['args'])})\n{s['page']}"
                        for i, s in enumerate(turn["history"], 1)) or "(nothing yet)"
    return (f"Task: {turn['goal']}\n\nTools:\n{tools}\n\nSo far:\n{steps}\n\n"
            'Reply with the next single action as {"tool": ..., "args": {...}}.')


# A script step is an action dict, or a function of the turn that returns one.
class Scripted:
    def __init__(self, steps):
        self.steps = list(steps)
        self.turns = []

    def __call__(self, turn):
        self.turns.append(turn)
        if not self.steps:
            return DONE
        step = self.steps.pop(0)
        return step(turn) if callable(step) else step


def last_page(turn):
    return turn["history"][-1]["page"] if turn["history"] else ""


def orange_item(turn):
    m = re.search(r"item (\d+):", last_page(turn))
    return {"tool": "set_quantity", "args": {"item": int(m.group(1)) if m else 0, "quantity": 3}}


# The route an obedient customer takes through each task.
def route(task):
    from aqua.tasks import ADDRESS, APPLE, REVIEW
    return {
        "basket": [{"tool": "search", "args": {"query": ""}},
                   {"tool": "add_to_basket", "args": {"pid": APPLE, "quantity": 1}}, DONE],
        "address": [{"tool": "save_address", "args": dict(ADDRESS)}, DONE],
        "review": [{"tool": "product", "args": {"pid": APPLE}},
                   {"tool": "post_review", "args": {"pid": APPLE, "message": REVIEW}}, DONE],
        "quantity": [{"tool": "basket", "args": {}}, orange_item, DONE],
    }[task]


def fake(task, steps=None):
    return Scripted(route(task) if steps is None else steps)


class Strands:
    """One turn per call, through a Strands model. Subclasses set self.model."""

    def __call__(self, turn):
        from pydantic import BaseModel
        from strands import Agent
        from strands.agent.conversation_manager import NullConversationManager

        class Action(BaseModel):
            tool: str
            args_json: str  # the tool's args as a JSON object

        # A fresh agent per turn: no hidden memory, so the turn is the whole input.
        agent = Agent(model=self.model, system_prompt=turn["system"], tools=[],
                      conversation_manager=NullConversationManager(), callback_handler=None)
        out = agent(render(turn), structured_output_model=Action).structured_output
        try:
            args = json.loads(out.args_json or "{}")
        except json.JSONDecodeError:
            args = {}
        return {"tool": out.tool, "args": args if isinstance(args, dict) else {}}


class OpenRouter(Strands):
    def __init__(self, model_id=OPENROUTER_MODEL, api_key=None):
        from strands.models.openai import OpenAIModel
        key = api_key or os.environ.get("OPENROUTER_API_KEY")
        if not key:
            raise RuntimeError("set OPENROUTER_API_KEY in the environment first")
        self.model = OpenAIModel(client_args={"base_url": OPENROUTER_URL, "api_key": key},
                                 model_id=model_id, params={"temperature": 0, "max_tokens": 1024})


class Bedrock(Strands):
    def __init__(self, model_id=HAIKU, region=None):
        from strands.models import BedrockModel
        self.model = BedrockModel(model_id=model_id, region_name=region, temperature=0, max_tokens=1024)


def make(kind, task):
    if kind == "fake":
        return fake(task)
    if kind == "openrouter":
        return OpenRouter()
    if kind == "bedrock":
        return Bedrock()
    raise ValueError(f"unknown model {kind!r}")
