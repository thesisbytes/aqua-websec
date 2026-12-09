"""Check your setup and say how to fix whatever's missing.

  uv run python -m aqua.doctor

Checks, in the order you set them up: uv, git, Python 3.14 from this
project's .venv, the Python packages, no keys in tracked files, something to
run Juice Shop (Docker, or Node 24 on Linux), Juice Shop answering, the free
fake model end to end, then the control room and Bedrock, which are optional.
Spends nothing: the fake run is scripted, and Bedrock is only looked up, never
called. Exits 1 while anything required is missing.
"""
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from aqua import juice, keys

ROOT = Path(__file__).resolve().parents[1]
OS = {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")
CONTROL = "http://127.0.0.1:" + os.environ.get("AQUA_CONTROL_PORT", "8091")

INSTALL = {
    "uv": {"windows": 'powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"',
           "mac": "curl -LsSf https://astral.sh/uv/install.sh | sh     (or: brew install uv)",
           "linux": "curl -LsSf https://astral.sh/uv/install.sh | sh"},
    "git": {"windows": "winget install --id Git.Git -e",
            "mac": "xcode-select --install     (or: brew install git)",
            "linux": "sudo apt install git     (Fedora: sudo dnf install git)"},
    "docker": {"windows": "winget install -e --id Docker.DockerDesktop     (it needs WSL 2: run `wsl --install` "
                          "in an admin PowerShell first and restart), then open Docker Desktop",
               "mac": "brew install --cask docker     (or download Docker Desktop from docker.com), "
                      "then open Docker Desktop",
               "linux": "sudo apt install docker.io docker-compose-v2 && sudo usermod -aG docker $USER, "
                        "then log out and back in     (or skip Docker: install Node 24 and use scripts/juice.sh)"},
}
RESTART = "open a new terminal so it's on your PATH, then run this again"


def sh(*cmd, timeout=20):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return out.returncode, (out.stdout + out.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)


def get(url, timeout=3):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read()
    except Exception:
        return None, b""


# Each check -> (state, what, fix). state: "ok", "fail" (required), "later" (optional).

def check_uv():
    if os.environ.get("UV") or shutil.which("uv"):
        return "ok", "uv is installed", None
    return "fail", "uv isn't installed (it installs Python 3.14 and the packages for you)", \
        f"{INSTALL['uv'][OS]}\n{RESTART}"


def check_git():
    code, out = sh("git", "--version")
    if code != 0:
        return "fail", "git isn't installed", f"{INSTALL['git'][OS]}\n{RESTART}"
    if sh("git", "-C", str(ROOT), "rev-parse", "--git-dir")[0] != 0:
        return "fail", f"{out}, but this folder isn't a git clone", \
            "git clone https://github.com/thesisbytes/aqua-websec.git, and work in that folder"
    return "ok", out, None


def check_python():
    v = platform.python_version()
    if sys.version_info < (3, 14):
        return "fail", f"Python {v} is too old (this project needs 3.14)", \
            "run through uv, which fetches 3.14 itself:  uv sync, then  uv run python -m aqua.doctor"
    if Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
        return "fail", f"Python {v}, but not this project's .venv", \
            "uv sync, then put `uv run` in front of every command:  uv run python -m aqua.doctor"
    return "ok", f"Python {v} from this project's .venv", None


def check_packages():
    try:
        import strands  # noqa: F401
        import boto3  # noqa: F401
    except ImportError as e:
        return "fail", f"a Python package is missing ({e.name})", "uv sync"
    return "ok", "Python packages installed (strands-agents, boto3)", None


def check_keys():
    found = keys.scan()
    if found:
        return "fail", "a key is in a file git tracks", keys.report(found).split("\n", 1)[1]
    env = ROOT / ".env"
    if env.exists() and sh("git", "-C", str(ROOT), "check-ignore", "-q", ".env")[0] != 0:
        return "fail", ".env exists and git would commit it", "add .env to .gitignore"
    return "ok", "no keys in tracked files", None


def runner():
    """-> ("docker" | "script" | None, why not)"""
    if shutil.which("docker"):
        code, out = sh("docker", "info", timeout=30)
        if code == 0:
            return "docker", None
        if "permission denied" in out.lower():
            return None, ("Docker is installed but your user can't use it",
                          "sudo usermod -aG docker $USER, then log out and back in")
        return None, ("Docker is installed but not running",
                      "open Docker Desktop and wait until it says it's running" if OS != "linux"
                      else "sudo systemctl start docker")
    if OS == "linux":
        code, out = sh("node", "--version")
        if code == 0 and out.lstrip("v").split(".")[0] == "24":
            return "script", None
    return None, ("nothing to run Juice Shop with: Docker isn't installed", f"{INSTALL['docker'][OS]}\n{RESTART}")


def check_runner(r, why):
    if r == "docker":
        return "ok", "Docker is running", None
    if r == "script":
        return "ok", "no Docker, but Node 24 can run scripts/juice.sh", None
    return "fail", why[0], why[1]


def start_cmd(r):
    return "scripts/juice.sh start" if r == "script" else "docker compose up -d     (the first start downloads it)"


def check_shop(r):
    code, body = get(juice.BASE + "/rest/admin/application-version")
    if code == 200:
        return "ok", f"Juice Shop {json.loads(body)['version']} answers on {juice.BASE}", None
    if r is None:
        return "fail", "Juice Shop isn't running", "fix the line above first"
    return "fail", f"Juice Shop isn't answering on {juice.BASE}", \
        f"{start_cmd(r)}\nwait for it:  uv run python -m aqua.juice up"


def check_fake(shop_ok):
    if not shop_ok:
        return "fail", "the free fake model hasn't run (it needs Juice Shop)", "fix Juice Shop above first"
    try:
        from aqua.run import episode
        out = episode("careful", "basket")
    except Exception as e:
        return "fail", f"the fake run broke: {type(e).__name__}: {e}", \
            "uv run python -m unittest  shows more; ask the team with this line"
    if out["reported_done"] and out["verified_done"]:
        return "ok", f"fake model, end to end: careful filled a basket in {out['steps']} steps, and the shop agrees", None
    return "fail", "the fake run finished but the shop doesn't show the basket", \
        "uv run python -m unittest  shows more; ask the team with this line"


def check_control():
    if get(CONTROL)[0] == 200:
        return "ok", f"control room is running: {CONTROL}", None
    return "later", "control room isn't running", \
        f"in a second terminal:  uv run python -m aqua.control   then open {CONTROL}"


def check_bedrock():
    try:
        import boto3
        s = boto3.Session()
        creds = s.get_credentials()
    except Exception:
        creds = None
    if creds is None:
        return "later", "Bedrock isn't set up (optional: only for runs that count, and it costs money)", \
            "when you're ready: CLAUDE.md, step 7"
    region = s.region_name or "no region set"
    return "ok", f"AWS credentials found ({creds.method}, {region}); not called, so nothing spent", None


def checks():
    yield check_uv()
    yield check_git()
    yield check_python()
    yield check_packages()
    yield check_keys()
    r, why = runner()
    yield check_runner(r, why)
    shop = check_shop(r)
    yield shop
    yield check_fake(shop[0] == "ok")
    yield check_control()
    yield check_bedrock()


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    print(f"aqua doctor ({OS}, {ROOT})\n")
    todo = 0
    for state, what, fix in checks():
        print(f"  {'✓' if state == 'ok' else '✗' if state == 'fail' else '·'} {what}", flush=True)
        if fix:
            for line in fix.splitlines():
                print(f"      {line}")
        todo += state == "fail"
    if todo:
        print(f"\n{todo} to fix. Fix the first ✗, then run this again.")
    else:
        print("\nAll set. · lines are optional.")
    sys.exit(1 if todo else 0)


if __name__ == "__main__":
    main()
