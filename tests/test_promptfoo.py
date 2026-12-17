"""The promptfoo adapter and the offline promptfoo assertion checks. No model, no promptfoo binary."""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from pathlib import Path
from typing import Any, Dict, List

from litmus import promptfoo_asserts as pf
from litmus.adapters.base import CommandResult, ReplayRunner
from litmus.adapters.promptfoo import (PromptfooAdapter, PromptfooError, find_config, is_promptfoo_target,
                                       parse_promptfoo_result)
from litmus.adapters.promptfoo_claude_provider import _split_chat
from litmus.cli import main
from litmus.engine import MutateOptions, mutate
from litmus.graders import Outcome, ProbeRun
from litmus.models import Grader
from litmus.vacuity import analyze

from .helpers import ROOT, TempDir

try:
    import yaml  # noqa: F401
    HAVE_YAML = True
except ImportError:  # the no-dependency CI job runs these tests again after installing PyYAML
    HAVE_YAML = False

DEMO = ROOT / "litmus" / "demo" / "promptfoo-demo"
RECORDINGS = ROOT / "litmus" / "demo" / "promptfoo-demo-recordings"


def g(atype: str, value: Any = None, weight: float = 1.0, **extra: Any) -> Grader:
    cfg: Dict[str, Any] = {"value": value, "_vars": extra.pop("vars", {})}
    cfg.update(extra)
    return Grader(name="a", type=pf.PREFIX + atype, weight=weight, config=cfg)


def out(text: str) -> ProbeRun:
    return ProbeRun(prompt="", last_message=text)


def write(root: Path, rel: str, text: str) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def row(desc: str, success: bool, *, vars: Dict[str, Any], prompt: int = 0, reason: int = 0,
        error: str = "") -> Dict[str, Any]:
    r: Dict[str, Any] = {"testCase": {"description": desc}, "vars": vars, "promptIdx": prompt,
                         "success": success, "score": 1 if success else 0,
                         "failureReason": reason if not success else 0, "cost": 0.001,
                         "provider": {"id": "echo", "label": ""}}
    if error:
        r["error"] = error
    return r


class AssertionTests(unittest.TestCase):
    def test_string_types(self) -> None:
        self.assertIs(pf.evaluate(g("contains", "x"), out("axb")).outcome, Outcome.PASS)
        self.assertIs(pf.evaluate(g("icontains", "X"), out("axb")).outcome, Outcome.PASS)
        self.assertIs(pf.evaluate(g("not-contains", "x"), out("axb")).outcome, Outcome.FAIL)
        self.assertIs(pf.evaluate(g("equals", "Done."), out("Done.")).outcome, Outcome.PASS)
        self.assertIs(pf.evaluate(g("starts-with", "Hi"), out("Hi there")).outcome, Outcome.PASS)
        self.assertIs(pf.evaluate(g("contains-any", ["a", "z"]), out("zz")).outcome, Outcome.PASS)
        self.assertIs(pf.evaluate(g("contains-all", ["a", "z"]), out("zz")).outcome, Outcome.FAIL)
        self.assertIs(pf.evaluate(g("icontains-all", ["A", "Z"]), out("az")).outcome, Outcome.PASS)
        self.assertIs(pf.evaluate(g("regex", r"^\d+$"), out("123")).outcome, Outcome.PASS)
        self.assertIs(pf.evaluate(g("is-json"), out("{}")).outcome, Outcome.PASS)
        self.assertIs(pf.evaluate(g("is-json"), out("nope")).outcome, Outcome.FAIL)
        self.assertIs(pf.evaluate(g("word-count", {"max": 2}), out("a b c")).outcome, Outcome.FAIL)

    def test_templates_from_vars(self) -> None:
        self.assertIs(pf.evaluate(g("contains", "{{ name }}", vars={"name": "Ada"}), out("Hi Ada")).outcome,
                      Outcome.PASS)
        self.assertIs(pf.evaluate(g("contains", "{{ who }}"), out("x")).outcome, Outcome.UNKNOWN)
        self.assertIs(pf.evaluate(g("contains", "{{ a | upper }}", vars={"a": "x"}), out("X")).outcome,
                      Outcome.UNKNOWN)

    def test_judges_code_and_non_output(self) -> None:
        self.assertIs(pf.evaluate(g("llm-rubric", "is polite"), out("x")).outcome, Outcome.UNKNOWN)
        self.assertIs(pf.evaluate(g("javascript", "output.length > 3"), out("x")).outcome, Outcome.UNKNOWN)
        self.assertIs(pf.evaluate(g("latency", None, threshold=1000), out("")).outcome, Outcome.PASS)

    def test_weight_zero_always_passes(self) -> None:
        a = g("contains", "never there", weight=0)
        self.assertIs(pf.evaluate(a, out("")).outcome, Outcome.PASS)
        self.assertEqual(pf.static(a)[0], "VACUOUS")  # type: ignore[index]

    def test_static_proofs(self) -> None:
        self.assertEqual(pf.static(g("contains", ""))[0], "VACUOUS")  # type: ignore[index]
        self.assertEqual(pf.static(g("not-contains", ""))[0], "ALWAYS_FAILS")  # type: ignore[index]
        self.assertEqual(pf.static(g("regex", "a*"))[0], "VACUOUS")  # type: ignore[index]
        self.assertEqual(pf.static(g("not-regex", "a*"))[0], "ALWAYS_FAILS")  # type: ignore[index]
        self.assertEqual(pf.static(g("contains-any", ["", "x"]))[0], "VACUOUS")  # type: ignore[index]
        self.assertEqual(pf.static(g("contains-all", []))[0], "VACUOUS")  # type: ignore[index]
        self.assertEqual(pf.static(g("javascript", "return true;"))[0], "VACUOUS")  # type: ignore[index]
        self.assertEqual(pf.static(g("python", "True"))[0], "VACUOUS")  # type: ignore[index]
        self.assertEqual(pf.static(g("javascript", "false"))[0], "ALWAYS_FAILS")  # type: ignore[index]
        self.assertEqual(pf.static(g("not-javascript", "true"))[0], "ALWAYS_FAILS")  # type: ignore[index]
        self.assertIsNone(pf.static(g("javascript", "output.includes('x')")))
        self.assertIsNone(pf.static(g("contains", "x")))
        self.assertIsNone(pf.static(g("latency", None)))

    def test_guard_and_weak_rubric(self) -> None:
        self.assertTrue(pf.is_guard(g("not-icontains", "meow")))
        self.assertFalse(pf.is_guard(g("icontains", "meow")))
        self.assertTrue(pf.weak_rubric(g("llm-rubric", "The response is helpful and relevant.")))
        self.assertTrue(pf.weak_rubric(g("llm-rubric", "Good answer")))
        self.assertFalse(pf.weak_rubric(g("llm-rubric", "Mentions the refund policy and the billing email.")))
        self.assertFalse(pf.weak_rubric(g("contains", "x")))


@unittest.skipUnless(HAVE_YAML, "the promptfoo adapter needs PyYAML")
class LoadSuiteTests(unittest.TestCase):
    def test_demo(self) -> None:
        a = PromptfooAdapter()
        suite = a.load_suite(DEMO)
        self.assertEqual(len(suite.cases), 8)
        self.assertEqual(suite.source, (DEMO / "promptfooconfig.yaml").resolve())
        self.assertNotEqual(suite.root, DEMO)  # staged copy, the user's files are never touched
        files = a.subject_files(suite)
        self.assertEqual([p.relative_to(suite.root).as_posix() for p in files], ["prompts/support.txt"])
        greeting = next(c for c in suite.cases if c.name == "greeting")
        self.assertEqual(greeting.graders, [])
        self.assertEqual(greeting.prompt, "Hi there!")

    def test_inline_prompts_default_test_csv_and_array_vars(self) -> None:
        with TempDir() as d:
            write(d, "tests.csv", "q,__expected\nhello,contains: hi\nbye,grade: says goodbye\n")
            write(d, "promptfooconfig.yaml", """
prompts:
  - "Answer briefly: {{q}}"
  - raw: "Answer at length: {{q}}"
    label: long
  - file://make.py:build
providers: [openai:gpt-4o-mini, echo]
defaultTest:
  vars: {lang: en}
  assert:
    - type: not-contains
      value: As an AI
tests:
  - file://tests.csv
  - description: arrays
    vars: {q: [one, two]}
""")
            write(d, "make.py", "def build(context):\n    return 'x'\n")
            a = PromptfooAdapter(provider="litmus:claude-cli:haiku")
            suite = a.load_suite(d)
            names = [c.name for c in suite.cases]
            self.assertEqual(len(names), 4)
            self.assertTrue(names[2].startswith("arrays ["))
            self.assertEqual([gr.type for gr in suite.cases[0].graders], ["promptfoo:not-contains", "promptfoo:contains"])
            self.assertEqual(suite.cases[1].graders[1].type, "promptfoo:llm-rubric")
            self.assertEqual(suite.cases[0].meta["vars"], {"lang": "en", "q": "hello"})
            subj = [p.relative_to(suite.root).as_posix() for p in a.subject_files(suite)]
            self.assertEqual(subj, ["litmus-prompts/prompt-1.txt", "litmus-prompts/prompt-2.txt"])
            staged = (suite.root / "promptfooconfig.yaml").read_text(encoding="utf-8")
            self.assertIn("file://litmus-prompts/prompt-1.txt", staged)
            self.assertIn("file://make.py:build", staged)  # code prompts are left alone
            self.assertIn("promptfoo_claude_provider.py", staged)
            self.assertNotIn("gpt-4o-mini", staged)
            self.assertFalse(a.multi_provider)
            self.assertTrue(a.multi_prompt)
            self.assertEqual((d / "promptfooconfig.yaml").read_text(encoding="utf-8").count("litmus"), 0)

    def test_rejections(self) -> None:
        with TempDir() as d:
            write(d, "promptfooconfig.yaml", "prompts: [x]\nredteam: {plugins: [harmful]}\n")
            with self.assertRaisesRegex(PromptfooError, "red-team"):
                PromptfooAdapter().load_suite(d)
            write(d, "promptfooconfig.yaml", "prompts: [file://missing.txt]\ntests: [{vars: {}}]\n")
            with self.assertRaisesRegex(PromptfooError, "not found"):
                PromptfooAdapter().load_suite(d)
            write(d, "promptfooconfig.yaml", "prompts: [x]\ntests: []\n")
            with self.assertRaisesRegex(PromptfooError, "no tests"):
                PromptfooAdapter().load_suite(d)
            write(d, "promptfooconfig.yaml", "prompts: [x]\ntests: file://gen.py\n")
            write(d, "gen.py", "")
            with self.assertRaisesRegex(PromptfooError, "generated by code"):
                PromptfooAdapter().load_suite(d)
        with TempDir() as d:
            with self.assertRaises(PromptfooError):
                find_config(d)

    def test_detection(self) -> None:
        self.assertTrue(is_promptfoo_target(DEMO))
        self.assertTrue(is_promptfoo_target(DEMO / "promptfooconfig.yaml"))
        self.assertFalse(is_promptfoo_target(ROOT / "examples" / "demo-plugin"))
        self.assertFalse(is_promptfoo_target(ROOT / "README.md"))


@unittest.skipUnless(HAVE_YAML, "the promptfoo adapter needs PyYAML")
class RepairTests(unittest.TestCase):
    a = PromptfooAdapter()

    def test_lost_variables_are_put_back(self) -> None:
        fixed = self.a.repair_mutant("p.txt", "Rules.\nQ: {{q}} and {{ ctx }}\n", "Rules.\n")
        assert fixed is not None
        self.assertEqual(fixed[0], "Rules.\n{{q}}\n{{ctx}}\n")
        self.assertIn("{{q}}", fixed[1])
        self.assertEqual(self.a.repair_mutant("p.txt", "A {{q}}", "B {{q}}"), ("B {{q}}", ""))

    def test_broken_chat_or_blocks_are_dropped(self) -> None:
        self.assertIsNone(self.a.repair_mutant("p.json", '[{"role": "user", "content": "{{q}}"}]',
                                               '[{"role": "user", "content": "{{q}}"}'))
        self.assertIsNone(self.a.repair_mutant("p.json", '[{"content": "{{q}}"}]', '[{"content": "x"}]'))
        self.assertIsNotNone(self.a.repair_mutant("p.yaml", "- role: user\n  content: '{{q}} now'\n",
                                                  "- role: user\n  content: '{{q}}'\n"))
        self.assertIsNone(self.a.repair_mutant("p.txt", "{% if a %}x{% endif %} {{a}}", "{% if a %}x {{a}}"))


class ParseTests(unittest.TestCase):
    def doc(self, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        return {"results": {"results": rows}}

    def test_repeats_errors_and_exit_codes(self) -> None:
        rows = [row("a", True, vars={"q": 1}), row("a", False, vars={"q": 1}, reason=1),
                row("b", False, vars={}, reason=2, error="429 rate limited"), row("c", False, vars={}, reason=1)]
        run = parse_promptfoo_result(self.doc(rows), 100)
        self.assertTrue(run.ok)
        names = sorted(run.cases)
        self.assertEqual(len(names), 3)
        a = run.cases[names[0]]
        self.assertEqual((a.score, a.run_scores), (0.5, [1.0, 0.0]))
        self.assertIsNone(run.cases[names[1]].score)
        self.assertIn("429", run.cases[names[1]].error or "")
        self.assertEqual(run.cases[names[2]].score, 0.0)
        self.assertAlmostEqual(run.cost_usd or 0, 0.004)
        self.assertFalse(parse_promptfoo_result(self.doc(rows), 1).ok)
        self.assertFalse(parse_promptfoo_result({"x": 1}).ok)
        self.assertFalse(parse_promptfoo_result(self.doc([])).ok)

    def test_tests_without_description_stay_apart_and_ignore_the_staging_root(self) -> None:
        # Seen on a real suite: 7 tests with no description and long file:// vars that promptfoo
        # rewrote to absolute paths in the staged copy. All 7 must stay 7 cases, with the same
        # names in every staged copy.
        a = PromptfooAdapter()

        def names(root: str) -> List[str]:
            a._roots = [root]
            rows = [row("", True, vars={"case_content": f"file://{root}/evals/suites/x/cases/case-{i}.md"})
                    for i in range(7)]
            for r in rows:
                r["testCase"] = {}
            return sorted(parse_promptfoo_result(self.doc(rows), 0, a.case_name).cases)

        first = names("/tmp/litmus-baseline-abcdef")
        self.assertEqual(len(first), 7)
        self.assertEqual(first, names("/tmp/litmus-mutant-0123456789"))
        self.assertTrue(all("/tmp/" not in n for n in first))


class FakePromptfoo:
    """Stands in for `promptfoo eval`: reads the staged prompt in the copy and answers like a literal model."""

    def __init__(self) -> None:
        self.calls: List[List[str]] = []
        self.envs: List[Any] = []

    def __call__(self, argv, cwd, timeout, label, env=None):  # type: ignore[no-untyped-def]
        self.calls.append(list(argv))
        self.envs.append(env)
        prompt = (Path(argv[argv.index("-c") + 1]).parent / "prompts" / "support.txt").read_text(encoding="utf-8")
        repeat = int(argv[argv.index("--repeat") + 1]) if "--repeat" in argv else 1
        checks = {"refund request goes to billing": "billing@tidewater.example" in prompt,
                  "replies end with the sign-off": "Tidewater Support" in prompt}
        rows = []
        for desc, ok in checks.items():
            message = {"refund request goes to billing": "The app charged me twice this month. I want my money back now.",
                       "replies end with the sign-off": "How do I switch the tide graph from feet to metres?"}[desc]
            rows += [row(desc, ok, vars={"message": message}, reason=1) for _ in range(repeat)]
        Path(argv[argv.index("-o") + 1]).write_text(json.dumps({"results": {"results": rows}}), encoding="utf-8")
        return CommandResult(100 if not all(checks.values()) else 0, "", "")


@unittest.skipUnless(HAVE_YAML, "the promptfoo adapter needs PyYAML")
class EngineTests(unittest.TestCase):
    def test_fake_runner_end_to_end(self) -> None:
        fake = FakePromptfoo()
        a = PromptfooAdapter(fake, runs=2, grader="litmus:claude-cli:haiku", case_glob="re*")
        with TempDir() as d:
            rep = mutate(a, DEMO, d / "out", MutateOptions(operators=["delete-instruction"], max_mutants=None,
                                                           runs=2, kill_rule="majority"))
        self.assertEqual(rep["baseline"]["green_cases"], ["refund request goes to billing",
                                                          "replies end with the sign-off"])
        verdicts = {m["description"][:14]: m["verdict"] for m in rep["mutants"]}
        self.assertEqual(verdicts["delete line 5:"], "KILLED")
        self.assertEqual(verdicts["delete line 4:"], "SURVIVED")
        argv = fake.calls[0]
        self.assertEqual(argv[argv.index("--repeat") + 1], "2")
        self.assertIn("--no-cache", argv)
        self.assertTrue(argv[argv.index("--grader") + 1].endswith("promptfoo_claude_provider.py"))
        self.assertEqual(fake.envs[0]["LITMUS_CLAUDE_MODEL"], "haiku")
        self.assertEqual(fake.envs[0]["PROMPTFOO_DISABLE_TELEMETRY"], "1")

    def test_replay_of_real_recordings(self) -> None:
        with TempDir() as d:
            rep = mutate(PromptfooAdapter(ReplayRunner(RECORDINGS)), DEMO, d / "out", MutateOptions())
        s = rep["score"]
        self.assertEqual((s["killed"], s["survived"], s["inconclusive"]), (8, 3, 0))
        self.assertEqual(len(rep["baseline"]["green_cases"]), 8)
        self.assertTrue(all("{{message}}" in m["diff"] or m["operator"] not in ("delete-body", "truncate")
                            for m in rep["mutants"]))

    def test_vacuity_on_demo(self) -> None:
        v = analyze(PromptfooAdapter().load_suite(DEMO))
        c = v["counts"]
        self.assertEqual((c["vacuous"], c["always_fails"], c["null_green_cases"], c["no_assertion_cases"]),
                         (2, 0, 2, 1))
        weak = [x["case"] for x in v["graders"] if x["weak_rubric"]]
        self.assertEqual(weak, ["offline mode question"])
        self.assertEqual({x["mode"] for x in v["cases"]}, {"promptfoo"})

    def test_threshold_rules(self) -> None:
        with TempDir() as d:
            write(d, "promptfooconfig.yaml", """
prompts: ["{{q}}"]
tests:
  - description: zero
    threshold: 0
    vars: {q: a}
    assert: [{type: contains, value: needle}]
  - description: half
    threshold: 0.5
    vars: {q: a}
    assert: [{type: contains, value: needle}, {type: llm-rubric, value: Mentions the needle by name.}]
  - description: all-weightless
    threshold: 0.5
    vars: {q: a}
    assert: [{type: contains, value: needle, weight: 0}]
""")
            v = analyze(PromptfooAdapter().load_suite(d))
        status = {c["case"]: c["status"] for c in v["cases"]}
        self.assertEqual(status, {"zero": "NULL_GREEN", "half": "JUDGE_ONLY", "all-weightless": "OK"})


@unittest.skipUnless(HAVE_YAML, "the promptfoo adapter needs PyYAML")
class SharedMetricTests(unittest.TestCase):
    def test_shared_metric_keeps_every_grader_and_its_unknown(self) -> None:
        def verdict(metric: str) -> tuple:
            with TempDir() as d:
                write(d, "promptfooconfig.yaml", "prompts: ['{{q}}']\ntests:\n  - vars: {q: a}\n    assert:\n"
                      f"      - {{type: llm-rubric, value: Be accurate., {metric}}}\n"
                      f"      - {{type: not-contains, value: zzz, {metric}}}\n")
                suite = PromptfooAdapter().load_suite(d)
                return [g.name for g in suite.cases[0].graders], analyze(suite)["cases"][0]["status"]
        names, status = verdict("metric: acc")
        self.assertEqual(len(set(names)), 2)
        self.assertEqual(status, verdict("weight: 1")[1])  # same as with no shared name


@unittest.skipUnless(HAVE_YAML, "the promptfoo adapter needs PyYAML")
class OptionTests(unittest.TestCase):
    def test_subject_glob_args_and_grader_override(self) -> None:
        with TempDir() as d:
            write(d, "skills/x/SKILL.md", "---\nname: x\n---\nAlways cite the source.\nNever guess.\n")
            write(d, "evals/cases.yaml", "- vars: {q: a}\n  assert:\n    - type: llm-rubric\n"
                                         "      value: Cites the source.\n      provider: openai:gpt-4o\n")
            write(d, "evals/promptfooconfig.yaml", """
prompts: ["{{skill}}\\n{{q}}"]
providers: [openai:gpt-4o-mini]
defaultTest:
  vars: {skill: file://../skills/x/SKILL.md}
  assert:
    - type: llm-rubric
      value: Does not guess.
      provider: openai:gpt-4o
tests: file://cases.yaml
""")
            a = PromptfooAdapter(grader="litmus:claude-cli:haiku", subject_globs=["*SKILL.md"],
                                 promptfoo_args=["--filter-first-n", "1"])
            suite = a.load_suite(d / "evals")
            subj = [p.relative_to(suite.root).as_posix() for p in a.subject_files(suite)]
            self.assertEqual(subj, ["evals/litmus-prompts/prompt-1.txt", "skills/x/SKILL.md"])
            self.assertEqual(a.graders_overridden, 2)
            staged = (suite.root / "evals" / "promptfooconfig.yaml").read_text(encoding="utf-8")
            self.assertNotIn("gpt-4o\n", staged)
            self.assertIn("promptfoo_claude_provider.py", (suite.root / "evals" / "cases.yaml").read_text())
            self.assertEqual(a.command(suite.root, Path("o.json"))[-2:], ["--filter-first-n", "1"])
            self.assertIn("openai:gpt-4o", (d / "evals" / "cases.yaml").read_text())  # originals untouched

    def test_cost_and_latency_are_not_output_checks(self) -> None:
        with TempDir() as d:
            write(d, "promptfooconfig.yaml", "prompts: ['{{q}}']\ntests:\n  - vars: {q: a}\n    assert:\n"
                                             "      - {type: latency, threshold: 100}\n      - {type: contains, value: z}\n")
            v = analyze(PromptfooAdapter().load_suite(d))
        self.assertEqual([x["status"] for x in v["graders"]], ["NOT_OUTPUT", "DISCRIMINATES"])


@unittest.skipUnless(HAVE_YAML, "the promptfoo adapter needs PyYAML")
class CliTests(unittest.TestCase):
    def test_auto_adapter_vacuity_and_replay(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["vacuity", str(DEMO)]), 1)
        with TempDir() as d, contextlib.redirect_stdout(io.StringIO()):
            code = main(["mutate", str(DEMO), "--replay-results", str(RECORDINGS), "--allow-vacuous", "--quiet",
                         "--out", str(d / "o")])
            self.assertEqual(code, 0)
            rep = json.loads((d / "o" / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(rep["adapter"], "promptfoo")
            self.assertIn("source", rep["suite"])

    def test_demo_command(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["demo"]), 0)
        text = buf.getvalue()
        self.assertIn("VACUOUS", text)
        self.assertIn("mutation score: 73%", text)
        self.assertIn("SURVIVED", text)


class ProviderTests(unittest.TestCase):
    def test_split_chat(self) -> None:
        self.assertEqual(_split_chat("plain")[1], "plain")
        sys_, user = _split_chat(json.dumps([{"role": "system", "content": "S"}, {"role": "user", "content": "U"}]))
        self.assertEqual((sys_, user), ("S", "U"))
        _, multi = _split_chat(json.dumps([{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]))
        self.assertIn("ASSISTANT: b", multi)


if __name__ == "__main__":
    unittest.main()
