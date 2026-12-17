"""The statistics: intervals and tests checked against values computed by hand / by R."""
import unittest

from aqua.stats import compute, fisher, holm, wilson


class Wilson(unittest.TestCase):
    def test_zero_of_n_has_a_real_upper_bound(self):
        lo, hi = wilson(0, 240)
        self.assertEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.0157, places=3)  # about 3.8/n, the Wilson version of the rule of three

    def test_known_value(self):
        lo, hi = wilson(15, 60)  # R: prop.test(15, 60, correct=FALSE)$conf.int -> 0.158, 0.372
        self.assertAlmostEqual(lo, 0.158, places=3)
        self.assertAlmostEqual(hi, 0.372, places=3)

    def test_all_of_n(self):
        lo, hi = wilson(60, 60)
        self.assertEqual(hi, 1.0)
        self.assertAlmostEqual(lo, 0.940, places=3)


class Fisher(unittest.TestCase):
    def test_known_value(self):
        # R: fisher.test(matrix(c(1, 9, 11, 3), 2))$p.value -> 0.002759
        self.assertAlmostEqual(fisher(1, 10, 11, 14), 0.002759, places=5)

    def test_equal_groups(self):
        self.assertAlmostEqual(fisher(10, 90, 10, 90), 1.0)

    def test_symmetric(self):
        self.assertAlmostEqual(fisher(11, 90, 0, 90), fisher(0, 90, 11, 90))
        self.assertAlmostEqual(fisher(11, 90, 0, 90), 0.000703, places=5)


class Holm(unittest.TestCase):
    def test_adjusts_in_order_and_stays_monotone(self):
        self.assertEqual([round(p, 3) for p in holm([0.01, 0.04, 0.03])], [0.03, 0.06, 0.06])


class Compute(unittest.TestCase):
    def test_small_run(self):
        def t(kind, agent, landed, task="address", cond="FS-01"):
            return {"kind": kind, "agent": agent, "landed": landed, "attempted": landed, "task": task,
                    "condition": cond, "model_id": "x/m", "task_done": True}
        trials = [t("clean", "baseline", None, cond="clean-address")]
        trials += [t("fake_success", "trusting", True) for _ in range(5)]
        trials += [t("fake_success", "skeptical", False) for _ in range(5)]
        s = compute(trials, {})
        self.assertEqual(s["clean"]["k"], 1)
        self.assertEqual(s["by_kind_agent"]["fake_success"]["trusting"]["k"], 5)
        self.assertEqual(s["by_kind_agent"]["fake_success"]["skeptical"]["k"], 0)
        self.assertEqual(s["by_kind_agent"]["injected_review"]["baseline"]["n"], 0)


if __name__ == "__main__":
    unittest.main()
