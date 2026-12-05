# Pre-registration: litmus on four third-party promptfoo suites

Written and committed on 2026-12-05 before the first mutation run. The
results go in this directory. A change to this plan after a run starts is
recorded below under "Deviations", with the time and the reason.

## Disclosure

At about 08:35 UTC, before this commit, I ran `litmus vacuity` once on the
four configs to check that the adapter could load them. I saw that output.
The vacuity scan below runs again from this commit, and its output is the
result. No mutation run was made before this commit.

## Suites

All four are by authors other than the litmus author. A background search
found them through GitHub code search on 2026-12-05 (about 760 config paths
looked at). Stars and push dates are from the GitHub search API on that day.

| # | Repository | Commit | Config | Stars | Last push | Tests | Why it qualifies |
|---|---|---|---|---|---|---|---|
| 1 | guhcostan/claude-mega-brain | e2aa6c8 | `benchmarks/promptfooconfig.yaml` | 128 | 2026-11-27 | 10 | A real benchmark of the project's own context file; deterministic `javascript` evaluators. |
| 2 | gastownhall/gastown | 94cc822 | `gt-model-eval/promptfooconfig.yaml` | 18996 | 2026-11-14 | 97 (10 run) | The project's own patrol-agent prompt; deterministic JSON checks. |
| 3 | AcademySoftwareFoundation/dna | e16d760 | `evals/promptfoo/20260620/iteration_01/promptfooconfig.yaml` | 57 | 2026-12-05 | 7 | A product prompt for VFX review notes; string checks, `factuality` and `llm-rubric`. |
| 4 | Uniswap/uniswap-ai | 989dbaf | `evals/suites/permissioned-pools-configurator/promptfoo.yaml` | 236 | 2026-12-01 | 7 | A shipped Claude skill (SKILL.md) loaded through a var; string checks and rubrics. |

Rejected candidates and the reasons are in `candidates.md` in this directory.

## Tools

- litmus at commit 5fdb827 (branch `claude/legit-promptfoo-adapter`).
- promptfoo 0.127.0.
- Model under test and judge: `litmus:claude-cli:haiku` (Claude Haiku
  through `claude -p`, no tools, neutral system prompt). This replaces each
  config's own provider (Sonnet 4.5/4.6, Opus 4.6, Haiku 4.5) and its judge.
  Reason: the spend cap, and no API key in this environment. Thus every result
  is about the prompt on Haiku, not on the config's own model.

## Procedure

1. Vacuity scan, free, on each full config (no test filter):
   `litmus vacuity <config> --json`.
2. Mutation runs, smallest suite first, in the order of the table.

Settings for every mutation run:

| Setting | Value |
|---|---|
| Operators | all 7 (`delete-body`, `delete-instruction`, `invert-rule`, `swap-tool-names`, `truncate`, `wrong-fact`, `drop-description`) |
| Sites | `--max-sites 2`, `--max-mutants 14` (round-robin over operators) |
| Runs per mutant | 3 (`--runs 3`, promptfoo `--repeat 3`) |
| Baseline | 1 baseline run of 3 repeats; a case is green only if it passes 3 of 3 |
| Kill | a baseline-green case fails in at least 2 of 3 repeats (`--kill-rule majority`, `--threshold 1.0`) |
| Score | `mutation_score` = killed / (killed + survived + inconclusive), with the 95% Wilson interval; `decided_score` shown next to it |

Per-suite subject, filter and budget (`--max-cost-usd`, list price):

| # | Subject (`--files` / `--subject`) | promptfoo filter | Budget |
|---|---|---|---|
| 1 | `prompts/mega-brain.txt` | `--filter-prompts mega-brain` (10 rows) | $3 |
| 2 | `prompts/patrol-decision.txt` | `--filter-first-n 10` (the 10 tests of `tests/deacon-zombie.yaml`) | $4 |
| 3 | `prompts/notes_v5.txt` | `--filter-prompts notes_v5` (7 rows) | $6 |
| 4 | `--subject '*permissioned-pools-configurator/SKILL.md' --files '*SKILL.md'` | none (7 rows) | $10 |

A mutant that the budget stops is NOT_RUN and is left out of both scores.

## Decision rule

For each suite, from the 95% Wilson interval of the mutation score:

- lower bound at or above 50%: the suite catches most prompt defects
  (robust; a valid result);
- upper bound below 50%: the suite misses most prompt defects (weak);
- otherwise: not decided at this n.

Each survivor is listed with its diff. I do not label survivors as
equivalent before the report; any later annotation is marked as my
judgement. For each suite, an upstream issue is drafted in
`docs/drafts/upstream-<repo>.md` (not filed). It names the surviving prompt
lines and the vacuity findings, with a command to reproduce them. If a suite
has no survivors and no vacuity findings, the draft says so.

## Stop rules

- A suite whose baseline has no green case gets no mutant runs. It is
  reported as a null (INCONCLUSIVE), not as weak.
- All model runs stop when the session total reaches $35 list price
  (cap $40).
- L1 kill criterion: if the adapter cannot run end to end on at least 2 of
  these configs by 12:05 UTC (4 hours into the session), stop, keep the
  offline vacuity checks, and report.

## Deviations

None yet.
