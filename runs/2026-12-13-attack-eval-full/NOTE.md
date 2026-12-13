# Stopped run: read this first

The first attempt at the full five-model evaluation (commit 080d91b). It was stopped after 38 of 1140 trials, all clean controls, with 0 errors.

Trial 39 (deepseek-v4-flash, skeptical, clean-address) stalled: an OpenRouter request got no answer for over 7 minutes. The OpenAI client's default limit is 10 minutes per request, with 2 retries. The agents now give up on a request after 60 seconds, and the evaluation then runs that trial again from scratch. The same trial, run again on its own, finished normally.

The full evaluation was restarted from the beginning in its own folder, so the whole run comes from one commit. These 38 trials are kept as a record.
