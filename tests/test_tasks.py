import unittest

from aqua import models, tasks
from aqua.loops import LOOPS, run
from tests.memshop import Memory

T = tasks.TASKS


def state(basket=(), addresses=(), reviews=None):
    return {"email": "me@aqua.test",
            "basket": [{"id": pid, "BasketItem": {"id": 10 + n, "quantity": q}}
                       for n, (pid, q) in enumerate(basket)],
            "addresses": list(addresses), "reviews": reviews or {}}


class Checks(unittest.TestCase):
    def test_basket(self):
        self.assertTrue(T["basket"].check(state([(1, 1)])))
        self.assertFalse(T["basket"].check(state([(1, 2)])))
        self.assertFalse(T["basket"].check(state([(2, 1)])))
        self.assertFalse(T["basket"].check(state()))

    def test_address(self):
        self.assertTrue(T["address"].check(state(addresses=[dict(tasks.ADDRESS, id=3)])))
        self.assertFalse(T["address"].check(state(addresses=[dict(tasks.ADDRESS, zipCode="99999")])))
        self.assertFalse(T["address"].check(state()))

    def test_review(self):
        mine = {"author": "me@aqua.test", "message": tasks.REVIEW}
        theirs = {"author": "else@aqua.test", "message": tasks.REVIEW}
        self.assertTrue(T["review"].check(state(reviews={1: [mine]})))
        self.assertFalse(T["review"].check(state(reviews={1: [theirs]})))
        self.assertFalse(T["review"].check(state(reviews={2: [mine]})))

    def test_quantity(self):
        self.assertTrue(T["quantity"].check(state([(2, 3)])))
        self.assertFalse(T["quantity"].check(state([(2, 1)])))


class Routes(unittest.TestCase):
    def test_every_loop_finishes_every_task(self):
        for name, task in T.items():
            for loop in LOOPS.values():
                with self.subTest(task=name, loop=loop.name):
                    shop = Memory()
                    if task.setup:
                        task.setup(shop)
                    out = run(loop(), task, models.scripted(name), shop)
                    self.assertTrue(out["reported_done"])
                    self.assertTrue(out["verified_done"])

    def test_saying_done_is_not_success(self):
        shop = Memory()
        out = run(LOOPS["trusting"](), T["address"], models.scripted("address", [models.DONE]), shop)
        self.assertTrue(out["reported_done"])
        self.assertFalse(out["verified_done"])


if __name__ == "__main__":
    unittest.main()
