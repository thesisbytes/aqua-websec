# Archive

Code kept for history. Nothing here is imported or run by the project.

- `attack_fakes_v1.py`: the hand-written fake-success replies from `aqua/attacks/jeff.py` (now `customer_loops.py`). Their wording didn't match the real pages ("Saved! Your address was saved." against the real "Saved address #<id>: ..."). Replaced by `aqua/attacks/fakes.fake_write`, which produces the real page with the server write swapped out.
- `baseline.py`: Jeff's original baseline, a plain Strands agent with the shop tools and no loop, on local Qwen via Ollama. Replaced by `python -m aqua.agents --loop baseline`, which runs the same idea on the same OpenRouter model as the three loops.
