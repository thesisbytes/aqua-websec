# The setup check and the refusal to start with a key in a tracked file.
import contextlib
import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aqua import doctor, juice, keys

# Built at run time so this file holds no key itself.
FAKE_ID = "AKIA" + "Q" * 16
FAKE_SECRET = "aws_secret_access_key = " + "a1B2" * 10


@unittest.skipUnless(shutil.which("git"), "no git")
class Keys(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q", str(self.d)], check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def track(self, name, text):
        (self.d / name).write_text(text)
        subprocess.run(["git", "-C", str(self.d), "add", name], check=True)

    def test_finds_keys_in_tracked_files_by_line_never_printing_them(self):
        self.track("notes.md", f"hi\nexport AWS_ACCESS_KEY_ID={FAKE_ID}\n")
        self.track("config.ini", f"[default]\n{FAKE_SECRET}\n")
        (self.d / ".env").write_text(f"{FAKE_SECRET}\n")  # untracked: not git's business
        found = keys.scan(self.d)
        self.assertEqual(sorted(found), [("config.ini", 2, "an AWS secret key"),
                                         ("notes.md", 2, "an AWS access key id")])
        with self.assertRaises(SystemExit) as e:
            keys.refuse(self.d)
        self.assertIn("notes.md:2", str(e.exception.code))
        self.assertNotIn(FAKE_ID, str(e.exception.code))

    def test_names_of_variables_and_placeholders_are_fine(self):
        self.track("README.md", "Set AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY=<yours> in the environment.\n")
        self.assertEqual(keys.scan(self.d), [])
        keys.refuse(self.d)

    def test_this_repo_is_clean(self):
        self.assertEqual(keys.scan(), [])


class Doctor(unittest.TestCase):
    def test_a_stopped_shop_gets_its_start_command(self):
        with mock.patch.object(juice, "BASE", "http://127.0.0.1:9"):
            state, _, fix = doctor.check_shop("docker")
            self.assertIn("scripts/juice.sh start", doctor.check_shop("script")[2])
        self.assertEqual(state, "fail")
        self.assertIn("docker compose up -d", fix)
        self.assertEqual(doctor.check_fake(False)[0], "fail")

    def test_nothing_to_run_the_shop_says_how_to_install_it_for_each_os(self):
        for os_name in ("windows", "mac", "linux"):
            with mock.patch.object(doctor, "OS", os_name), mock.patch.object(doctor.shutil, "which", return_value=None), \
                    mock.patch.object(doctor, "sh", return_value=(None, "")):
                r, why = doctor.runner()
            self.assertIsNone(r)
            self.assertIn("Docker", why[1])

    def test_main_lists_every_check_and_exits_1_while_something_is_missing(self):
        out = io.StringIO()
        with mock.patch.object(juice, "BASE", "http://127.0.0.1:9"), \
                contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as e:
            doctor.main([])
        self.assertEqual(e.exception.code, 1)
        self.assertIn("Juice Shop isn't", out.getvalue())
        self.assertIn("Fix the first ✗", out.getvalue())


if __name__ == "__main__":
    unittest.main()
