"""Refuse to start if a key is sitting in a file git tracks.

Keys belong in your environment or `aws configure`, never in the repo: one
push and the whole team (and GitHub) has it. aqua.run, aqua.control and
aqua.doctor call refuse() first. It reads every tracked or staged file and
names the file and line of anything that looks like a key, never the key.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = [
    ("an AWS access key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("an AWS secret key", re.compile(r"(?i)aws_secret_access_key\s*[=:]\s*[\"']?[A-Za-z0-9/+]{40}\b")),
    ("an AWS session token", re.compile(r"(?i)aws_session_token\s*[=:]\s*[\"']?[A-Za-z0-9/+=]{100,}")),
    ("an OpenRouter key", re.compile(r"\bsk-or-v1-[0-9a-f]{32,}")),
    ("an Anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{32,}")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]


def tracked(root=ROOT):
    # None when this isn't a git checkout (a zip download): nothing to leak by push.
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode:
        return None
    return [root / p for p in out.stdout.decode().split("\0") if p]


def scan(root=ROOT):
    """-> [(path relative to root, line number, what it looks like)]"""
    found = []
    for f in tracked(root) or []:
        try:
            if f.stat().st_size > 2_000_000:
                continue
            text = f.read_text(errors="ignore")
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for what, pat in PATTERNS:
                if pat.search(line):
                    found.append((f.relative_to(root).as_posix(), n, what))
    return found


def report(found):
    lines = ["Refusing to start: a key is in a file git tracks."]
    lines += [f"  {f}:{n}  looks like {what}" for f, n, what in found]
    lines += ["Take it out of the file (git rm --cached FILE if the whole file is a key),",
              "and if it was ever pushed, deactivate it and make a new one.",
              "Keys go in your environment or `aws configure` (see CLAUDE.md, Bedrock)."]
    return "\n".join(lines)


def refuse(root=ROOT):
    found = scan(root)
    if found:
        sys.exit(report(found))
