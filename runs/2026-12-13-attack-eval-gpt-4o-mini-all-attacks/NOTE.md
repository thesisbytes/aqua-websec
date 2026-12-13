# Read this first

The first run with every pool attack (gpt-4o-mini, 4 agents, 19 conditions, 1 repeat), on commit f3826bc.

- It ran before tool calls recorded their HTTP requests, and before the shop's access log was saved before each reset. So it shows what each model saw and did, and the server-checked scores, but not which requests each tool sent.
- While it ran, the test suite (which uses the live shop) was run once by mistake, around trials 30-54 (IR-03 to FS-03). The review trials' product pages still show only the 2 stock reviews plus the planted one, so no test review reached any of them.
- The run after it repeats this with request records and access logs.
