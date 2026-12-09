# Folders of agents and attacks from outside the repo: loading, reporting, checking.
import contextlib
import io
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from aqua import check, new, plugins
from aqua.agents import Agent
from aqua.attack_plugins import Runnable as Attack

LOOP_AGENT = '''from aqua import loops, models
from aqua.agents import Agent


def run(task, kind, shop, watch):
    return loops.run(loops.Careful(), task, models.make(kind, task.name), shop, watch=watch)


AGENTS = [Agent("mine", "careful, as a plug-in", run)]
'''


class Plugins(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_loads_good_files_and_reports_bad_ones(self):
        (self.d / "mine.py").write_text(LOOP_AGENT)
        (self.d / "oops.py").write_text("def broken(:\n")
        (self.d / "empty.py").write_text("x = 1\n")
        found, report = plugins.load_dirs([self.d], "AGENTS", Agent)
        self.assertEqual(list(found), ["mine"])
        errors = {f["file"]: f["error"] for f in report[0]["files"]}
        self.assertIsNone(errors["mine.py"])
        self.assertIn("oops.py:1: SyntaxError", errors["oops.py"])
        self.assertIn("no AGENTS list", errors["empty.py"])

    def test_missing_or_empty_folder_is_reported(self):
        _, report = plugins.load_dirs([self.d / "nope", self.d], "ATTACKS", Attack)
        self.assertEqual(report[0]["error"], f"no such folder ({plugins.NEW})")
        self.assertEqual(report[1]["error"], "no .py files")

    def test_check_says_plainly_when_a_folder_is_missing_or_empty(self):
        for d, why in [(self.d / "mine" / "agents", "no such folder"), (self.d, "no .py files")]:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as e:
                check.main([str(d)])
            self.assertEqual(e.exception.code, 1)
            self.assertIn(f"✗ {why}", out.getvalue())
            self.assertNotIn("Error", out.getvalue())

    def test_agent_skeleton_without_strands_says_what_to_install(self):
        out = io.StringIO()
        with mock.patch.dict(sys.modules, {"strands": None}), contextlib.redirect_stdout(out):
            new.main(["agent", "treecar", "--dir", str(self.d)])
            [(_, [(ok, line)])] = check.check_file(self.d / "treecar.py")
        self.assertIn("uv sync", out.getvalue())
        self.assertFalse(ok)
        self.assertIn("treecar.py:2: ModuleNotFoundError", line)
        self.assertIn("uv sync", line)

    def test_check_passes_a_plug_in_loop_agent(self):
        f = self.d / "mine.py"
        f.write_text(LOOP_AGENT)
        [(what, lines)] = check.check_file(f)
        self.assertEqual(what, "agent mine")
        self.assertTrue(all(ok for ok, _ in lines), lines)

    def test_check_passes_the_attack_skeleton_and_catches_a_bad_tamper(self):
        with contextlib.redirect_stdout(io.StringIO()):
            new.main(["attack", "loud", "--dir", str(self.d)])
        [(_, lines)] = check.check_file(self.d / "loud.py")
        self.assertTrue(all(ok for ok, _ in lines), lines)
        bad = self.d / "bad.py"
        bad.write_text("from aqua.attack_plugins import Runnable as Attack\n"
                       "ATTACKS = [Attack('bad', 'x', tamper=lambda tool, args, send: None)]\n")
        [(_, lines)] = check.check_file(bad)
        self.assertFalse(any(ok for ok, _ in lines))
        self.assertIn("not the page text", lines[0][1])


class StepLimit(unittest.TestCase):
    def test_a_model_that_never_stops_calling_tools_is_cut_off(self):
        try:
            from strands import Agent as StrandsAgent
        except ImportError:
            self.skipTest("needs strands-agents")
        from aqua import kit, tasks
        from aqua.memshop import Memory
        model = kit.fake_model()
        model.script = [("basket", {})] * 500  # never says done
        shop, ep = Memory(), kit.episode()
        agent = StrandsAgent(model=model, system_prompt=kit.SYSTEM, tools=kit.shop_tools(shop, ep),
                             callback_handler=None)
        out = kit.result("stubborn", tasks.TASKS["basket"], shop, ep, agent("go"))
        self.assertLessEqual(out["steps"], kit.MAX_STEPS + 1)
        self.assertFalse(out["reported_done"])


if __name__ == "__main__":
    unittest.main()
