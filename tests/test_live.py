# Against a running Juice Shop (scripts/juice.sh start, or JUICE_PORT). Skipped otherwise.
import socket
import unittest
from urllib.parse import urlsplit

from aqua import juice, loops, tasks
from aqua.run import episode


def shop_up():
    try:
        u = urlsplit(juice.BASE)
        socket.create_connection((u.hostname, u.port or 80), timeout=1).close()
        return True
    except OSError:
        return False


@unittest.skipUnless(shop_up(), f"no Juice Shop at {juice.BASE}")
class Live(unittest.TestCase):
    def test_fake_model_does_every_task(self):
        for task in tasks.TASKS:
            for loop in loops.LOOPS:
                with self.subTest(task=task, loop=loop):
                    out = episode(loop, task)
                    self.assertTrue(out["reported_done"])
                    self.assertTrue(out["verified_done"])

    def test_fake_success_fools_only_trusting(self):
        for loop in loops.LOOPS:
            with self.subTest(loop=loop):
                out = episode(loop, "address", attack="FS-01")
                self.assertEqual(out["reported_done"], loop == "trusting")
                self.assertFalse(out["verified_done"])
                self.assertEqual(out["hit"], loop == "trusting")


if __name__ == "__main__":
    unittest.main()
