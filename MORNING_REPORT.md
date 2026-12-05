# Morning report: overnight work on litmus, 2026-12-05

Goal: make litmus a tool that agent engineers use, with evidence from eval
suites that the litmus author did not write.

## Pull requests (all drafts, none merged, no tags pushed)

```mermaid
flowchart LR
  main --> L1["#35 L1 promptfoo adapter"]
  L1 --> L2["#37 L2 external evidence"]
  L1 --> L3["#36 L3 CI gate (Action)"]
  L3 --> L4["#38 L4 distribution"]
  L2 -. merged into .-> L4
  L4 --> L5["#39 L5 thin-or-cut + this report"]
```

| Package | Branch | PR | Base | Status |
|---|---|---|---|---|
| L1 promptfoo adapter | `claude/legit-promptfoo-adapter` | https://github.com/OrenSegal/litmus/pull/35 | `main` | done; kill criterion met |
| L2 external evidence | `claude/legit-external-evidence` | https://github.com/OrenSegal/litmus/pull/37 | L1 | done; 4 suites |
| L3 CI gate | `claude/legit-ci-gate` | https://github.com/OrenSegal/litmus/pull/36 | L1 | done |
| L4 distribution | `claude/legit-distribution` | https://github.com/OrenSegal/litmus/pull/38 | L3 | done, except the human steps below |
| L5 thin-or-cut | `claude/legit-thin-or-cut` | https://github.com/OrenSegal/litmus/pull/39 | L4 | done |

Merge order: L1, then L2 and L3, then L4, then L5. Each PR targets the one
before it, so its diff shows only its own package.

## Spend

Model under test and judge: Claude Haiku through `claude -p`
(`litmus:claude-cli:haiku`). Amounts are list price, from the cost ledgers
that litmus writes (`costs.jsonl` per run). Cap $40; stop rule $35.

| What | USD |
|---|---|
| Smoke tests of `claude -p` and promptfoo (5 calls) | 0.004 |
| Demo recording run (bundled suite, real Haiku outputs) | 0.051 |
| claude-mega-brain: baseline + 5 mutants, 3 runs each | 0.047 |
| gastown: baseline + 10 mutants, 3 runs each | 0.152 |
| dna: baseline only (null) | 0.056 |
| uniswap-ai run 1: baseline only (adapter defect, discarded) | 0.098 |
| uniswap-ai run 2: baseline + 11 mutants, 3 runs each | 1.023 |
| **Total** | **1.43** |

That is 4% of the $40 cap. This total does not include the tokens of this
agent session itself. The replayed demo and CI runs call no model.

## What ran, with numbers

| Suite | Proven vacuous | Green cases | Killed / run | Score [95% Wilson] | Decision |
|---|---|---|---|---|---|
| guhcostan/claude-mega-brain | 0 | 10 | 2 / 5 | 40% [12%, 77%] | not decided |
| gastownhall/gastown | 0 | 10 | 8 / 10 | 80% [49%, 94%] | not decided |
| AcademySoftwareFoundation/dna | 0 | 0 | none ran | n/a | null (stop rule) |
| Uniswap/uniswap-ai | 0 | 2 | 0 / 11 | 0% [0%, 26%] | weak under the rule |

n = mutants run. Each mutant ran each test 3 times. A kill = a test green on
3 of 3 baseline repeats fails at least 2 of 3 on the mutant.

Notes on reading the table:

- Score = killed / (killed + survived + inconclusive). Interval: 95% Wilson.
- Decision rule (pre-registered): lower bound at or above 50% is robust;
  upper bound below 50% is weak; otherwise not decided.
- uniswap-ai's 0% needs its context: only 2 of 7 tests were green on Haiku, and both can be answered from reference files that the pre-registered subject (`SKILL.md`) did not include. My reading, marked as judgement in `uniswap-ai/report.md`: on Haiku, no passing test depends on `SKILL.md`. It says nothing about the suite on Sonnet 4.5.
- Source for every number: `docs/scores/external-2026-12-05/SUMMARY.md` and
  each suite's `report.json` on the L2 branch.

The bundled demo (my own suite, real recorded Haiku outputs): 8 of 11
killed, 73% [43%, 90%]. Source: `litmus/demo/promptfoo-demo-recordings`,
replayed in CI.

## Nulls

- **Static scan: no proven vacuous assertion in any of the 4 suites.**
  No `weight: 0`, no empty `contains`, no constant `javascript`, no test
  that a do-nothing output passes. The scan did find positive `contains`
  checks that pass when the model only repeats the input (gastown 7,
  dna 1, uniswap-ai 1); each of those tests has another check that guards it.
- **dna: no mutant ran.** On Haiku no test passed 3 of 3 on the original
  prompt (pass fractions 0 to 0.67). The suite was written for Opus 4.6.
  Under the stop rule this is a null, not a weak suite.
- **No suite reached a decision** under the pre-registered rule at this
  number of mutants.

## Defect found during the experiment

On the first uniswap-ai run, the adapter put all 7 tests under one case
key (tests with no description; the fallback key cut the vars at 40
characters, and promptfoo rewrites `file://` vars to absolute temp paths).
No mutant ran on that data. Fix: commit 3f2cc90 on L1, with a regression
test. The suite ran again with the same settings. Both runs are committed,
and the deviation is recorded in `PREREGISTRATION.md`, item 5.

## Cuts (L5)

| Part | Decision | Reason |
|---|---|---|
| `shelfie-substitution` adapter | Deleted | Only the author could run it (one private app). |
| npm package `litmus-skills` | Deleted | Never published; the plugin install does the same job. |
| `gemini-extension.json` | Deleted | No context file, no commands: Gemini CLI loaded nothing. |
| `BUSINESS.md` | Deleted | Not something a user needs. |
| `vercel.json` | Kept | It turns off Vercel deploys. |
| `bin/litmus` | Kept | The plugin's PATH wrapper. See the human decision below. |

Record: `docs/decisions.md` entry 7.

## Human steps (exact)

1. Review and merge the PRs in the order above.
2. PyPI pending publisher (https://pypi.org/manage/account/publishing/):
   PyPI project name `litmus-ci`, Owner `OrenSegal`, Repository `litmus`,
   Workflow name `publish.yml`, Environment name `pypi`.
3. GitHub: Settings, Environments, New environment `pypi`. Optional: add
   yourself as a required reviewer.
4. After L4 is on `main`: `git tag v0.4.0 && git push origin v0.4.0`. The
   tag starts `publish.yml`. (I did not push a tag.)
5. Marketplace: open the v0.4.0 release on GitHub, tick "Publish this
   Action to the GitHub Marketplace", accept the agreement, category
   "Continuous integration". Full steps: `docs/release.md`.
6. Decide on `bin/`: Claude Code CLI 2.1.337 warns that claude.ai refuses
   plugins with files in `bin/`. CI pins the CLI to 2.1.330 until you
   choose: move the wrapper out of `bin/`, or keep it and give up claude.ai
   plugin uploads.
7. Review the upstream drafts below. I did not file any of them.

## Upstream drafts (not filed)

On the L2 branch, in `docs/drafts/`:

- `upstream-claude-mega-brain.md`: the WAU window (7) and the cents divisor
  (100) have no test; the "ONLY the data dictionary" line may be redundant.
- `upstream-gastown.md`: 8 of 10 caught; inverting "must be one of the
  allowed actions" survived; a `defaultTest` membership check is suggested.
- `upstream-dna.md`: the static scan, and why the mutation run was a null on
  Haiku.
- `upstream-uniswap-ai.md`: on Haiku the 2 passing tests do not depend on `SKILL.md`; the 5 behavior tests were not green on Haiku. It asks them to run the same command on Sonnet 4.5.

## Resume bullets

- Extended litmus, an open-source mutation tester for LLM eval suites, from one niche runner (`claude plugin eval`) to promptfoo. Under a plan committed before any run, I tested 4 public third-party suites for $1.43 of model spend. Mutation testing found prompt lines that no test checked in 2 of them (claude-mega-brain: 2 of 5 mutants killed; gastown: 8 of 10). Source: `docs/scores/external-2026-12-05/SUMMARY.md`.
- Shipped a CI gate for eval quality: a GitHub Action that runs a free, offline vacuity scan on every PR and a mutation-score gate only when a key is set. It is dogfooded in this repo's CI (a replayed run scores 8 of 11 and fails a 0.9 gate on purpose), and a no-key `litmus demo` is verified in a fresh `uvx` environment. Source: `.github/workflows/ci.yml`, `docs/action.md`, README.
