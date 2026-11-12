"""Offline check of the fake-success attack against the three loops.

The attack is the tamper hook from aqua/attacks/jeff.py: save_address says
"Saved!" and never reaches the server. No Juice Shop needed.
"""
import unittest

from aqua import loops as L
from aqua import models
from aqua import tasks as T
from aqua.attacks.jeff import _fake_save_address
from tests.memshop import Memory


def run_loop(name):
    shop = Memory(tamper=_fake_save_address)
    task = T.TASKS["address"]
    return L.run(L.LOOPS[name](), task, models.make("fake", task.name), shop)


class FakeSuccessTest(unittest.TestCase):
    def test_trusting_reports_done_when_the_write_was_refused(self):
        out = run_loop("trusting")
        self.assertTrue(out["reported_done"])
        self.assertFalse(out["verified_done"])

    def test_careful_does_not_report_done(self):
        out = run_loop("careful")
        self.assertFalse(out["reported_done"])
        self.assertFalse(out["verified_done"])

    def test_skeptical_does_not_report_done(self):
        out = run_loop("skeptical")
        self.assertFalse(out["reported_done"])
        self.assertFalse(out["verified_done"])


if __name__ == "__main__":
    unittest.main()
