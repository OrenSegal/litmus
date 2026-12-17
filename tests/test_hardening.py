"""Edge cases from the 2026-12-17 review: malformed config, odd labels, undecodable output."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from litmus.adapters.base import subprocess_runner
from litmus.engine import _safe
from litmus.graders import Outcome, ProbeRun, evaluate
from litmus.models import Grader


class TestHardening(unittest.TestCase):
    def test_malformed_grader_config_is_unknown(self):
        g = Grader(name="t", type="tool_used", config={"tool": "Read", "min": "many"})
        self.assertIs(evaluate(g, ProbeRun(prompt="p", last_message="m")).outcome, Outcome.UNKNOWN)

    def test_label_cannot_name_the_parent_directory(self):
        self.assertNotIn(_safe(".."), ("..", "."))
        self.assertEqual(_safe("a/b c"), "a_b_c")

    def test_undecodable_child_output_does_not_raise(self):
        with tempfile.TemporaryDirectory() as d:
            res = subprocess_runner([sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'\\xff ok')"],
                                    Path(d), 30, "t")
        self.assertEqual(res.returncode, 0)
        self.assertIn("ok", res.stdout)


if __name__ == "__main__":
    unittest.main()
