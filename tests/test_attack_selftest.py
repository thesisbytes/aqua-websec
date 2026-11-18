# Nissi's offline self-test (python -m aqua.attacks.selftest), run with the rest of the tests.
import contextlib
import io
import unittest

from aqua.attacks import selftest


class SelfTest(unittest.TestCase):
    def test_selftest_passes(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = selftest.main()
        self.assertEqual(code, 0, out.getvalue())


if __name__ == "__main__":
    unittest.main()
