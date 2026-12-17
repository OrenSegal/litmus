"""The promptfoo `claude -p` provider is the one path that spends money inside a promptfoo run.
These tests replace subprocess.run, so no `claude` binary is called."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from litmus.adapters import promptfoo_claude_provider as prov


def _done(doc, code=0, err=""):
    return SimpleNamespace(stdout=doc if isinstance(doc, str) else json.dumps(doc), stderr=err, returncode=code)


def _call(runs, prompt="hi", options=None, env=None):
    with mock.patch.object(prov.subprocess, "run", side_effect=runs) as run, \
            mock.patch.object(prov.time, "sleep"), mock.patch.dict(os.environ, env or {}):
        return prov.call_api(prompt, options), run


class TestClaudeProvider(unittest.TestCase):
    def test_success_runs_with_no_tools_and_logs_cost(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = os.path.join(d, "cost.jsonl")
            out, run = _call([_done({"result": "ok", "total_cost_usd": 0.02})], options={"config": {"model": "sonnet"}},
                             env={"LITMUS_COST_LEDGER": ledger})
            self.assertEqual(out, {"output": "ok", "cost": 0.02})
            argv = run.call_args.args[0]
            self.assertEqual(argv[argv.index("--model") + 1], "sonnet")
            self.assertEqual(argv[argv.index("--tools") + 1], "")  # no tools, so the model sees the prompt only
            with open(ledger, encoding="utf-8") as fh:
                self.assertEqual(json.loads(fh.read()), {"cost_usd": 0.02, "model": "sonnet"})

    def test_retries_on_bad_json_then_succeeds(self):
        out, run = _call([_done("not json", code=1, err="boom"), _done({"result": "ok"})])
        self.assertEqual(out["output"], "ok")
        self.assertEqual(run.call_count, 2)

    def test_error_result_is_retried_and_reported(self):
        out, run = _call([_done({"is_error": True, "result": "rate limited"})] * 3)
        self.assertIn("rate limited", out["error"])
        self.assertEqual(run.call_count, 3)

    def test_timeout_is_reported_after_three_tries(self):
        out, run = _call([subprocess.TimeoutExpired("claude", 1)] * 3)
        self.assertEqual(out, {"error": "claude -p timed out"})
        self.assertEqual(run.call_count, 3)


if __name__ == "__main__":
    unittest.main()
