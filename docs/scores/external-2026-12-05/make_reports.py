"""Write report.md per suite and SUMMARY.md from the committed report.json and vacuity.json files.

    python3 docs/scores/external-2026-12-05/make_reports.py

Every number in the Markdown comes from those JSON files. Run from the repository root.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

from litmus.report import text_mutation  # noqa: E402

SUITES = [
    ("claude-mega-brain", "guhcostan/claude-mega-brain", "e2aa6c8", "benchmarks/promptfooconfig.yaml"),
    ("gastown", "gastownhall/gastown", "94cc822", "gt-model-eval/promptfooconfig.yaml"),
    ("dna", "AcademySoftwareFoundation/dna", "e16d760", "evals/promptfoo/20260620/iteration_01/promptfooconfig.yaml"),
    ("uniswap-ai", "Uniswap/uniswap-ai", "989dbaf", "evals/suites/permissioned-pools-configurator/promptfoo.yaml"),
]


def pct(x: Any) -> str:
    return "n/a" if x is None else f"{100 * x:.0f}%"


def verdict(ci: Any, green: int = 1) -> str:
    if not green:
        return "null: no baseline-green case, so no mutants (stop rule)"
    if not ci:
        return "not decided (no mutant ran)"
    if ci[0] >= 0.5:
        return "robust (lower bound >= 50%)"
    if ci[1] < 0.5:
        return "weak (upper bound < 50%)"
    return "not decided at this n"


def vac_lines(v: Dict[str, Any]) -> List[str]:
    c = v["counts"]
    statuses: Dict[str, int] = {}
    for g in v["graders"]:
        statuses[g["status"]] = statuses.get(g["status"], 0) + 1
    out = [f"- Tests: {len({x['case'] for x in v['cases']})}; assertions: {len(v['graders'])} "
           f"({', '.join(f'{k} {n}' for k, n in sorted(statuses.items()))}).",
           f"- Proven VACUOUS: {c['vacuous']}; ALWAYS_FAILS: {c['always_fails']}; NULL_GREEN tests: "
           f"{c['null_green_cases']}; tests with no assertions: {c.get('no_assertion_cases', 0)}; "
           f"weak rubrics (heuristic): {sum(1 for g in v['graders'] if g['weak_rubric'])}."]
    echo = [g for g in v["graders"] if g["status"] == "NULL_PASS" and not g["guard"]]
    if echo:
        out.append(f"- {len(echo)} non-guard assertion(s) pass on a do-nothing probe:")
        out += [f"  - `{g['case']}` / `{g['grader']}`: {g['reason']}" for g in echo[:12]]
    return out


def suite_md(key: str, repo: str, commit: str, cfg: str) -> Dict[str, Any]:
    d = HERE / key
    v = json.loads((d / "vacuity.json").read_text(encoding="utf-8"))
    rep_path = d / "report.json"
    lines = [f"# {repo}: litmus results", "",
             f"Config `{cfg}` at commit `{commit}`. Plan: [PREREGISTRATION.md](../PREREGISTRATION.md).", "",
             "## Vacuity scan (free, whole config)", ""] + vac_lines(v)
    row: Dict[str, Any] = {"key": key, "repo": repo, "vacuous": v["counts"]["vacuous"]}
    if rep_path.is_file():
        r = json.loads(rep_path.read_text(encoding="utf-8"))
        s = r["score"]
        b = r["baseline"] or {}
        lines += ["", "## Mutation run", "",
                  f"- Runs per case: {r['runs_per_case']}, kill rule: {r['kill_rule']}, threshold {r['threshold']}.",
                  f"- Baseline: {'trusted' if b.get('ok') else 'UNTRUSTED'}; green on 3 of 3: "
                  f"{len(b.get('green_cases') or [])}; not green on every repeat: {len(b.get('red_cases') or [])}.",
                  f"- Mutation score: **{pct(s['mutation_score'])}** "
                  f"(95% Wilson interval {pct((s.get('mutation_score_ci95') or [None])[0])} to "
                  f"{pct((s.get('mutation_score_ci95') or [None, None])[1])}); {s['killed']} killed, "
                  f"{s['survived']} survived, {s['inconclusive']} inconclusive, {s['not_run']} not run.",
                  f"- Decision rule: {verdict(s.get('mutation_score_ci95'), len(b.get('green_cases') or []))}.",
                  f"- Spend: ${r.get('spent_usd', 0):.2f} list price.", ""]
        if r["mutants"]:
            lines += ["### Each mutant", "", "| Verdict | Operator | Change | Killed by |", "|---|---|---|---|"]
        for m in r["mutants"]:
            kb = ", ".join(k.split(" :: ")[-1].split(" [{")[0] for k in (m.get("killed_by") or []))
            lines.append(f"| {m['verdict']} | {m['operator']} | {m['description'].replace('|', '/')} | "
                         f"{kb.replace('|', '/')} |")
        if any(m["verdict"] == "SURVIVED" for m in r["mutants"]):
            lines += ["", "### Survivor diffs", ""]
        for m in r["mutants"]:
            if m["verdict"] == "SURVIVED":
                lines += [f"`{m['id']}`", "", "```diff", m["diff"].rstrip(), "```", ""]
        if b.get("red_cases"):
            lines += ["### Cases not green on every baseline repeat (cannot show a kill)", "",
                      "| Case | Baseline pass fraction |", "|---|---|"]
            for c in b["red_cases"]:
                sc = (b.get("cases") or {}).get(c, {}).get("score")
                lines.append(f"| {c.split(' [{')[0]} | {'n/a' if sc is None else f'{sc:.2f}'} |")
            lines.append("")
        if not b.get("green_cases"):
            lines += ["### Null result", "",
                      "No case was green on 3 of 3 baseline repeats. Under the pre-registered stop rule, "
                      "litmus ran no mutants. This is a null (INCONCLUSIVE). It does not show that the suite is weak.", ""]
        (d / "mutate.txt").write_text("\n".join(text_mutation(r)) + "\n", encoding="utf-8")
        row.update(score=s["mutation_score"], ci=s.get("mutation_score_ci95"), killed=s["killed"],
                   survived=s["survived"], inconclusive=s["inconclusive"], not_run=s["not_run"],
                   green=len(b.get("green_cases") or []), spent=r.get("spent_usd", 0))
    else:
        lines += ["", "## Mutation run", "", "Not run. See SUMMARY.md for the reason."]
    if (d / "notes.md").is_file():
        lines += ["", "## Notes (my judgement, written after the run; not measured)", "",
                  (d / "notes.md").read_text(encoding="utf-8").strip()]
    (d / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return row


def main() -> int:
    rows = [suite_md(*s) for s in SUITES]
    out = ["# External evidence, 2026-12-05: summary", "",
           "Four promptfoo suites by other authors. Model under test and judge: Claude Haiku through "
           "`claude -p` (`litmus:claude-cli:haiku`), not each config's own model. "
           "Plan, written before the first run: [PREREGISTRATION.md](PREREGISTRATION.md).", "",
           "| Suite | Proven vacuous | Baseline-green cases | Mutants run | Killed | Survived | Inconclusive "
           "| Score [95% Wilson] | Decision | Spend |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    total = 0.0
    for r in rows:
        if "score" in r:
            ci = r["ci"] or [None, None]
            n = r["killed"] + r["survived"] + r["inconclusive"]
            out.append(f"| [{r['repo']}]({r['key']}/report.md) | {r['vacuous']} | {r['green']} | {n} | {r['killed']} "
                       f"| {r['survived']} | {r['inconclusive']} | {pct(r['score'])} [{pct(ci[0])}, {pct(ci[1])}] "
                       f"| {verdict(r['ci'], r['green'])} | ${r['spent']:.2f} |")
            total += r["spent"]
        else:
            out.append(f"| [{r['repo']}]({r['key']}/report.md) | {r['vacuous']} | | not run | | | | | | |")
    k = sum(r.get("killed", 0) for r in rows)
    n = sum(r.get("killed", 0) + r.get("survived", 0) + r.get("inconclusive", 0) for r in rows)
    out += ["", f"Pooled over the suites that ran: {k} killed of {n} mutants run. Total mutation-run spend: "
            f"${total:.2f} list price.", ""]
    (HERE / "SUMMARY.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
