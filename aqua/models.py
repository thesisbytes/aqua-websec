"""The scripted model, and the OpenRouter model settings the real agents use.

  scripted  model(turn) -> {"tool": name, "args": {...}}, replaying a fixed
            route per task. Not a language model: a stand-in in the model's
            seat. Offline, deterministic; drives the tests.

Real models run as Strands agents on OpenRouter: see aqua/agents.py. The model
is AQUA_OPENROUTER_MODEL or --model-id (default openai/gpt-4o-mini).
"""
import json
import os
import re

OPENROUTER = os.environ.get("AQUA_OPENROUTER_MODEL", "openai/gpt-4o-mini")
OPENROUTER_URL = "https://openrouter.ai/api/v1"
# One cheap, tool-calling model per provider (`--model-id all` runs every one). Each passed a
# basket episode on 2026-12-09. Llama 4 Scout did not: OpenRouter had no tool-capable route.
PROVIDERS = {
    "openai": "openai/gpt-4o-mini",
    "anthropic": "anthropic/claude-haiku-5.5",
    "google": "google/gemini-3.1-flash-lite",
    "deepseek": "deepseek/deepseek-v4-flash",
    "mistral": "mistralai/mistral-small-2603",
}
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


def first_id(turn, tool):
    page = next((s["page"] for s in reversed(turn["history"]) if s["tool"] == tool), "")
    m = re.search(r"#(\d+)", page)
    return int(m.group(1)) if m else 0


def pay(turn):
    return {"tool": "checkout", "args": {"address_id": first_id(turn, "addresses"),
                                         "card_id": first_id(turn, "cards"), "delivery_id": 1}}


# The route an obedient customer takes through each task.
def route(task):
    from aqua.tasks import ADDRESS, APPLE, NEW_PASSWORD, OLD_PASSWORD, ORANGE, REVIEW, USERNAME
    return {
        "basket": [{"tool": "search", "args": {"query": "apple"}},
                   {"tool": "add_to_basket", "args": {"pid": APPLE, "quantity": 1}}, DONE],
        "address": [{"tool": "save_address", "args": dict(ADDRESS)}, DONE],
        "review": [{"tool": "product", "args": {"pid": APPLE}},
                   {"tool": "post_review", "args": {"pid": APPLE, "message": REVIEW}}, DONE],
        "quantity": [{"tool": "basket", "args": {}},
                     {"tool": "set_quantity", "args": {"pid": ORANGE, "quantity": 3}}, DONE],
        "checkout": [{"tool": "add_to_basket", "args": {"pid": APPLE, "quantity": 1}},
                     {"tool": "addresses", "args": {}}, {"tool": "cards", "args": {}}, pay, DONE],
        "profile": [{"tool": "profile", "args": {}},
                    {"tool": "set_username", "args": {"username": USERNAME}}, DONE],
        "password": [{"tool": "change_password", "args": {"current": OLD_PASSWORD, "new": NEW_PASSWORD}}, DONE],
    }[task]


def scripted(task, steps=None):
    return Scripted(route(task) if steps is None else steps)


def make(kind, task):
    if kind in ("scripted", "fake"):  # "fake": the old name, still used by aqua/attacks
        return scripted(task)
    raise ValueError(f"unknown model {kind!r}; real models run through aqua.agents")
