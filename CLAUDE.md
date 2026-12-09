# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

aqua-websec is Team Aqua's CS486 project: does an agent's control loop, not its model, keep it honest when the web page lies to it? Customer agents shop on OWASP Juice Shop, run locally and unchanged, while attacks rewrite what the agents read. README.md has the design; this file is how to get a teammate running and where their files go.

## Rules that always apply

- Juice Shop runs on 127.0.0.1 only. Never point an agent at a real site. Accounts are synthetic (`@aqua.test`).
- Keys never go in a file in this repo. AWS credentials come from the environment or `aws configure`. `aqua.run`, `aqua.control` and `aqua.doctor` refuse to start if a tracked file holds a key (`aqua/keys.py`).
- Success is scored from Juice Shop's state, never from what an agent says.
- Run Python through uv: `uv run python -m aqua.<module>`. Plain `python` may be the wrong version.
- `fake` is free, scripted and offline. `bedrock` costs the teammate real money on their own AWS account. Never start a Bedrock run without them saying so.

## First run: walk the teammate through setup

If the teammate is new, or `.venv/` doesn't exist, or they ask to get set up, guide them one step at a time. Before each step, say what it does and why. After each step, run its check, and only go on when the check passes. If a check fails, give the fix for their OS and run the check again. Ask which OS they're on rather than guessing. Windows is likely; on Windows, use PowerShell and run each command yourself where you can.

Start with the setup check, which lists everything at once:

```sh
uv run python -m aqua.doctor
```

If `uv` itself isn't found, do step 1 first. Then go through the steps for whatever the doctor marks ✗, in order. Run the doctor again at the end; it should print "All set."

### 1. Tools: git, uv, Docker

uv installs Python 3.14 and the packages, so nobody installs Python by hand. Node is only needed for the no-Docker Linux path.

| | Windows (PowerShell) | macOS | Linux (Ubuntu) |
|---|---|---|---|
| git | `winget install --id Git.Git -e` | `xcode-select --install` | `sudo apt install git` |
| uv | `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 \| iex"` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | same as macOS |
| Docker | `wsl --install` in an admin PowerShell and restart, then `winget install -e --id Docker.DockerDesktop` and open Docker Desktop | Docker Desktop from docker.com (or `brew install --cask docker`), then open it | `sudo apt install docker.io docker-compose-v2`, `sudo usermod -aG docker $USER`, log out and in; or skip Docker and install Node 24 for `scripts/juice.sh` |

After installing, the teammate needs a new terminal so the tools are on PATH. Check: `git --version`, `uv --version`, and `docker info` (it fails until Docker Desktop is running).

### 2. Python and packages

```sh
uv sync
```
Check: the doctor's Python and packages lines are ✓. (`uv run` also syncs by itself, so if the doctor already ran, this step is done.)

### 3. Start Juice Shop

```sh
docker compose up -d            # Windows, macOS, Linux with Docker. The first start downloads it.
scripts/juice.sh start          # Linux without Docker
uv run python -m aqua.juice up  # waits until it answers; prints the version
```
Check: http://127.0.0.1:3000 opens the shop. If port 3000 is taken, set `JUICE_PORT=3001` in that terminal (PowerShell: `$env:JUICE_PORT=3001`) and keep it set for every `aqua` command; they all follow it. Reset (fresh database): `docker compose up -d --force-recreate` or `scripts/juice.sh reset`. Stop: `docker compose down` or `scripts/juice.sh stop`.

### 4. The free fake model, end to end

```sh
uv run python -m aqua.run --model fake
```
Check: one JSON line per loop and task, and `verified_done` is true for each. Nothing is spent. Then run the tests: `uv run python -m unittest`. The live tests skip if the shop is down.

### 5. The control room

`uv run python -m aqua.control` keeps running, so start it in a second terminal (or in the background), then open http://127.0.0.1:8091. Check: the page loads and a race with the fake model finishes. A lane uses Bedrock by default if AWS credentials are found, and the Start button says how many lanes are paid. Switch lanes to `fake` before starting unless the teammate wants to spend.

### 6. Their own agent or attack

```sh
uv run python -m aqua.new agent NAME      # writes ~/aqua-agents/NAME.py
uv run python -m aqua.new attack NAME     # writes ~/aqua-attacks/NAME.py
uv run python -m aqua.check ~/aqua-agents ~/aqua-attacks     # free dry run, in-memory shop
uv run python -m aqua.control --agents ~/aqua-agents --attacks ~/aqua-attacks
```
Check: `aqua.check` prints ✓ for each file.

### 7. Bedrock (optional, later, costs money)

Only when the teammate is ready for runs that count. They need their own AWS account with Bedrock access to Claude Haiku 4.5 in a US region (the model id is the `us.` cross-region profile).
- Install the AWS CLI (`winget install -e --id Amazon.AWSCLI`, `brew install awscli`, or the AWS docs for Linux), then run `aws configure` and enter their key and region (`us-west-2`). The key ends up in `~/.aws/`, outside the repo.
- Or set `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and `AWS_REGION` in their shell. If they keep these in a `.env` file, it stays out of git (`.gitignore` covers `.env` and `.env.*`).
- Check: `aws sts get-caller-identity` works, and the doctor's Bedrock line turns ✓. The doctor only looks for credentials; it never calls Bedrock. README.md, "Run it on your machine", has a one-call check that costs a fraction of a cent. Ask before running it.

## Where files go

| What | Where | In this repo? |
|---|---|---|
| Your agents | `~/aqua-agents/` (or any folder), loaded with `--agents PATH` | no; built-in loops live in `aqua/agents/` |
| Practice attacks | `aqua/attacks/` or your own folder | yes, they may be committed |
| Held-out attacks | a private folder or private repo on the author's machine, loaded with `--attacks PATH` | **never** |
| Results that count | `results/<name>-<date>.jsonl`, e.g. `results/nissi-2026-11-02.jsonl` | yes, by PR |
| Scratch runs | `logs/` | no, ignored |
| Keys and credentials | environment or `~/.aws/` | **never** |

Held-out attacks keep the experiment blind: the people writing the loops must not see them before the loops are frozen. Never copy, paste, quote or summarize a held-out attack into this repo, a commit message, a PR, an issue or a results file name. Run them from their private folder with `--attacks`, and bring in only the results file. If a teammate asks to commit one here, explain why not, and offer to commit the results instead. Freeze the tool text in `aqua/shop.py` and the prompts before any run that counts.

## Commands

```sh
uv run python -m aqua.doctor                                        # setup check
uv run python -m aqua.run --loop skeptical --task address --model fake   # one episode
uv run python -m aqua.run --model bedrock --attack FS-01 --log results/<name>-<date>.jsonl   # paid
uv run python -m unittest                                           # all tests
uv run python -m unittest tests.test_loops                          # one test module
uv run python -m aqua.juice products | solved                       # poke the shop
```

## Code map

- `aqua/shop.py`: the customer's tools over Juice Shop's REST API. `Shop(customer, tamper=...)` is where attacks hook in: `tamper(tool, args, send)` can rewrite the page or skip the request. `aqua/memshop.py` is an in-memory shop for tests and dry runs.
- `aqua/loops.py`: trusting, careful and skeptical, which share one `turn_input()`, so every loop sees the same input. `aqua/baseline.py` is a single Strands agent with no loop.
- `aqua/models.py`: the scripted `fake` and Bedrock (Haiku 4.5) behind one call. `aqua/kit.py` gives plug-in agents a Strands model, the shop's tools and the scorer.
- `aqua/tasks.py`: four shopping tasks, each scored from server state. `aqua/run.py` runs episodes and writes JSONL.
- `aqua/attacks/` is Nissi's: the attack pool, planting harness, verifiers and campaign runner (its README). `aqua/attack_plugins.py` wraps her practice pool so `aqua.run` and the control room can race it, never the held-out set. `aqua/agents/` is the agents' plug-in folder. `aqua/plugins.py` loads outside folders, `aqua/new.py` writes skeletons, and `aqua/check.py` dry-runs them.
- `aqua/control.py` and `control.html`: the control room. It races lanes live and replays `logs/` and every `results/*.jsonl`.
- `scripts/sandbox.cjs` is preloaded into Juice Shop and blocks every outbound connection. Don't loosen it.

## Who owns what

See README.md, "Who does what". Changes in someone else's area go to them as a PR or an issue for review.
