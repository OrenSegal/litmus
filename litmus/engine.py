"""`litmus mutate`: vacuity probes, then baseline run, then one run per mutant."""

from __future__ import annotations

import datetime as _dt
import json
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from . import __version__
from .adapters.base import Adapter
from .models import SuiteRun, Verdict
from .mutants import Mutant, UnsafeMutantPath, generate, load_manifest, materialize, select, stale, write_manifest
from .operators import OPERATORS
from .scoring import MutantResult, baseline_problem, classify, green_in_every, summarize
from .vacuity import analyze

__all__ = ["MutateOptions", "mutate", "REPORT_SCHEMA", "DEFAULT_RUN_COST_USD"]

REPORT_SCHEMA = "litmus.report/1"
# Mean list-price cost of one agent run in litmus's own suite (12 runs, $1.14,
# claude plugin eval 2026-10-02). Used only for the estimate before a baseline
# exists; after the baseline, its real cost per run is used.
DEFAULT_RUN_COST_USD = 0.10
# This many untrusted runs in a row (auth, rate limit, outage) stop the launch of further paid mutants.
MAX_BAD_STREAK = 3


def _run_cost(adapter: Adapter) -> float:
    """An adapter whose runs are not agent runs may set `case_run_cost_usd`."""
    return float(getattr(adapter, "case_run_cost_usd", None) or DEFAULT_RUN_COST_USD)


@dataclass
class MutateOptions:
    operators: Sequence[str] = field(default_factory=lambda: list(OPERATORS))
    max_mutants: Optional[int] = 20
    max_sites: int = 5
    manifest: Optional[Path] = None
    threshold: float = 1.0
    budget_usd: Optional[float] = None
    dry_run: bool = False
    keep_workdirs: bool = False
    runs: int = 1
    baseline_runs: int = 1
    kill_rule: str = "mean"
    control: bool = False  # one extra unmutated run: a case that goes red on it cannot show a kill

    def __post_init__(self) -> None:
        self.operators = list(self.operators)
        self.baseline_runs = max(1, self.baseline_runs)
        if self.runs < 1:
            raise ValueError("--runs must be at least 1")
        if self.max_sites < 1:
            raise ValueError("--max-sites must be at least 1")
        if not 0 <= self.threshold <= 1:
            raise ValueError("--threshold must be between 0 and 1")
        if self.max_mutants is not None and self.max_mutants < 0:
            raise ValueError("--max-mutants cannot be negative")
        if self.budget_usd is not None and self.budget_usd <= 0:
            raise ValueError("--max-cost-usd must be positive")


def _run_once(adapter: Adapter, suite: Any, source: Path, mutant: Optional[Mutant], out_dir: Path, label: str,
              keep: bool, ceiling: Optional[float] = None) -> SuiteRun:
    """One suite run. `ceiling` is the most it may spend; an adapter with a `max_cost_usd` knob gets it."""
    work = Path(tempfile.mkdtemp(prefix="litmus-"))
    knob: Any = adapter  # adapters with a cost flag expose `max_cost_usd`
    capped = ceiling is not None and hasattr(knob, "max_cost_usd")
    saved = getattr(knob, "max_cost_usd", None)
    if capped:
        knob.max_cost_usd = max(ceiling or 0.0, 0.01)
    try:
        ws = materialize(source, work / suite.root.name, mutant, adapter.results_rel(suite))
        return adapter.run(ws, suite, out_dir, label)
    finally:
        if capped:
            knob.max_cost_usd = saved
        if not keep:
            shutil.rmtree(work, ignore_errors=True)


def _safe(label: str) -> str:
    # no leading dot, so a label of ".." cannot name the parent directory
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in label).lstrip(".") or "_"


def mutate(adapter: Adapter, target: Path, out_dir: Path, opts: MutateOptions,
           log: Callable[[str], None] = lambda s: None) -> Dict[str, Any]:
    suite = adapter.load_suite(target)
    out_dir.mkdir(parents=True, exist_ok=True)
    vac = analyze(suite, opts.threshold)

    if opts.manifest:
        mutants = load_manifest(opts.manifest)
        source = str(opts.manifest)
    else:
        files = adapter.subject_files(suite)
        repair = getattr(adapter, "repair_mutant", None)
        mutants = select(generate(suite.root, files, opts.operators, opts.max_sites, repair), opts.max_mutants)
        source = "deterministic operators: " + ", ".join(opts.operators)
    write_manifest(out_dir / "mutants.json", suite.root, mutants)

    n_cases = len(suite.cases)
    if opts.budget_usd is not None and not opts.dry_run:
        floor = (opts.baseline_runs + opts.control) * n_cases * opts.runs * _run_cost(adapter)
        if floor > opts.budget_usd:
            raise ValueError(f"--max-cost-usd {opts.budget_usd:.2f} is below the estimated cost of the baseline "
                             f"alone (${floor:.2f}); nothing was run")
    est = (opts.baseline_runs + opts.control + len(mutants)) * n_cases * opts.runs * _run_cost(adapter)
    report: Dict[str, Any] = {
        "schema": REPORT_SCHEMA,
        "litmus_version": __version__,
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "adapter": adapter.name,
        "suite": {"root": str(suite.root), "eval_dir": str(suite.eval_dir),
                  "cases": [c.name for c in suite.cases],
                  **({"source": str(suite.source)} if suite.source else {})},
        "threshold": opts.threshold,
        "runs_per_case": opts.runs,
        "baseline_runs": opts.baseline_runs,
        "kill_rule": opts.kill_rule,
        "control": None,
        "command": adapter.describe_command(suite.root),
        "mutant_source": source,
        "estimate_usd": round(est, 2),
        "vacuity": vac,
        "baseline": None,
        "mutants": [],
        "score": None,
        "dry_run": opts.dry_run,
    }

    def originals(m: Mutant) -> str:
        p = suite.root / m.file
        return p.read_text(encoding="utf-8") if p.is_file() else ""

    results: List[MutantResult] = []
    if opts.dry_run:
        for m in mutants:
            results.append(MutantResult(m.id, m.operator, m.file, m.description, None,
                                        reason="dry run", diff=m.diff(originals(m)), generator=m.generator))
        report["mutants"] = [r.to_obj() for r in results]
        report["score"] = summarize(results)
        return report

    # Every run copies from one snapshot taken now, so an edit to the plugin
    # while the run is in flight cannot reach some mutants and not others.
    snap_dir = Path(tempfile.mkdtemp(prefix="litmus-snapshot-"))
    try:
        snapshot = materialize(suite.root, snap_dir / suite.root.name, None, adapter.results_rel(suite))

        # Diffs come from the snapshot too, so each one describes the mutant that ran.
        def snap_originals(m: Mutant) -> str:
            p = snapshot / m.file
            return p.read_text(encoding="utf-8") if p.is_file() else ""

        results = _run_all(adapter, suite, snapshot, mutants, out_dir, opts, report, n_cases, snap_originals, log)
    finally:
        if not opts.keep_workdirs:
            shutil.rmtree(snap_dir, ignore_errors=True)
    report["mutants"] = [r.to_obj() for r in results]
    report["score"] = summarize(results)
    return report


def spent_so_far(runs: List[SuiteRun]) -> float:
    return sum(r.cost_usd or 0.0 for r in runs)


def _checkpoint(out_dir: Path, report: Dict[str, Any], results: List[MutantResult]) -> None:
    """Write what is known so far, so an interrupted run keeps the mutants it paid for."""
    doc = {**report, "mutants": [r.to_obj() for r in results], "score": summarize(results), "partial": True}
    (out_dir / "report.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _run_all(adapter: Adapter, suite: Any, snapshot: Path, mutants: List[Mutant], out_dir: Path,
             opts: MutateOptions, report: Dict[str, Any], n_cases: int, originals: Callable[[Mutant], str],
             log: Callable[[str], None]) -> List[MutantResult]:
    results: List[MutantResult] = []

    def guarded(m: Optional[Mutant], label: str, ceiling: Optional[float]) -> SuiteRun:
        try:
            return _run_once(adapter, suite, snapshot, m, out_dir / "runs" / _safe(label), label, opts.keep_workdirs,
                             ceiling)
        except UnsafeMutantPath:
            raise
        except Exception as exc:  # one broken run must not discard the paid results before it
            return SuiteRun(ok=False, error=f"runner error: {type(exc).__name__}: {exc}")

    log(f"baseline: running {n_cases} case(s) x {opts.runs} run(s) on the unmutated copy")
    bases: List[SuiteRun] = []
    for k in range(opts.baseline_runs):  # repeats: a case that is not green every time cannot show a kill
        label = "baseline" if k == 0 else f"baseline-{k + 1}"
        bases.append(guarded(None, label, None if opts.budget_usd is None else opts.budget_usd - spent_so_far(bases)))
        if not bases[-1].ok:
            break
    base = next((b for b in bases if not b.ok), bases[0])
    greens = green_in_every(bases, opts.threshold) if base.ok else []
    names = list(dict.fromkeys(n for b in bases for n in b.cases))
    red = [n for n in names if n not in greens] if base.ok else []
    spent = sum(b.cost_usd or 0.0 for b in bases)
    paid = list(bases)
    if opts.control and base.ok and greens:
        # An unchanged copy scored against the baseline: any case that drops is noise, so it may not claim a kill.
        log("control: running the unmutated copy once more to measure the false-kill rate")
        ctrl = guarded(None, "control", None if opts.budget_usd is None else opts.budget_usd - spent_so_far(bases))
        paid.append(ctrl)
        spent += ctrl.cost_usd or 0.0
        flipped: List[str] = []
        if ctrl.ok:
            _v, flipped, _why = classify(base, ctrl, opts.threshold, greens, opts.kill_rule == "majority")
        report["control"] = {"ok": ctrl.ok, "error": ctrl.error, "cost_usd": ctrl.cost_usd,
                             "green_cases": len(greens), "flipped_cases": flipped,
                             "false_kill_rate": (len(flipped) / len(greens)) if ctrl.ok else None}
        if flipped:
            log(f"warning: unchanged copy scored red on {', '.join(flipped)}; those case(s) are noisy and cannot show a kill")
        greens = [n for n in greens if n not in flipped]
    problem = baseline_problem(base, greens)
    report["baseline"] = {
        "ok": base.ok, "error": base.error, "cost_usd": spent if any(b.cost_usd for b in bases) else base.cost_usd,
        "cases": {k: {"score": v.score, "error": v.error} for k, v in bases[0].cases.items()},
        "green_cases": greens,
        "red_cases": red, "problem": problem,
    }
    if len(bases) > 1:
        report["baseline"]["repeat_scores"] = {n: [b.cases[n].score if n in b.cases else None for b in bases]
                                               for n in names}
    if red:
        log(f"warning: not green on every baseline run, so these case(s) cannot show a kill: {', '.join(red)}")
    _checkpoint(out_dir, report, results)
    per_run = (spent / (n_cases * opts.runs * len(paid))) if spent else _run_cost(adapter)
    # A failed or timed-out run reports no cost but may have spent: count it at the estimate.
    spent += sum(per_run * n_cases * opts.runs for b in paid if b.cost_usd is None)
    stop_all, breaker, bad_streak = problem, None, 0

    for i, m in enumerate(mutants, 1):
        r = MutantResult(m.id, m.operator, m.file, m.description, None, diff=m.diff(originals(m)),
                         generator=m.generator)
        if stop_all:
            r.verdict, r.reason = Verdict.INCONCLUSIVE, stop_all
            results.append(r)
            continue
        if breaker:
            r.reason = f"not run: {breaker}"
            results.append(r)
            continue
        why = stale(snapshot, m)
        if why:
            r.verdict, r.reason = Verdict.INCONCLUSIVE, f"stale mutant: {why}"
            results.append(r)
            continue
        if opts.budget_usd is not None and spent + per_run * n_cases * opts.runs > opts.budget_usd:
            r.reason = f"not run: budget ${opts.budget_usd:.2f} would be exceeded (spent ${spent:.2f})"
            results.append(r)
            continue
        log(f"[{i}/{len(mutants)}] {m.id}")
        try:
            run = guarded(m, m.id, None if opts.budget_usd is None else opts.budget_usd - spent)
        except UnsafeMutantPath as exc:
            r.verdict, r.reason = Verdict.INCONCLUSIVE, f"unsafe mutant: {exc}"
            results.append(r)
            log(f"    {r.verdict.value}: {r.reason}")
            continue
        spent += run.cost_usd if run.cost_usd is not None else per_run * n_cases * opts.runs
        verdict, killed_by, reason = classify(base, run, opts.threshold, greens, opts.kill_rule == "majority")
        r.verdict, r.killed_by, r.reason, r.cost_usd = verdict, killed_by, reason, run.cost_usd
        r.case_scores = {k: v.score for k, v in run.cases.items()}
        results.append(r)
        log(f"    {verdict.value}: {reason}")
        bad_streak = 0 if run.ok else bad_streak + 1
        if bad_streak >= MAX_BAD_STREAK:
            breaker = (f"circuit breaker: {bad_streak} consecutive untrusted runs (last: {run.error}); "
                       "remaining mutants skipped")
            log(f"    {breaker}")
        _checkpoint(out_dir, report, results)

    report["spent_usd"] = round(spent, 4)
    return results
