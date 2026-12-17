"""litmus command line.

    litmus mutate <suite>       vacuity probes + mutation run (or --dry-run)
    litmus vacuity <suite>      only the offline grader checks, free
    litmus audit <result.json>  free mutant hidden in an existing two-arm run
    litmus operators            list mutation operators

Exit codes: 0 pass, 1 the eval suite failed litmus's bar (vacuous grader,
null-green case, unexpected audit finding, or mutation score below
--min-score), 2 litmus could not evaluate (bad suite, untrusted or non-green
baseline, runner missing).
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .adapters import ADAPTERS, ReplayRunner
from .adapters.base import DEFAULT_TIMEOUT_S
from .adapters.claude_plugin_eval import SuiteError
from .adapters.promptfoo import is_promptfoo_target
from .audit import audit_result
from .engine import MutateOptions, mutate
from .mutants import ManifestError
from .operators import DESCRIPTIONS, OPERATORS
from .report import html_report, text_audit, text_mutation, text_vacuity
from .vacuity import analyze, failing

EXIT_OK, EXIT_FAIL, EXIT_ERROR = 0, 1, 2


def _err(msg: str) -> int:
    print(f"litmus: error: {msg}", file=sys.stderr)
    return EXIT_ERROR


def _adapter_name(args: argparse.Namespace) -> str:
    if args.adapter != "auto":
        return str(args.adapter)
    return "promptfoo" if is_promptfoo_target(Path(args.suite)) else "claude-plugin-eval"


def _adapter(args: argparse.Namespace, runner=None):  # type: ignore[no-untyped-def]
    name = _adapter_name(args)
    cls = ADAPTERS[name]
    if name == "promptfoo":
        return cls(runner, runs=args.runs, provider=args.provider,
                   grader=args.grader, model=args.model,
                   case_glob=args.case, files_glob=args.files,
                   timeout=args.timeout or None, promptfoo_bin=args.promptfoo_bin,
                   subject_globs=args.subject, promptfoo_args=args.promptfoo_arg,
                   inherit_env=args.inherit_env, pass_env=args.pass_env)
    return cls(runner, eval_dir=args.eval_dir, runs=args.runs,
               threshold=args.threshold, model=args.model,
               judge_model=args.judge_model, allow_tools=args.allow_tools,
               scaffold=args.scaffold, case_glob=args.case,
               max_cost_usd=args.max_cost_usd, files_glob=args.files,
               timeout=args.timeout or None, inherit_env=args.inherit_env, pass_env=args.pass_env)


DEMO_DIR = Path(__file__).resolve().parent / "demo"


def cmd_demo(args: argparse.Namespace) -> int:
    """The no-key quickstart: the free scan and a replayed mutation run on the bundled promptfoo suite."""
    import tempfile

    from .adapters.promptfoo import PromptfooAdapter

    suite_dir = DEMO_DIR / "promptfoo-demo"
    print("litmus demo: a small promptfoo suite for a support bot, bundled with litmus")
    print("No model is called. Step 2 replays real recorded Claude Haiku outputs.\n")
    print("1. litmus vacuity (free, offline): assertions that cannot fail")
    try:
        suite = PromptfooAdapter().load_suite(suite_dir)
    except ValueError as exc:
        return _err(str(exc))
    print("\n".join("   " + line for line in text_vacuity(analyze(suite))))
    print("\n2. litmus mutate: break the prompt on purpose, check the suite notices")
    with tempfile.TemporaryDirectory() as tmp:
        rep = mutate(PromptfooAdapter(ReplayRunner(DEMO_DIR / "promptfoo-demo-recordings")), suite_dir,
                     Path(tmp), MutateOptions())
    lines = text_mutation(rep)
    start = next(i for i, ln in enumerate(lines) if ln.startswith("mutation score"))
    print("\n".join("   " + line for line in lines[start:]))
    print("\nEach SURVIVED line is a prompt change the suite did not notice: a rule no test checks,\n   or a rule the model follows even without it.")
    print("Your own suite: litmus vacuity promptfooconfig.yaml, then "
          "litmus mutate promptfooconfig.yaml --dry-run")
    return EXIT_OK


def cmd_operators(args: argparse.Namespace) -> int:
    for name in OPERATORS:
        print(f"{name:<20} {DESCRIPTIONS[name]}")
    return EXIT_OK


def cmd_vacuity(args: argparse.Namespace) -> int:
    try:
        suite = _adapter(args).load_suite(Path(args.suite))
    except (SuiteError, ValueError) as exc:
        return _err(str(exc))
    rep = analyze(suite, args.threshold)
    if args.json:
        print(json.dumps(rep, indent=2))
    else:
        print("\n".join(text_vacuity(rep)))
    return EXIT_FAIL if failing(rep) else EXIT_OK


def cmd_audit(args: argparse.Namespace) -> int:
    worst = EXIT_OK
    reports = []
    for f in args.results:
        p = Path(f)
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return _err(f"{p}: {exc}")
        if doc.get("schemaVersion") != 1:
            return _err(f"{p}: not a claude plugin eval aggregate-result.json (schemaVersion 1)")
        a = audit_result(doc, str(p))
        reports.append(a)
        if a["counts"]["unexpected_findings"]:
            worst = EXIT_FAIL
    if args.json:
        print(json.dumps(reports if len(reports) > 1 else reports[0], indent=2))
    else:
        for a in reports:
            print("\n".join(text_audit(a)))
    return worst


def cmd_mutate(args: argparse.Namespace) -> int:
    ops = args.operators.split(",") if args.operators else list(OPERATORS)
    unknown = [o for o in ops if o not in OPERATORS]
    if unknown:
        return _err(f"unknown operator(s): {', '.join(unknown)} (see `litmus operators`)")
    runner = ReplayRunner(Path(args.replay_results)) if args.replay_results else None
    if not args.dry_run and runner is None and not args.yes:
        return _err("a real mutation run calls the eval runner once per mutant, spends model credit, and "
                    "runs the plugin (hooks, scaffolds, tools) with your credentials. "
                    "Run with --dry-run first to see the mutants and the estimate, then pass --yes.")
    if not args.dry_run and runner is None:
        print(f"litmus: running the eval runner on copies of {Path(args.suite).resolve()}; the plugin executes as "
              "you. Only mutate plugins you would run yourself.", file=sys.stderr)
    adapter = _adapter(args, runner)
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out = Path(args.out) if args.out else Path(".litmus") / stamp
    log = (lambda s: None) if args.quiet else (lambda s: print(s, file=sys.stderr))
    try:
        opts = MutateOptions(operators=ops, max_mutants=args.max_mutants or None, max_sites=args.max_sites,
                             manifest=Path(args.mutants) if args.mutants else None, threshold=args.threshold,
                             budget_usd=args.max_cost_usd, dry_run=args.dry_run, keep_workdirs=args.keep,
                             runs=args.runs, baseline_runs=args.baseline_runs, kill_rule=args.kill_rule,
                             control=args.control)
        rep = mutate(adapter, Path(args.suite), out, opts, log)
    except (SuiteError, ManifestError, ValueError) as exc:
        return _err(str(exc))
    vac_fail = failing(rep["vacuity"]) and not args.allow_vacuous
    problem = (rep["baseline"] or {}).get("problem")
    if rep["dry_run"]:
        code = EXIT_FAIL if vac_fail else EXIT_OK
    elif problem:
        code = EXIT_ERROR
    else:
        score = rep["score"]["mutation_score"]
        low = score is None or score < args.min_score - 1e-9
        code = EXIT_FAIL if (vac_fail or low) else EXIT_OK
    rep["exit_code"] = code
    rep_path = out / "report.json"
    rep_path.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "report.html").write_text(html_report(rep), encoding="utf-8")
    print("\n".join(text_mutation(rep)))
    print(f"report: {rep_path} and {out / 'report.html'}")
    if problem:
        print(f"litmus: {problem}", file=sys.stderr)
    return code


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("suite", help="a promptfoo config (or its directory), or a Claude Code plugin directory "
                                 "(holds .claude-plugin/plugin.json and evals/)")
    p.add_argument("--adapter", default="auto", choices=["auto"] + sorted(ADAPTERS),
                   help="auto (default): promptfoo when SUITE is or holds a promptfoo config, else claude-plugin-eval")
    p.add_argument("--provider", help="promptfoo: replace the config's providers with this one, e.g. "
                                      "anthropic:messages:claude-haiku-5-5, or litmus:claude-cli[:model] to use "
                                      "a Claude Code login through `claude -p`")
    p.add_argument("--grader", help="promptfoo: provider for model-graded assertions (passed as --grader)")
    p.add_argument("--subject", action="append", metavar="GLOB",
                   help="promptfoo: also mutate referenced files that match GLOB (relative to the staged copy), "
                        "such as a SKILL.md loaded through a var; repeatable")
    p.add_argument("--promptfoo-arg", action="append", metavar="ARG",
                   help="promptfoo: pass ARG to promptfoo eval, e.g. --promptfoo-arg=--filter-first-n "
                        "--promptfoo-arg=10; repeatable")
    p.add_argument("--promptfoo-bin", help="promptfoo: the promptfoo executable (default: promptfoo, or "
                                           "$LITMUS_PROMPTFOO_BIN)")
    p.add_argument("--eval-dir", help="eval directory below the plugin (default: manifest value, else evals)")
    p.add_argument("--threshold", type=float, default=1.0, help="case pass threshold, as in claude plugin eval")
    p.add_argument("--case", help="only cases whose name matches this glob")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="litmus", description="Mutation testing for LLM and agent eval suites.")
    ap.add_argument("--version", action="version", version=f"litmus {__version__}")
    # one place for the run options a command may not define (vacuity, audit); _adapter reads them all
    ap.set_defaults(runs=1, provider=None, grader=None, model=None, case=None, files=None, timeout=DEFAULT_TIMEOUT_S,
                    promptfoo_bin=None, subject=None, promptfoo_arg=None, eval_dir=None, judge_model=None,
                    allow_tools=None, scaffold=False, max_cost_usd=None, inherit_env=False, pass_env=None,
                    control=False)
    sub = ap.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("mutate", help="break the subject on purpose and check the evals notice")
    _common(m)
    m.add_argument("--operators", help="comma-separated operator names (default: all)")
    m.add_argument("--max-mutants", type=int, default=20, help="cap, spread across operators (0 = no cap)")
    m.add_argument("--max-sites", type=int, default=5, help="max sites per operator per file")
    m.add_argument("--files", help="only mutate subject files matching this glob, e.g. 'skills/cited/*'")
    m.add_argument("--mutants", help="replay a recorded mutants.json instead of generating")
    m.add_argument("--runs", type=int, default=1, help="runs per case per mutant (passed to --runs)")
    m.add_argument("--baseline-runs", type=int, default=1,
                   help="repeat the unmutated baseline this many times; a case counts as green only if green "
                        "in every repeat (default 1)")
    m.add_argument("--control", action="store_true",
                   help="run the unmutated copy one more time and report the false-kill rate; a case that "
                        "goes red on it cannot show a kill (costs one more suite run)")
    m.add_argument("--pass-env", action="append", metavar="NAME",
                   help="also pass this environment variable to the eval runner (repeatable). By default the "
                        "runner gets PATH, HOME, locale, proxy and model-provider keys only")
    m.add_argument("--inherit-env", action="store_true",
                   help="give the eval runner your whole environment, as litmus 0.4 did")
    m.add_argument("--kill-rule", choices=["mean", "majority"], default="mean",
                   help="mean: a case is red when its mean score over --runs is below the threshold (default); "
                        "majority: only when a strict majority of its runs are")
    m.add_argument("--min-score", type=float, default=0.5, help="exit 1 below this mutation score")
    m.add_argument("--max-cost-usd", type=float,
                   help="total spend cap: no mutant is launched past it, and each run is capped at what is left "
                        "(where the runner has a cost flag)")
    m.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S,
                   help="seconds one suite run (baseline or one mutant) may take before it is killed with its "
                        f"child processes and counted untrusted (default {DEFAULT_TIMEOUT_S:.0f}, 0 = no limit)")
    m.add_argument("--model", help="model for the agent under test")
    m.add_argument("--judge-model", help="judge for llm graders")
    m.add_argument("--allow-tools", nargs="+", help="passed to claude plugin eval --allow-tools")
    m.add_argument("--scaffold", action="store_true", help="passed through: run case scaffold scripts")
    m.add_argument("--dry-run", action="store_true", help="list mutants, probes and the estimate; run nothing")
    m.add_argument("--yes", action="store_true", help="confirm a real (paid) run")
    m.add_argument("--replay-results", help="directory of recorded result JSON per label (offline demo/tests)")
    m.add_argument("--out", help="output directory (default .litmus/<timestamp>)")
    m.add_argument("--keep", action="store_true", help="keep mutant working copies")
    m.add_argument("--allow-vacuous", action="store_true", help="do not fail on vacuity findings")
    m.add_argument("--quiet", action="store_true")
    m.set_defaults(fn=cmd_mutate)

    v = sub.add_parser("vacuity", help="offline: graders that cannot fail, cases a do-nothing run passes")
    _common(v)
    v.add_argument("--json", action="store_true")
    v.set_defaults(fn=cmd_vacuity)

    a = sub.add_parser("audit", help="offline: read existing aggregate-result.json files")
    a.add_argument("results", nargs="+")
    a.add_argument("--json", action="store_true")
    a.set_defaults(fn=cmd_audit)

    dm = sub.add_parser("demo", help="no key, no spend: the free scan and a replayed run on a bundled promptfoo suite")
    dm.set_defaults(fn=cmd_demo)

    o = sub.add_parser("operators", help="list mutation operators")
    o.set_defaults(fn=cmd_operators)
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
