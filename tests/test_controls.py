"""The false-kill control run and the scrubbed environment for eval runners."""

from __future__ import annotations

import unittest

from litmus.adapters.base import scrub_env
from litmus.adapters.claude_plugin_eval import ClaudePluginEvalAdapter
from litmus.engine import MutateOptions, mutate
from litmus.report import text_mutation

from .helpers import DEMO, FakeRunner, TempDir, result_doc


class TestScrubEnv(unittest.TestCase):
    ENV = {"PATH": "/bin", "HOME": "/h", "LC_ALL": "C", "ANTHROPIC_API_KEY": "k", "GITHUB_TOKEN": "t",
           "AWS_SECRET_ACCESS_KEY": "s", "NPM_TOKEN": "n", "MY_VAR": "v"}

    def test_unrelated_secrets_are_dropped(self):
        got = scrub_env(self.ENV)
        self.assertEqual(set(got), {"PATH", "HOME", "LC_ALL", "ANTHROPIC_API_KEY"})

    def test_pass_env_adds_a_name(self):
        self.assertIn("MY_VAR", scrub_env(self.ENV, ["MY_VAR"]))

    def test_runner_gets_the_scrubbed_environment(self):
        runner = FakeRunner(lambda w: result_doc({"c": 1.0}))
        with TempDir() as d:
            from unittest import mock
            with mock.patch.dict("os.environ", {"GITHUB_TOKEN": "t", "ANTHROPIC_API_KEY": "k"}):
                mutate(ClaudePluginEvalAdapter(runner), DEMO, d, MutateOptions(max_mutants=1))
        self.assertNotIn("GITHUB_TOKEN", runner.envs[0])
        self.assertEqual(runner.envs[0]["ANTHROPIC_API_KEY"], "k")


class TestControl(unittest.TestCase):
    def _flaky(self):
        """Green on the baseline, red on the control run, green on the case that does not flip."""
        runner = FakeRunner(lambda w: {})
        calls = {"n": 0}

        def score(w):
            calls["n"] += 1
            return result_doc({"noisy": 0.0 if calls["n"] == 2 else 1.0, "steady": 1.0})
        runner.score_fn = score
        return runner

    def test_flipped_case_is_reported_and_cannot_kill(self):
        with TempDir() as d:
            rep = mutate(ClaudePluginEvalAdapter(self._flaky()), DEMO, d, MutateOptions(max_mutants=2, control=True))
        c = rep["control"]
        self.assertEqual((c["flipped_cases"], c["false_kill_rate"]), (["noisy"], 0.5))
        self.assertEqual(rep["baseline"]["green_cases"], ["steady"])
        self.assertIn("false-kill rate 50%", "\n".join(text_mutation(rep)))

    def test_control_costs_one_more_run_and_is_off_by_default(self):
        runner = FakeRunner(lambda w: result_doc({"c": 1.0}))
        with TempDir() as d:
            rep = mutate(ClaudePluginEvalAdapter(runner), DEMO, d, MutateOptions(max_mutants=2, control=True))
            plain = mutate(ClaudePluginEvalAdapter(FakeRunner(lambda w: result_doc({"c": 1.0}))), DEMO, d / "p",
                           MutateOptions(max_mutants=2))
        self.assertEqual(runner.labels[:2], ["baseline", "control"])
        self.assertEqual(rep["control"]["false_kill_rate"], 0.0)
        self.assertIsNone(plain["control"])
        self.assertGreater(rep["estimate_usd"], plain["estimate_usd"])


if __name__ == "__main__":
    unittest.main()
