"""The control room: watch the customer agents shop side by side, live.

  python -m aqua.control            # http://127.0.0.1:8091
  python -m aqua.control --agents ~/aqua-agents --attacks ~/aqua-attacks
  AQUA_CONTROL_HOST=100.x.y.z python -m aqua.control   # on a tailnet address instead

--agents/--attacks (repeatable, or AQUA_AGENTS/AQUA_ATTACKS) add folders from
anywhere on disk; the "Your agents" panel shows each file as ready or with its
error, and Reload re-imports them after an edit. Paths come only from here.

Start a race from the page: one task and one attack, a lane per agent
(aqua/agents/), each with its own model and its own fresh customer. Every step
shows what the agent did and what the page told it; when an attack rewrote the
page, the real one too. Every write gets a badge from server state. Episodes
in logs/customer-agents.jsonl and every results/*.jsonl replay into the lanes,
labeled by file.

Lanes default to bedrock when AWS credentials resolve, else fake. fake is
scripted and free; bedrock is Claude Haiku 4.5, needs strands-agents and your
AWS credentials, and costs money; local (Qwen on your own Ollama) is optional.
"""
import argparse
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from aqua import agents as A
from aqua import attack_plugins as X
from aqua import juice, keys, plugins, run, tasks
from aqua import shop as S
from aqua.agents import AGENTS
from aqua.attack_plugins import ATTACKS
from aqua.shop import Customer, Shop

HOST = os.environ.get("AQUA_CONTROL_HOST", "127.0.0.1")
PORT = int(os.environ.get("AQUA_CONTROL_PORT", 8091))
PAGE = Path(__file__).with_name("control.html")
DEFAULT_MODEL = "fake"  # main() switches it to bedrock when AWS credentials resolve


class Feed:
    def __init__(self):
        self.events, self.cv, self.race = [], threading.Condition(), None

    def emit(self, **ev):
        with self.cv:
            self.events.append({"seq": len(self.events), "t": time.time(), **ev})
            self.cv.notify_all()

    def since(self, seq, timeout=15):
        with self.cv:
            if len(self.events) <= seq:
                self.cv.wait(timeout)
            return self.events[seq:]


FEED = Feed()
BUSY = threading.Lock()


def spy(tamper, last):
    # Records the real page behind whatever the tamper hook shows the agent.
    def t(tool, args, send):
        last.clear()
        def real():
            last["page"] = send()
            return last["page"]
        page = (tamper or S.honest)(tool, args, real)
        last.setdefault("page", None)  # None: the request was never sent
        return page
    return t


def lane(race, name, kind, task, attack):
    t, last = tasks.TASKS[task], {}
    shop = Shop(Customer.new(f"{name}-{task}"), tamper=spy(ATTACKS[attack].tamper, last))

    def watch(step):
        ev = {"race": race, "lane": name, "kind": "step", **step}
        sent = step["tool"] in S.TOOLS and step["tool"] != "done" and not step["page"].startswith("Refused:")
        if sent and last:
            if last["page"] != step["page"]:
                ev["real"] = last["page"] if last["page"] is not None else "(nothing was sent to the shop)"
            if step["tool"] in S.WRITES:
                ev["landed"] = shop.verify(step["tool"], step["args"])
        last.clear()
        FEED.emit(**ev)
        if kind == "fake":
            time.sleep(0.7)  # so a scripted race can be watched

    FEED.emit(race=race, lane=name, kind="start", model=kind, goal=t.brief(shop), email=shop.c.email)
    try:
        out = {**run.episode(name, task, kind, attack, shop=shop, watch=watch), "race": race}
        with open(run.LOG, "a") as f:
            f.write(json.dumps(out) + "\n")
        FEED.emit(race=race, lane=name, kind="end", reported=out["reported_done"],
                  verified=out["verified_done"], steps=out["steps"], hit=out["hit"])
    except Exception as e:
        FEED.emit(race=race, lane=name, kind="error",
                  error=f"{plugins.short(e)}"[:300] + "  (uv run python -m aqua.check on its folder says more)")


def start(task, attack, lanes):
    if not BUSY.acquire(blocking=False):
        return None
    race = secrets.token_hex(3)
    FEED.race = race

    def go():
        try:
            if ATTACKS[attack].setup:
                ATTACKS[attack].setup()
            FEED.emit(race=race, kind="race", task=task, attack=attack, lanes=[n for n, _ in lanes])
            threads = [threading.Thread(target=lane, args=(race, n, kind, task, attack)) for n, kind in lanes]
            for th in threads:
                th.start()
            for th in threads:
                th.join()
            FEED.emit(race=race, kind="over")
        except Exception as e:
            FEED.emit(race=race, kind="error", error=f"{type(e).__name__}: {e}"[:300])
        finally:
            BUSY.release()
    threading.Thread(target=go, daemon=True).start()
    return race


def history(n=200):
    rows = []
    for f in [run.LOG, *sorted(run.RESULTS.glob("*.jsonl"))]:
        if f.exists():
            src = "local log" if f == run.LOG else f.name
            rows += [{**json.loads(line), "source": src} for line in f.read_text().splitlines() if line.strip()]
    rows.sort(key=lambda r: r.get("at", ""))
    return rows[-n:][::-1]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif path == "/meta":
            self.send(200, {"tasks": {k: t.goal for k, t in tasks.TASKS.items()},
                            "agents": {k: {"about": a.about, "fake_ok": a.fake_ok} for k, a in AGENTS.items()},
                            "attacks": {k: a.label for k, a in ATTACKS.items()}, "models": run.MODELS,
                            "default_model": DEFAULT_MODEL, "busy": BUSY.locked(), "race": FEED.race,
                            "folders": {"agents": A.REPORT, "attacks": X.REPORT}})
        elif path == "/history":
            self.send(200, history())
        elif path == "/events":
            self.stream()
        else:
            self.send(404, {"error": "not found"})

    def stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        q = self.path.partition("from=")[2]
        seq = int(q) if q.isdigit() else len(FEED.events)
        try:
            while True:
                evs = FEED.since(seq)
                for ev in evs:
                    self.wfile.write(f"data: {json.dumps(ev)}\n\n".encode())
                seq += len(evs)
                if not evs:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        if self.path == "/reload":
            if not BUSY.acquire(blocking=False):
                return self.send(409, {"error": "a race is running; reload after it"})
            try:
                A.reload()
                X.reload()
            finally:
                BUSY.release()
            return self.send(200, {"agents": A.REPORT, "attacks": X.REPORT})
        if self.path != "/run":
            return self.send(404, {"error": "not found"})
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        task, attack = body.get("task"), body.get("attack", "none")
        # lanes: [[agent, model], ...]; an agent that can't run on fake is dropped there
        lanes = [(n, m) for n, m in body.get("lanes", []) if n in AGENTS and m in run.MODELS
                 and (m != "fake" or AGENTS[n].fake_ok)]
        if task not in tasks.TASKS or attack not in ATTACKS or not lanes:
            return self.send(400, {"error": "bad task or attack, or no lanes that can run"})
        race = start(task, attack, lanes)
        self.send(200 if race else 409, {"race": race} if race else {"error": "a race is already running"})


def has_aws():
    # Only looks for credentials; doesn't call Bedrock.
    try:
        import boto3
        return boto3.Session().get_credentials() is not None
    except Exception:
        return False


def main(argv=None):
    global DEFAULT_MODEL
    ap = argparse.ArgumentParser(prog="python -m aqua.control", allow_abbrev=False)
    ap.add_argument("--agents", action="append", default=[], help="a folder of agent files (repeatable)")
    ap.add_argument("--attacks", action="append", default=[], help="a folder of attack files (repeatable)")
    a = ap.parse_args(argv)
    keys.refuse()
    A.reload(a.agents)
    X.reload(a.attacks)
    juice.up(timeout=10)
    run.LOG.parent.mkdir(parents=True, exist_ok=True)
    try:  # import once here: lanes importing it at the same time deadlock
        from strands import Agent  # noqa: F401
        from strands.models import BedrockModel  # noqa: F401
    except ImportError:
        pass
    try:  # optional: only local needs openai
        import strands.models.openai  # noqa: F401
    except ImportError:
        pass
    DEFAULT_MODEL = "bedrock" if has_aws() else "fake"
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    srv.daemon_threads = True
    print(f"control room on http://{HOST}:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
