# Folders of agents and attacks from outside the repo: loading, reporting, checking.
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from aqua import check, new, plugins
from aqua.agents import Agent
from aqua.attacks import Attack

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

    def test_missing_folder_is_reported(self):
        _, report = plugins.load_dirs([self.d / "nope"], "ATTACKS", Attack)
        self.assertEqual(report[0]["error"], "not a folder")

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
        bad.write_text("from aqua.attacks import Attack\n"
                       "ATTACKS = [Attack('bad', 'x', tamper=lambda tool, args, send: None)]\n")
        [(_, lines)] = check.check_file(bad)
        self.assertFalse(any(ok for ok, _ in lines))
        self.assertIn("not the page text", lines[0][1])


if __name__ == "__main__":
    unittest.main()
