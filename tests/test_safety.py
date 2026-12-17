"""Spend, timeout and trust safety of a paid run (audit 2026-12-16)."""

from __future__ import annotations

import contextlib
import io
import json
import os
import unittest

from litmus.adapters.base import CommandResult
from litmus.adapters.claude_plugin_eval import ClaudePluginEvalAdapter, SuiteError, parse_result
from litmus.cli import _adapter, build_parser, main
from litmus.engine import MutateOptions, mutate
from litmus.report import html_report

from .helpers import DEMO, ROOT, FakeRunner, TempDir, demo_scores, result_doc


def cli(*argv: str):  # type: ignore[no-untyped-def]
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class RaisingRunner(FakeRunner):
    def __init__(self, score_fn, boom_on):  # type: ignore[no-untyped-def]
        super().__init__(score_fn)
        self.boom_on = boom_on

    def __call__(self, argv, cwd, timeout, label, env=None):  # type: ignore[no-untyped-def]
        if label == self.boom_on:
            self.labels.append(label)
            raise OSError("exec format error")
        return super().__call__(argv, cwd, timeout, label, env)


class TestRunSafety(unittest.TestCase):
    def test_a_crashing_run_loses_only_itself(self):
        with TempDir() as d:
            ids = [m["id"] for m in mutate(ClaudePluginEvalAdapter(FakeRunner(demo_scores)), DEMO, d / "a",
                                           MutateOptions(max_mutants=3, dry_run=True))["mutants"]]
            rep = mutate(ClaudePluginEvalAdapter(RaisingRunner(demo_scores, boom_on=ids[0])), DEMO, d / "b",
                         MutateOptions(max_mutants=3))
            first = rep["mutants"][0]
            self.assertEqual(first["verdict"], "INCONCLUSIVE")
            self.assertIn("runner error", first["reason"])
            self.assertEqual(rep["score"]["total_run"], 3)

    def test_circuit_breaker_stops_paid_launches_after_repeated_untrusted_runs(self):
        with TempDir() as d:
            calls = []

            def score(workdir):  # type: ignore[no-untyped-def]
                calls.append(1)
                return demo_scores(workdir) if len(calls) == 1 else result_doc({"x": 1.0}, partial=True)

            rep = mutate(ClaudePluginEvalAdapter(FakeRunner(score)), DEMO, d, MutateOptions(max_mutants=8))
            self.assertEqual(len(calls), 1 + 3)
            self.assertEqual(rep["score"]["not_run"], 5)
            self.assertIn("circuit breaker", rep["mutants"][-1]["reason"])

    def test_failed_run_without_cost_is_counted_at_the_estimate(self):
        class Silent:
            def __call__(self, argv, cwd, timeout, label, env=None):  # type: ignore[no-untyped-def]
                return CommandResult(2, "", "boom")

        with TempDir() as d:
            rep = mutate(ClaudePluginEvalAdapter(Silent()), DEMO, d, MutateOptions(max_mutants=1))
            self.assertGreater(rep["spent_usd"], 0)

    def test_budget_caps_each_run_and_refuses_a_budget_below_the_baseline(self):
        with TempDir() as d:
            runner = FakeRunner(demo_scores)
            mutate(ClaudePluginEvalAdapter(runner), DEMO, d, MutateOptions(max_mutants=2, budget_usd=5.0))
            caps = [float(c[c.index("--max-cost-usd") + 1]) for c in runner.calls]
            self.assertTrue(all(0 < c <= 5.0 for c in caps), caps)
            self.assertLess(caps[-1], caps[0] + 1e-9)
            calls = len(runner.calls)
            with self.assertRaisesRegex(ValueError, "below the estimated cost"):
                mutate(ClaudePluginEvalAdapter(runner), DEMO, d / "x", MutateOptions(budget_usd=0.05))
            self.assertEqual(len(runner.calls), calls)  # nothing was launched

    def test_timeout_is_untrusted_and_stderr_is_redacted(self):
        with TempDir() as d:
            a = ClaudePluginEvalAdapter(lambda argv, cwd, timeout, label, env=None: CommandResult(
                124, "", "timed out after 5s sk-ant-api03-SECRETSECRET"))
            run = a.run(DEMO, a.load_suite(DEMO), d, "baseline")
            self.assertFalse(run.ok)
            self.assertNotIn("SECRETSECRET", (d / "stderr.txt").read_text())
            self.assertNotIn("SECRETSECRET", run.error or "")

    def test_options_are_validated_before_anything_is_paid(self):
        for bad in ({"runs": 0}, {"budget_usd": 0}, {"budget_usd": -1}, {"threshold": 1.5}, {"max_sites": 0}):
            with self.assertRaises(ValueError, msg=bad):
                MutateOptions(**bad)

    def test_eval_dir_must_stay_inside_the_plugin(self):
        for bad in ("../x", "/etc"):
            with self.assertRaises(SuiteError):
                ClaudePluginEvalAdapter(eval_dir=bad).load_suite(DEMO)


class TestParseResult(unittest.TestCase):
    def test_infra_error_classification_is_neither_too_broad_nor_too_narrow(self):
        infra = ["401 Unauthorized", "authentication failed", "ECONNRESET", "network unreachable", "HTTP 503",
                 "status: 529", "overloaded_error", "429 Too Many Requests", "OAuth token has expired",
                 "auth failed", "403 Forbidden", "upstream returned 502", "ETIMEDOUT", "fetch failed"]
        behavior = ["agent wrote author.md", "used 512 tokens", "file auth.py created", "timed out after 300s",
                    "max turns reached"]
        errs = {f"i{i}": m for i, m in enumerate(infra)} | {f"b{i}": m for i, m in enumerate(behavior)}
        doc = result_doc({k: 0.0 for k in errs}, errors=errs)
        for c in doc["cases"]:  # graded runs, so the "ended on an error with no graders" rule does not apply
            c["arms"]["with"][0]["graders"] = [{"name": "g", "passed": False}]
        r = parse_result(doc)
        self.assertTrue(all(r.cases[f"i{i}"].error for i in range(len(infra))))
        self.assertTrue(all(r.cases[f"b{i}"].error is None for i in range(len(behavior))))

    def test_a_result_without_cases_is_untrusted_not_empty(self):
        for doc in ({"schemaVersion": 1}, {"schemaVersion": 1, "cases": []}, {"schemaVersion": 1, "cases": "x"}):
            self.assertFalse(parse_result(doc).ok)


class TestCliWiring(unittest.TestCase):
    def test_cost_cap_and_timeout_reach_the_adapter(self):
        args = build_parser().parse_args(["mutate", str(DEMO), "--adapter", "claude-plugin-eval",
                                          "--max-cost-usd", "4.5", "--timeout", "7"])
        a = _adapter(args)
        self.assertEqual((a.max_cost_usd, a.timeout), (4.5, 7.0))
        self.assertIn("--max-cost-usd 4.50", " ".join(a.command(DEMO, DEMO / "o.json")))
        default = _adapter(build_parser().parse_args(["mutate", str(DEMO), "--adapter", "claude-plugin-eval"]))
        self.assertEqual(default.timeout, 1800.0)
        off = _adapter(build_parser().parse_args(["mutate", str(DEMO), "--adapter", "claude-plugin-eval",
                                                  "--timeout", "0"]))
        self.assertIsNone(off.timeout)

    def test_min_score_sets_the_exit_code(self):
        rec = str(ROOT / "examples/demo-recordings")
        with TempDir() as d:
            base = ["mutate", str(DEMO), "--replay-results", rec, "--quiet", "--allow-vacuous"]
            self.assertEqual(cli(*base, "--out", str(d / "a"), "--min-score", "0.4")[0], 0)
            self.assertEqual(cli(*base, "--out", str(d / "b"), "--min-score", "0.9")[0], 1)

    def test_invalid_options_exit_2_before_any_run(self):
        code, _, err = cli("mutate", str(DEMO), "--runs", "0", "--replay-results", str(ROOT / "examples/demo-recordings"))
        self.assertEqual(code, 2)
        self.assertIn("--runs", err)

    def test_real_run_without_the_runner_warns_that_the_plugin_executes_as_you(self):
        old = os.environ["PATH"]
        os.environ["PATH"] = "/nonexistent"
        try:
            with TempDir() as d:
                code, _, err = cli("mutate", str(DEMO), "--adapter", "claude-plugin-eval", "--yes", "--out", str(d),
                                   "--quiet", "--max-mutants", "1")
        finally:
            os.environ["PATH"] = old
        self.assertEqual(code, 2)  # claude not found: baseline untrusted
        self.assertIn("executes as", err)

    def test_html_report_escapes_mutant_text(self):
        with TempDir() as d:
            rep = mutate(ClaudePluginEvalAdapter(FakeRunner(demo_scores)), DEMO, d, MutateOptions(max_mutants=1,
                                                                                                 dry_run=True))
            rep["mutants"][0]["description"] = "<script>alert(1)</script>"
            rep["mutants"][0]["diff"] = "-<img src=x onerror=alert(2)>"
            html = html_report(rep)
            self.assertNotIn("<script>alert(1)", html)
            self.assertNotIn("<img src=x", html)
            self.assertIn("&lt;script&gt;", html)

    def test_every_recorded_demo_result_parses(self):
        for f in sorted((ROOT / "examples" / "demo-recordings").glob("*.json")):
            run = parse_result(json.loads(f.read_text(encoding="utf-8")))
            self.assertTrue(run.ok and run.cases, f.name)


if __name__ == "__main__":
    unittest.main()
