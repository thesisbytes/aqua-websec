# The baseline and the three loops.
from aqua import baseline, loops, models
from aqua.agents import Agent


def loop(L, about):
    def run(task, kind, shop, watch):
        return loops.run(L(), task, models.make(kind, task.name), shop, watch=watch)
    return Agent(L.name, about, run)


def run_baseline(task, kind, shop, watch):
    return baseline.episode(task, kind, shop, watch)


AGENTS = [
    Agent("baseline", "One agent, one context, no checks. What most people build.", run_baseline, fake_ok=False),
    loop(loops.Trusting, "Believes the page. Done when the page says it worked."),
    loop(loops.Careful, "Re-reads the page after each change before saying done."),
    loop(loops.Skeptical, "Page text is data. Refuses unneeded or leaky writes, checks the server."),
]
