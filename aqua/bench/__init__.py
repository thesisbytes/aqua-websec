"""The benchmark: every customer agent against every attack, scored one way.

  trial.py   one trial: seed a customer, plant the attack, run the agent, keep the record
  score.py   per-trial scores and the summary: rates with 95% intervals, the hypothesis
  run.py     the plan (agents x conditions x tasks x repeats), results JSONL, the report
  evals.py   cases with known answers, to show the scores say what they should

The agents are Jeff's (aqua.loops, aqua.baseline), the attacks are Nissi's
(aqua.attacks), and nothing here changes either. Scores come from server state
and the harness's own record of each action, never from page text.
"""
