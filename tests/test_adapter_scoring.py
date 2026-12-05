from __future__ import annotations

import os
import unittest
from pathlib import Path

from litmus.adapters.claude_plugin_eval import ClaudePluginEvalAdapter, SuiteError, eval_env, parse_result
from litmus.models import CaseRun, SuiteRun, Verdict
from litmus.scoring import MutantResult, classify, green_in_every, summarize, wilson

from .helpers import DEMO, FakeRunner, TempDir, make_plugin, result_doc, write_case

try:
    import yaml  # noqa: F401
    HAVE_YAML = True
except ImportError:
    HAVE_YAML = False


class TestLoadSuite(unittest.TestCase):
    def test_demo_suite_loads(self):
        a = ClaudePluginEvalAdapter()
        s = a.load_suite(DEMO)
        self.assertEqual(sorted(c.name for c in s.cases), ["ends-with-version", "no-todo-left", "tests-only-diff"])
        case = next(c for c in s.cases if c.name == "tests-only-diff")
        g = next(x for x in case.graders if x.name == "no-features-heading")
        self.assertEqual((g.type, g.config["match"], g.config["flags"]), ("regex", "not_contains", "m"))
        self.assertIn("release notes", case.prompt)
        self.assertEqual([p.relative_to(DEMO).as_posix() for p in a.subject_files(s)],
                         ["skills/changelog/SKILL.md"])

    @unittest.skipUnless(HAVE_YAML, "case.yaml with a graders list needs PyYAML")
    def test_case_yaml_and_manifest_eval_dir(self):
        with TempDir() as d:
            root = make_plugin(d / "p")
            (root / ".claude-plugin/plugin.json").write_text('{"name":"p","experimental":{"evals":"qa"}}')
            c = root / "qa" / "yaml-case"
            c.mkdir(parents=True)
            (c / "case.yaml").write_text(
                'schema_version: "1.1"\nname: yaml-case\nexecution:\n  prompt: hello\n  max_turns: 3\n'
                "graders:\n  - name: said-hi\n    type: regex\n    pattern: hi\n")
            write_case(root, "md-case", "p", {"g": "---\ntype: llm\n---\nPASS if x. FAIL if y.\n"}, eval_dir="qa")
            (root / "qa/results/2026/x").mkdir(parents=True)
            (root / "qa/results/2026/x/prompt.md").write_text("ignored")
            s = ClaudePluginEvalAdapter().load_suite(root)
            names = sorted(c.name for c in s.cases)
            self.assertEqual(names, ["md-case", "yaml-case"])
            yc = next(c for c in s.cases if c.name == "yaml-case")
            self.assertEqual((yc.prompt, yc.graders[0].config["pattern"]), ("hello", "hi"))
            judge = next(c for c in s.cases if c.name == "md-case").graders[0]
            self.assertIn("FAIL if y", judge.config["criteria"])

    def test_md_regex_grader_takes_its_pattern_from_the_body(self):
        # The .md layout puts a regex grader's pattern in the file body ("body: rubric or pattern"
        # in the plugin-evals docs). Read without it, the pattern is empty and vacuity reports a
        # grader that matches anything.
        from litmus.vacuity import analyze
        with TempDir() as d:
            root = make_plugin(d / "p")
            write_case(root, "c", "p", {
                "body": "---\ntype: regex\nflags: i\n---\n\ndecode_length\n",
                "absent": "---\ntype: regex\nmatch: not_contains\n---\nNOCOMMIT-J7Q4\n",
                "front": "---\ntype: regex\npattern: wins\n---\nignored body\n",
            })
            case = ClaudePluginEvalAdapter().load_suite(root).cases[0]
            pats = {gr.name: gr.config["pattern"] for gr in case.graders}
            self.assertEqual(pats, {"body": "decode_length", "absent": "NOCOMMIT-J7Q4", "front": "wins"})
            rep = analyze(ClaudePluginEvalAdapter().load_suite(root))
            self.assertFalse({gr["status"] for gr in rep["graders"]} & {"VACUOUS", "ALWAYS_FAILS"})

    def test_bad_suites_raise_readable_errors(self):
        with TempDir() as d:
            root = make_plugin(d / "p")
            with self.assertRaises(SuiteError):
                ClaudePluginEvalAdapter().load_suite(root)
            write_case(root, "c", "p", {"g": "---\nweight: 1\n---\n"})
            with self.assertRaisesRegex(SuiteError, "no type"):
                ClaudePluginEvalAdapter().load_suite(root)

    def test_command_uses_one_arm_and_passes_options(self):
        a = ClaudePluginEvalAdapter(runs=3, threshold=0.8, model="sonnet", judge_model="haiku",
                                    allow_tools=["Bash"], scaffold=True, case_glob="x*", eval_dir="qa",
                                    max_cost_usd=1.5)
        argv = a.command(DEMO, DEMO / "out.json")
        joined = " ".join(argv)
        for frag in ("plugin eval", "--ablation none", "--runs 3", "--threshold 0.8", "--trust-plugin",
                     "--no-publish", "--json", "--model sonnet", "--judge-model haiku", "--allow-tools Bash",
                     "--scaffold", "--case x*", "--eval-dir qa", "--max-cost-usd 1.50"):
            self.assertIn(frag, joined)


class TestEvalEnv(unittest.TestCase):
    def test_installed_plugin_bins_leave_path_and_the_copy_bin_goes_first(self):
        with TempDir() as tmp:
            home = tmp / "home"
            installed = home / ".claude" / "plugins" / "cache" / "m" / "cited" / "0.3.0" / "bin"
            installed.mkdir(parents=True)
            other = tmp / "elsewhere" / ".claude" / "plugins" / "x" / "bin"
            copy = make_plugin(tmp / "copy")
            (copy / "bin").mkdir()
            path = os.pathsep.join(["/usr/bin", str(installed), str(other), "/bin"])
            env = eval_env(copy, {"HOME": str(home), "PATH": path, "KEEP": "1"})
            self.assertEqual(env["PATH"].split(os.pathsep),
                             [str((copy / "bin").resolve()), "/usr/bin", "/bin"])
            self.assertEqual(env["KEEP"], "1")

    def test_config_dir_override_and_no_bin_dir(self):
        with TempDir() as tmp:
            plugins = tmp / "cfg" / "plugins" / "p" / "bin"
            plugins.mkdir(parents=True)
            env = eval_env(make_plugin(tmp / "copy"),
                           {"CLAUDE_CONFIG_DIR": str(tmp / "cfg"), "PATH": f"{plugins}{os.pathsep}/bin"})
            self.assertEqual(env["PATH"], "/bin")

    def test_every_run_gets_the_scrubbed_env(self):
        with TempDir() as tmp:
            root = make_plugin(tmp / "p")
            write_case(root, "c", "p", {"g": "---\ntype: regex\npattern: x\n---\n"})
            runner = FakeRunner(lambda w: result_doc({"c": 1.0}))
            a = ClaudePluginEvalAdapter(runner)
            leak = str(Path.home() / ".claude" / "plugins" / "cache" / "m" / "cited" / "0.3.0" / "bin")
            old = os.environ.get("PATH", "")
            os.environ["PATH"] = os.pathsep.join([leak, old])
            try:
                a.run(root, a.load_suite(root), tmp / "out", "baseline")
            finally:
                os.environ["PATH"] = old
            env = runner.envs[0]
            assert env is not None
            self.assertNotIn(leak, env["PATH"].split(os.pathsep))


class TestParseResult(unittest.TestCase):
    def test_exit_one_is_a_normal_run(self):
        r = parse_result(result_doc({"a": 0.5}), returncode=1)
        self.assertTrue(r.ok)
        self.assertEqual(r.cases["a"].score, 0.5)

    def test_partial_or_crash_is_untrusted(self):
        self.assertFalse(parse_result(result_doc({"a": 1.0}, partial=True)).ok)
        self.assertFalse(parse_result(result_doc({"a": 1.0}), returncode=2).ok)
        self.assertFalse(parse_result({"schemaVersion": 2}).ok)

    def test_infra_error_marks_case_but_graded_timeout_does_not(self):
        doc = result_doc({"a": 0.0, "b": 0.0}, errors={"a": "API rate limit exceeded", "b": "timed out after 300s"})
        doc["cases"][1]["arms"]["with"][0]["graders"] = [{"name": "g", "passed": False}]
        r = parse_result(doc)
        self.assertIsNotNone(r.cases["a"].error)
        self.assertIsNone(r.cases["b"].error)

    def test_errored_run_with_no_grader_results_is_untrusted_whatever_the_error_says(self):
        # The runner scores a run that ended on an API error 0 without grading it.
        base = parse_result(result_doc({"a": 1.0}))
        for text in ("API Error: Connection error.", "API Error: 400 prompt is too long", "timed out after 300s",
                     "API Error: 529 Overloaded"):
            r = parse_result(result_doc({"a": 0.0}, errors={"a": text}), returncode=1)
            self.assertIsNotNone(r.cases["a"].error, text)
            self.assertIs(classify(base, r, 1.0)[0], Verdict.INCONCLUSIVE, text)


def run(**scores) -> SuiteRun:  # type: ignore[no-untyped-def]
    return SuiteRun(ok=True, cases={k: CaseRun(v) for k, v in scores.items()})


class TestClassify(unittest.TestCase):
    def test_killed_only_when_a_baseline_green_case_drops(self):
        base = run(a=1.0, b=0.5)
        self.assertIs(classify(base, run(a=0.0, b=0.5), 1.0)[0], Verdict.KILLED)
        self.assertEqual(classify(base, run(a=0.0, b=0.5), 1.0)[1], ["a"])
        self.assertIs(classify(base, run(a=1.0, b=0.0), 1.0)[0], Verdict.SURVIVED)

    def test_inconclusive_never_counts_as_killed(self):
        base = run(a=1.0)
        self.assertIs(classify(base, SuiteRun(ok=False, error="partial"), 1.0)[0], Verdict.INCONCLUSIVE)
        errored = SuiteRun(ok=True, cases={"a": CaseRun(0.0, error="rate limit")})
        self.assertIs(classify(base, errored, 1.0)[0], Verdict.INCONCLUSIVE)
        self.assertIs(classify(base, run(), 1.0)[0], Verdict.INCONCLUSIVE)
        self.assertIs(classify(run(a=0.5), run(a=0.0), 1.0)[0], Verdict.INCONCLUSIVE)
        self.assertIs(classify(SuiteRun(ok=False, error="x"), run(a=0.0), 1.0)[0], Verdict.INCONCLUSIVE)

    def test_a_real_kill_beats_an_errored_case(self):
        base = run(a=1.0, b=1.0)
        mixed = SuiteRun(ok=True, cases={"a": CaseRun(0.0), "b": CaseRun(None, error="auth failed")})
        self.assertIs(classify(base, mixed, 1.0)[0], Verdict.KILLED)

    def test_majority_rule_needs_most_runs_red_and_mean_rule_needs_one(self):
        base = run(a=1.0)
        one_of_three = SuiteRun(ok=True, cases={"a": CaseRun(2 / 3, run_scores=[1.0, 0.0, 1.0])})
        two_of_three = SuiteRun(ok=True, cases={"a": CaseRun(1 / 3, run_scores=[0.0, 0.0, 1.0])})
        self.assertIs(classify(base, one_of_three, 1.0)[0], Verdict.KILLED)  # today's rule, still the default
        self.assertIs(classify(base, one_of_three, 1.0, majority=True)[0], Verdict.SURVIVED)
        self.assertIs(classify(base, two_of_three, 1.0, majority=True)[0], Verdict.KILLED)
        self.assertIs(classify(base, run(a=0.0), 1.0, majority=True)[0], Verdict.KILLED)  # no per-run scores: mean

    def test_green_in_every_baseline_repeat(self):
        self.assertEqual(green_in_every([run(a=1.0, b=1.0), run(a=1.0, b=0.0)], 1.0), ["a"])
        self.assertIs(classify(run(a=1.0, b=1.0), run(a=1.0, b=0.0), 1.0, ["a"])[0], Verdict.SURVIVED)

    def test_wilson_interval(self):
        lo, hi = wilson(5, 14)
        self.assertAlmostEqual(lo, 0.163, places=3)
        self.assertAlmostEqual(hi, 0.612, places=3)
        self.assertIsNone(wilson(0, 0))
        self.assertEqual(summarize([MutantResult("1", "a", "f", "", Verdict.KILLED)])["mutation_score_ci95"][1], 1.0)

    def test_parse_result_keeps_per_run_scores(self):
        doc = result_doc({"a": 0.5})
        doc["cases"][0]["arms"]["with"] = [{"score": 1.0, "error": None, "graders": []},
                                           {"score": 0.0, "error": None, "graders": []}]
        self.assertEqual(parse_result(doc).cases["a"].run_scores, [1.0, 0.0])

    def test_score_counts_inconclusive_in_the_denominator(self):
        rs = [MutantResult("1", "a", "f", "", Verdict.KILLED), MutantResult("2", "a", "f", "", Verdict.SURVIVED),
              MutantResult("3", "b", "f", "", Verdict.INCONCLUSIVE), MutantResult("4", "b", "f", "", None)]
        s = summarize(rs)
        self.assertAlmostEqual(s["mutation_score"], 1 / 3)
        self.assertAlmostEqual(s["decided_score"], 1 / 2)
        self.assertEqual((s["not_run"], s["total_run"]), (1, 3))
        self.assertEqual(s["by_operator"]["b"]["INCONCLUSIVE"], 1)
        self.assertIsNone(summarize([])["mutation_score"])


if __name__ == "__main__":
    unittest.main()
