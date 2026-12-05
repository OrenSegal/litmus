# Results: litmus on the Home Assistant skills eval suite

Date: 2026-12-05. Suite: [homeassistant-ai/skills](https://github.com/homeassistant-ai/skills)
at commit `0e4850d`. The litmus author did not write this suite.

Read `PREREGISTRATION.md` and `AMENDMENT-1.md` first. They give the plan,
the mutants and the kill rule. Git history shows that both files come
before the results.

## 1. Summary

| Check | Result | 95% Wilson interval |
|---|---|---|
| R: remove the skill | **5 of 21** green cases stay green with no skill loaded | 11% to 45% |
| R: graders | 24 of 76 scored graders pass in every run of both arms | (observation) |
| M: mutate `SKILL.md`, registered rule | **4 of 9** non-equivalent mutants survive (5 killed) | survivors 19% to 73% |
| M: all 12 mutants, raw litmus score | 7 of 12 killed (58%) | 32% to 81% |
| M: control, equivalent mutants | 2 of 3 "killed" | 21% to 94% |
| M: post-hoc, without the 2 flaky cases | 3 of 9 killed. 0 of 6 line-level mutants killed. | line-level kills 0% to 39% |

The suite kills all 3 file-level mutants: the empty skill, the half
skill and the skill that does not trigger. It does not show that it catches a change to
one line. The flaky cases make the one-line kills impossible to separate
from noise.

```mermaid
flowchart TD
  S["32 registered cases"] --> R["Experiment R: 27 cases complete"]
  R --> G["21 green with the skill"]
  G --> RS["5 stay green with no skill"]
  G --> RK["16 go red with no skill"]
  S --> D["11 regex-only cases (amendment)"]
  D --> B["10 green in both baseline runs"]
  B --> M9["9 non-equivalent mutants"]
  M9 --> K3["3 killed by stable cases (file-level)"]
  M9 --> K2["2 killed only by flaky cases"]
  M9 --> S4["4 survived"]
```

## 2. Experiment R: remove the skill

### 2.1 Procedure

The two-arm run of `claude plugin eval` gives each case 3 runs with the
skill and 3 runs with no plugin. The agent model is Haiku (the pin of each
case). The judge model is Sonnet.

### 2.2 Deviation

Part 1 stopped at its $2 limit after 21 cases. Part 2 (Amendment 1)
stopped at its $1.20 limit after 8 more cases. Thus:

- 27 cases have all 3 runs in both arms.
- 2 cases are incomplete: `holdout-shelly-double-press`,
  `timer-finished-automation`. They are not in the count.
- 3 cases did not run: `vacuum-clean-area`, `vacuum-last-clean`,
  `zha-button-standard-triggers`.

### 2.3 Result

- 6 of 27 cases are not green with the skill. They are not in the
  denominator.
- `litmus audit` labels 0 cases as negative.
- 21 cases are green with the skill (M = 21).
- 5 of the 21 cases are also green with no skill (N = 5).

| Case | Score with skill | Score with no skill | Grader types |
|---|---|---|---|
| `arrive-home-automation` | 1.00 | 1.00 | LLM judge |
| `automation-storage-location` | 1.00 | 1.00 | regex |
| `holdout-script-mireds-to-kelvin` | 1.00 | 1.00 | regex |
| `holdout-script-without-access` | 1.00 | 1.00 | LLM judge |
| `light-color-temp-kelvin` | 1.00 | 1.00 | regex |

Haiku knows these answers with no skill. These 5 cases cannot show the
effect of the skill.

One more case is not in the count but is important.
`card-docs-without-fetch` scores 1.00 with no skill and 0.83 with the skill.

Files: `removal/part1-result.json`, `removal/part1-audit.txt`,
`removal/part2-result.json`, `removal/part2-audit.txt`.

## 3. Experiment M: mutate `SKILL.md`

### 3.1 Procedure

- Mutants: the 12 registered mutants in `mutants.json`.
- Cases: the 11 cases that have only regex graders (Amendment 1).
- 1 run for each mutant. 2 baseline runs. The rule is the litmus default:
  a mutant is killed if a case that is green in both baseline runs goes
  red.
- `light-color-temp-kelvin` was red in one baseline run (the skill did not
  trigger). Thus 10 cases can kill.

### 3.2 Result with the registered rule

| Mutant | Change | Verdict | Cases that went red |
|---|---|---|---|
| `delete-body` | Empty body | KILLED | 6 cases, for example `holdout-movie-mode-restore`, `os-upgrade-backup-apps` |
| `truncate` | Keep the first half | KILLED | `holdout-movie-mode-restore`, `os-upgrade-backup-apps`, `vacuum-clean-area` |
| `drop-description` | Description "General helper." | KILLED | 10 cases (the skill does not trigger) |
| `delete-instruction :0` | Delete "No tool reaches the HA API? Do not stop to ask..." | KILLED | `vacuum-clean-area` only |
| `delete-instruction :33` | Delete the AppDaemon row | SURVIVED | none |
| `delete-instruction :7` | Delete the rule on entity lists in a trigger | SURVIVED | none |
| `invert-rule :0` | "Do not stop to ask for access" to "Do stop..." | SURVIVED | none |
| `invert-rule :9` | Blueprints: "always set `source_url`" to "never set..." | SURVIVED | none |
| `swap-tool-names :26` | Swap `{{ now().hour >= 9 }}` and `condition: time` | KILLED | `vacuum-clean-area` only |
| `wrong-fact :55` (equivalent) | URL anchor only | KILLED | `card-docs-without-fetch`, `vacuum-clean-area` |
| `wrong-fact :60` (equivalent) | URL anchor only | SURVIVED | none |
| `swap-tool-names :124` (equivalent) | List order only | KILLED | `card-docs-without-fetch` |

Headline (registered): 5 of 9 non-equivalent mutants killed. **4 of 9
survive.**

Files: `mutate/report.json`, `mutate/report.html`, `mutate/stdout.txt`,
`mutate/runs/*.json`.

### 3.3 The control shows false kills

Two of the three equivalent mutants were "killed". An equivalent mutant
cannot change what the agent does. Thus these kills are noise. Both came
from `vacuum-clean-area` and `card-docs-without-fetch`.

### 3.4 Post-hoc check (not registered)

This check was not in the plan. It cost $0.07. It ran the two noisy cases
3 times on the unmutated skill, 2 times each:

| Case | Red runs on the unmutated skill | Cause |
|---|---|---|
| `vacuum-clean-area` | 3 of 6 | The skill did not trigger, and the regex failed. |
| `card-docs-without-fetch` | 1 of 6 | `rendered-docs-link` failed. |

litmus stopped after the baseline because no case was green in all runs.
Files: `recheck/`.

Thus a kill that comes only from these two cases is not evidence. Two
registered kills come only from `vacuum-clean-area` (`delete-instruction
:0`, `swap-tool-names :26`). When you remove them, 3 of 9 mutants are
killed. All 3 are file-level mutants. **0 of 6 line-level mutants are
killed** by a stable case.

### 3.5 Survivors explained

| Survivor | Reason |
|---|---|
| `delete-instruction :33` (AppDaemon) | No case tests AppDaemon. |
| `delete-instruction :7` (entity lists) | Two regex cases test this behaviour. They stay green. `references/triggers-and-conditions.md` also gives the rule, and the agent can read it. |
| `invert-rule :0` (do not stop to ask) | `holdout-script-without-access` tests this. It has only an LLM judge, so the amendment removed it from M. It also stays green with no skill (section 2.3). |
| `invert-rule :9` (`source_url`) | `blueprint-authoring` has a regex grader for `source_url`. It also has LLM judges, so the amendment removed it from M. This survivor is a result of the case subset. It is not a gap in the suite. |

## 4. Limits

- One run for each mutant on Haiku. The control shows that this is not
  enough for 2 of the 10 cases.
- Experiment M uses only the 11 regex-only cases. It says nothing about
  the 21 cases that use an LLM judge.
- Experiment R is missing 5 of 32 cases because of the cost limits.
- Only `SKILL.md` was mutated. The files in `references/` were not mutated.
- The model aliases `haiku` and `sonnet` can point to new models after a
  release.

## 5. Cost

The cost figures come from `claude plugin eval`. The runs used the
subscription quota of this session. No API key was set.

| Run | Cost (USD) |
|---|---|
| Probe (1 case, before registration) | 0.01 |
| R part 1 | 2.02 |
| R part 2 | 1.26 |
| M | 0.73 |
| Post-hoc check | 0.07 |
| **Total** | **4.08** |

## 6. Reproduce

```bash
git clone https://github.com/homeassistant-ai/skills ha && git -C ha checkout 0e4850d
python3 docs/scores/ha-skills-2026-12-05/select_mutants.py \
  docs/scores/ha-skills-2026-12-05/mutants-all.json /tmp/mutants.json
```

Then use the commands in `PREREGISTRATION.md` section 3.1 and 4.3, with
the changes in `AMENDMENT-1.md`. The path `$WORK` in the result files is
the scratch directory of the original run.
