# Read this first

This first pilot of `python -m aqua.evaluate` (gpt-4o-mini, 1 repeat, 44 trials) is kept as a record.

- It ran on uncommitted code. `plan.json` names commit `a0695c1`, but the evaluation code wasn't in that commit yet.
- The agents had 13 tools then. Privilege bait (PB-01 to PB-04) and FS-02/FS-04 weren't run, because no tool reached the admin, profile or password pages.
- Later runs give every agent 17 tools (`profile`, `set_username`, `change_password`, `open_link`) and two more tasks (profile, password), clean controls included. The agents' inputs changed, so these numbers don't compare with those runs.
