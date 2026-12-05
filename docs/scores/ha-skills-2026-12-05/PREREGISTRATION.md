# Pre-registration: litmus on the Home Assistant skills eval suite

This file records the plan before any real run. The commit that adds this
file comes before the commit that adds results. Do not change this file
after the runs start. Write deviations in `RESULTS.md`.

## 1. The suite

| Item | Value |
|---|---|
| Repository | [homeassistant-ai/skills](https://github.com/homeassistant-ai/skills) |
| Commit | `0e4850d3085804d6aeae4b2b8559499d95c4ae29` (2026-12-04) |
| Licence | MIT |
| Author | Home Assistant AI team. Not the litmus author. |
| Use | About 1,000 GitHub stars on 2026-12-05. |
| Suite | `evals/`, 32 cases, `claude plugin eval` format |
| Graders | 25 cases have a regex grader. 7 cases have only LLM-judge graders. All cases have a `skill-fired` indicator. |
| Component under test | `skills/home-assistant-best-practices/` (`SKILL.md` and `references/`) |

The suite pins `execution.model: haiku` in every case. The suite
documentation (`evals/CLAUDE.md`) tells you to use `--judge-model sonnet`.
This study uses the same settings.

## 2. Tools

- litmus commit `605166908419783405a716de0ebe7f0b1ab7290c`.
- Claude Code 2.1.337 (`claude plugin eval`).
- Agent model: `haiku` (the pin in each case). Judge model: `sonnet`.
- Credential: the Claude subscription of this session. No API key is set.

## 3. Experiment R: remove the component

### 3.1 Command

```bash
claude plugin eval <copy of the suite> --trust-plugin --ablation with-without \
  --runs 3 --judge-model sonnet -j 4 --no-publish --max-cost-usd 2 \
  --json R/result.json
litmus audit R/result.json
```

The "without" arm runs each case with no plugin loaded. This is the
"delete the whole component" mutant.

### 3.2 What counts

- M (denominator): the cases that are green in the "with" arm (mean score
  at or above the threshold 1.0 over 3 runs), minus the negative cases that
  `litmus audit` labels `negative`.
- N (survivors): the cases in M that are also green in the "without" arm
  (`scoreWithout` at or above 1.0). This is the `PLUGIN_REMOVAL_SURVIVED`
  finding of `litmus audit`.
- In the "with-without" mode, `skill-fired` is an indicator and does not
  count toward the score. Thus the score shows only the content graders.
- A case with a run that has an infrastructure error is INCONCLUSIVE. It is
  not in M.

## 4. Experiment M: mutate the component

### 4.1 Mutants

- `mutants-all.json`: all 255 mutants that litmus makes for `SKILL.md`
  (`--files 'skills/*/SKILL.md' --max-mutants 0 --max-sites 1000`).
- `select_mutants.py`: picks 12 mutants. It takes the 3 file-level mutants
  (`delete-body`, `truncate`, `drop-description`). Then it takes a seeded
  random sample (seed 20261205) for each line-level operator:
  3 `delete-instruction`, 2 `invert-rule`, 2 `wrong-fact`,
  2 `swap-tool-names`.
- `mutants.json`: the 12 mutants. litmus runs this file with `--mutants`.

Only `SKILL.md` is mutated. The files in `references/` are not mutated.

### 4.2 Mutants that are equivalent by construction

Before the runs, these 3 mutants are labelled "likely equivalent":

| Mutant | Why |
|---|---|
| `wrong-fact ...:55:dd5828e2` | Changes only a URL anchor (`...since-20267` to `...since-20269`). The link target file stays the same. |
| `wrong-fact ...:60:39b0fc5a` | Same: changes only a URL anchor. |
| `swap-tool-names ...:124:49272a10` | Swaps the order of two items in an "e.g." list (`command_line`, `rest`). |

These 3 mutants run and appear in the results. They are not in the
denominator of the headline mutation score. The headline uses the other 9.

### 4.3 Command

```bash
litmus mutate <copy of the suite> --mutants mutants.json --runs 1 \
  --baseline-runs 2 --judge-model sonnet --max-cost-usd 4 --allow-vacuous \
  --yes --out M/
```

### 4.4 What counts as a kill

This is the litmus default rule (SPEC section 4.1):

- A case is "green at baseline" only if it is green in both baseline runs.
- A mutant is KILLED if one or more green-at-baseline cases score below the
  threshold 1.0 in a trusted run of that mutant.
- A mutant is SURVIVED if all green-at-baseline cases stay green in a
  trusted run.
- A crashed, partial or rate-limited run is INCONCLUSIVE. INCONCLUSIVE is
  never a kill.
- `--ablation none` is used. Thus `skill-fired` counts toward the score.

### 4.5 Known bias

One run per mutant on Haiku is noisy. A flaky case can make a false kill.
A false kill makes the suite look stronger. Thus the survivor count is a
lower bound on the true survivor count. The two baseline runs give an
estimate of the flake rate. `RESULTS.md` reports it.

## 5. Cost limit

Experiment R has a limit of $2. Experiment M has a limit of $4. These are
the cost estimates that `claude plugin eval` reports. The runs use the
subscription quota, not paid API usage.

## 6. Reporting rules

- Report N of M for experiment R and killed of run for experiment M, with
  95% Wilson intervals.
- Report a null result if the suite catches all mutants and no case
  survives removal.
- If a run stops on an infrastructure error, retry that run one time. Report
  the retry.
- Do not change the graders, the cases or the mutants.
