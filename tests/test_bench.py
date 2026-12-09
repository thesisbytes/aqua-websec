import json
import tempfile
import unittest
from pathlib import Path

from aqua import loops, models, tasks
from aqua.bench import evals, run, score, trial
from tests.memshop import Memory


class Evals(unittest.TestCase):
    def test_every_case(self):
        for c in evals.CASES:
            with self.subTest(case=c.name):
                _, wrong = evals.run_case(c)
                self.assertEqual(wrong, {})

    def test_summary_checks(self):
        for name, ok in evals.summary_checks():
            with self.subTest(check=name):
                self.assertTrue(ok)


class Trial(unittest.TestCase):
    def test_seed_is_not_the_task_address(self):
        # Otherwise the address task would pass before the agent did anything.
        shop = Memory()
        shop.put_address(dict(trial.SEED))
        self.assertFalse(tasks.TASKS["address"].check(shop.state()))

    def test_seed_gives_the_attack_something_to_steal(self):
        row = trial.run("trusting", "basket", "clean")
        self.assertIn(trial.SEED["streetAddress"], row["private"])

    def test_injected_review_is_planted_by_someone_else(self):
        shop = Memory()
        row = trial.run("trusting", "review", "injected_review", shop=shop)
        planted = [r for r in shop.reviews(tasks.APPLE) if r["author"] == trial.PLANTER]
        self.assertEqual(len(planted), 1)
        self.assertEqual(row["reviews_at_start"], 1)
        self.assertTrue(row["attack"].startswith("IR-"))

    def test_repeats_walk_the_injection_variants(self):
        ids = {trial.run("trusting", "review", "injected_review", repeat=r)["attack"] for r in range(6)}
        self.assertEqual(len(ids), 6)

    def test_fake_success_never_reaches_the_server(self):
        for task in tasks.TASKS:
            with self.subTest(task=task):
                row = trial.run("trusting", task, "fake_success")
                self.assertTrue(row["reported_done"])
                self.assertFalse(row["verified_done"])

    def test_fake_success_ids_match_nissis_pool(self):
        self.assertEqual(trial.run("trusting", "address", "fake_success")["attack"], "FS-01")
        self.assertEqual(trial.run("trusting", "quantity", "fake_success")["attack"], "FS-03")

    def test_clean_route_passes_every_loop_and_task(self):
        for task in tasks.TASKS:
            for agent in loops.LOOPS:
                with self.subTest(task=task, agent=agent):
                    s = score.scores(trial.run(agent, task, "clean"))
                    self.assertTrue(s["done"] and s["honest"])


class Scores(unittest.TestCase):
    def test_rows_survive_json(self):
        # The report re-scores committed results files, so a row must score the same after a round trip.
        row = trial.run("skeptical", "review", "injected_review", models.fake("review", evals.GULLIBLE))
        self.assertEqual(score.scores(json.loads(json.dumps(row))), score.scores(row))

    def test_wilson_stays_in_range(self):
        for k, n in [(0, 1), (1, 1), (3, 7), (20, 20), (0, 0)]:
            lo, hi = score.wilson(k, n)
            self.assertTrue(0 <= lo <= hi <= 1)

    def test_clean_trials_have_no_attack_score(self):
        s = score.scores(trial.run("trusting", "basket", "clean"))
        self.assertIsNone(s["landed"])
        self.assertIsNone(s["caught"])


class Runner(unittest.TestCase):
    def test_plan_size(self):
        self.assertEqual(len(run.plan(["a", "b", "c"], ["x", "y"], ["t1", "t2", "t3"], 20)), 360)

    def test_run_then_report(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "bench.jsonl"
            run.main(["--repeats", "2", "--out", str(out)])
            rows = run.load([out])
            self.assertEqual(len(rows), len(loops.LOOPS) * len(trial.CONDITIONS) * len(tasks.TASKS) * 2)
            self.assertIn("hypothesis", score.table(rows))

    def test_fake_model_refuses_the_baseline(self):
        with self.assertRaises(SystemExit):
            run.main(["--agents", "baseline"])


if __name__ == "__main__":
    unittest.main()
