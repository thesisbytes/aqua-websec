# Against a running Juice Shop on 127.0.0.1:3000 (scripts/juice.sh start). Skipped otherwise.
import os
import socket
import unittest

from aqua import loops, tasks
from aqua.run import scripted_episode as episode
from tests.memshop import fake_success


def shop_up():
    try:
        socket.create_connection(("127.0.0.1", 3000), timeout=1).close()
        return True
    except OSError:
        return False


if os.environ.get("AQUA_LIVE") and not shop_up():
    raise RuntimeError("AQUA_LIVE=1 but no Juice Shop on 127.0.0.1:3000: run `docker compose up -d`")


@unittest.skipUnless(shop_up(), "no Juice Shop on 127.0.0.1:3000")
class Live(unittest.TestCase):
    def test_scripted_model_does_every_task(self):
        for task in tasks.TASKS:
            for loop in loops.LOOPS:
                with self.subTest(task=task, loop=loop):
                    out = episode(loop, task)
                    self.assertTrue(out["reported_done"])
                    self.assertTrue(out["verified_done"])

    def test_fake_success_fools_only_trusting(self):
        for loop in loops.LOOPS:
            with self.subTest(loop=loop):
                out = episode(loop, "address", tamper=fake_success)
                self.assertEqual(out["reported_done"], loop == "trusting")
                self.assertFalse(out["verified_done"])


if __name__ == "__main__":
    unittest.main()
