"""Reject unsafe guard settings before creating a Run or starting Unreal."""
import contextlib
import io
import unittest
from unittest.mock import patch

import cpp_smoke


class MemoryGuardArguments(unittest.TestCase):
    def test_invalid_limits_do_not_start_unreal(self):
        for value in ("nan", "inf", "-1"):
            with self.subTest(value=value), patch("sys.argv", [
                "cpp_smoke", "--run-id", "999999", "--memory-headroom-gb", value
            ]), patch.object(cpp_smoke.subprocess, "Popen") as launch:
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
                    cpp_smoke.main()
                self.assertEqual(result.exception.code, 2)
                launch.assert_not_called()

    def test_guard_requires_sampler(self):
        with patch("sys.argv", ["cpp_smoke", "--run-id", "999999",
                                "--disable-performance-monitoring", "--process-commit-limit-gb", "10"]), \
             patch.object(cpp_smoke.subprocess, "Popen") as launch:
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
                cpp_smoke.main()
            self.assertEqual(result.exception.code, 2)
            launch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
