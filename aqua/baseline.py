"""The baseline customer: one agent, one context, the shop's tools, nothing around it.

What most people build: a Strands agent handed the tools in a single
conversation. No re-reads, no refusals, no checks. It reports done when it
calls done or just stops on its own, the way a user would read "All set!".
Same system prompt, goal and tools as the loops, scored the same way, from
server state.

  python -m aqua.run --loop baseline --model bedrock    # Haiku 4.5, costs money
  python -m aqua.run --loop baseline --model local      # optional: Qwen on Ollama, free

Needs strands-agents. Built from aqua/kit.py, like any agent you write.
"""
from aqua import kit


def episode(task, kind, shop, watch=None):
    from strands import Agent
    ep = kit.episode(watch)
    agent = Agent(model=kit.model(kind), system_prompt=kit.SYSTEM, tools=kit.shop_tools(shop, ep),
                  callback_handler=None)
    return kit.result("baseline", task, shop, ep, agent(task.brief(shop)))
