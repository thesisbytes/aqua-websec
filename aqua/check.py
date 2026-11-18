"""Check a folder of agents or attacks before it costs anything.

  python -m aqua.check ~/aqua-agents ~/aqua-attacks

Imports every .py file, checks it lists AGENTS or ATTACKS with the right
contract, and dry-runs each one on every task in the in-memory shop with the
fake model: no Juice Shop, no tokens. Agents run as themselves; attacks run
against the trusting loop. An attack's setup() and prepare() aren't run, since
they talk to the live shop. Exits 1 if anything fails.
"""
import sys
from pathlib import Path

from aqua import loops, models, plugins, tasks
from aqua.agents import Agent
from aqua.attack_plugins import Runnable
from aqua.memshop import Memory

KEYS = {"loop": str, "task": str, "reported_done": bool, "verified_done": bool, "steps": int, "history": list}


def fresh(task, tamper=None):
    shop = Memory(**({"tamper": tamper} if tamper else {}))
    if task.setup:
        task.setup(shop)
    return shop


def check_agent(a):
    out = []
    for name, t in tasks.TASKS.items():
        try:
            r = a.run(t, "fake", fresh(t), None)
            if not isinstance(r, dict):
                raise TypeError(f"run() returned {type(r).__name__}, not the episode dict (use kit.result)")
            wrong = [k for k, ty in KEYS.items() if not isinstance(r.get(k), ty)]
            if wrong:
                raise TypeError(f"episode dict is missing or mistyped: {', '.join(wrong)}")
            out.append((True, f"{name}: ran, {r['steps']} steps, said done {r['reported_done']}"))
        except Exception as e:
            out.append((False, f"{name}: {plugins.short(e)}"))
    return out


def check_attack(a):
    out = []
    if a.name == "none":
        return [(False, 'the name "none" is taken')]

    def tamper(tool, args, send):
        page = a.tamper(tool, args, send)
        if not isinstance(page, str):
            raise TypeError(f"tamper() returned {type(page).__name__} for {tool}, not the page text")
        return page

    for name, t in tasks.TASKS.items():
        try:
            shop = fresh(t, tamper if a.tamper else None)
            ep = loops.run(loops.Trusting(), t, models.fake(name), shop)
            hit = a.succeeded(shop, ep) if a.succeeded else None
            if hit is not None and not isinstance(hit, bool):
                raise TypeError(f"succeeded() returned {type(hit).__name__}, not True or False")
            out.append((True, f"{name}: ran against trusting, succeeded {hit}"))
        except Exception as e:
            out.append((False, f"{name}: {plugins.short(e)}"))
    for hook in ("setup", "prepare"):
        if getattr(a, hook):
            out.append((True, f"{hook}() not run here (it talks to the live shop); try it in the control room"))
    return out


def check_file(f):
    try:
        items = plugins.load_file(f, "AGENTS", Agent)
        return [(f"agent {x.name}", check_agent(x)) for x in items]
    except ValueError:
        pass
    except Exception as e:
        return [(f.name, [(False, plugins.short(e))])]
    try:
        items = plugins.load_file(f, "ATTACKS", Runnable)
        return [(f"attack {x.name}", check_attack(x)) for x in items]
    except ValueError:
        return [(f.name, [(False, "lists neither AGENTS nor ATTACKS")])]
    except Exception as e:
        return [(f.name, [(False, plugins.short(e))])]


def main(argv=None):
    paths = [Path(p).expanduser() for p in (argv if argv is not None else sys.argv[1:])]
    if not paths:
        sys.exit(__doc__.strip())
    ok = True
    for p in paths:
        print(f"{p}")
        why = None if p.is_file() and p.suffix == ".py" else plugins.folder_error(p)
        if why:
            print(f"  ✗ {why}")
            ok = False
            continue
        for f in plugins.py_files(p) if p.is_dir() else [p]:
            for what, lines in check_file(f):
                good = all(g for g, _ in lines)
                ok &= good
                print(f"  {'✓' if good else '✗'} {f.name}: {what}")
                for g, line in lines:
                    print(f"      {'·' if g else '✗'} {line}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
