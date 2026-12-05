# Decisions

Each entry is taken from the commit history, merged PRs, the CHANGELOG, SPEC.md
or the README. Where the record shows the decision but not the options weighed
against it, the entry says "alternative not recorded".

## 1. Mutation testing on top of `claude plugin eval`, not a separate eval harness

**Context.** litmus 0.1 and 0.2 were a red/green regression harness with their
own deterministic assertions, an LLM judge, a `calibrate` command and a matrix
runner. It was retired from the sous marketplace on 2026-10-02 because its
deterministic assertions could pass when they could never fail (four that
could not fail gave 1/1 green), and `claude plugin eval` covered the rest.

**Decision.** Pivot in 0.3.0 to mutation testing of eval suites: break the
plugin's prose on purpose and ask whether the suite notices. litmus drives
`claude plugin eval` through an adapter and does not run or grade evals
itself.

**Alternatives considered and why rejected.** Keep the 0.2 harness and fix its
assertions. Rejected in PR #13: the runner already runs and grades, so litmus
moved to the question the runner does not answer ("can this suite fail?").
The 0.2 engine, judge and examples were removed and stay in history at tag
`v0.2.0`.

**Consequences.** litmus depends on the runner's CLI flags and result format,
and re-implements its four deterministic grader types for the offline checks.
A grader it cannot translate is UNKNOWN, never PASS. A promptfoo adapter was
added later (decision 6).

**Evidence.** [PR #13](https://github.com/OrenSegal/litmus/pull/13) (48b6b9b);
sous [PR #8](https://github.com/OrenSegal/sous/pull/8) (retirement); CHANGELOG
0.3.0; `docs/SCOPE.md`.

## 2. Deterministic operators; LLM-written mutants only as recorded manifests

**Context.** A mutation score is only comparable across runs if the same
mutants run each time.

**Decision.** All seven operators are deterministic: the same file gives the
same sites in the same order, and each mutant id ends in a hash of the patched
file. LLM-written mutants are accepted only as a recorded manifest
(`operator: "llm:<name>"`, the full patched file, the original file's SHA-256,
and how it was generated), replayed byte for byte. A mutant whose source file
changed since it was recorded is stale and reported INCONCLUSIVE without
running.

**Alternatives considered and why rejected.** Generating LLM mutants at run
time. SPEC section 2 allows LLM-written mutants but requires them to be
recorded before they run; it ships the recording format and replay path, not
a generator. The reason for not generating them is not written down beyond
that rule.

**Consequences.** `mutants.json` from any run can be replayed later (for
example after a model release). Operators only cover prose: hooks, scripts and
MCP servers are not mutated, so a plugin whose behaviour lives in a hook gets
little from litmus.

**Evidence.** SPEC.md section 2 and "LLM-written mutants"; README "Mutation
operators" and "Limits"; `tests/test_operators_mutants.py`; AGENTS.md (a new
operator needs a determinism test).

## 3. INCONCLUSIVE never counts as killed, and every run uses `--ablation none`

**Context.** A crashed, partial or rate-limited run, a baseline that was never
green, or a stale mutant cannot show that the suite caught anything.

**Decision.**
`mutation_score = killed / (killed + survived + inconclusive)`, so an
inconclusive mutant lowers the score instead of being dropped. `decided_score`
(killed over killed plus survived) is shown next to it and never gated on.
Every run, baseline included, passes `--ablation none`.

**Alternatives considered and why rejected.**
- Gating on `decided_score`: shown, never gated on. The reason is the
  invariant in AGENTS.md: INCONCLUSIVE never counts as killed.
- The runner's default two-arm mode: SPEC section 4.1 says the docs say
  ablation mode changes absolute scores, so mixing modes would compare unlike
  numbers.

**Consequences.** A flaky environment drags the score down rather than up.
The two-arm results a user already has are still used, by `litmus audit`,
which treats the no-plugin arm as a free "delete the whole plugin" mutant.

**Evidence.** SPEC.md sections 1, 4.1 and 6; AGENTS.md; README blockquote
under the intro; `tests/test_adapter_scoring.py`.

## 4. Judges are not calibrated

**Context.** A kill is counted when the suite's own grader, often an LLM
judge, scores the mutant red.

**Decision.** litmus does not check that judge against human labels. It
flags judge-only cases and rubrics that never say what fails
(`litmus vacuity`), and stops there.

**Alternatives considered and why rejected.** A `calibrate` command that
measured judge agreement with human labels existed in 0.2 (PR #5). It was
removed with the 0.2 engine in PR #13. Rebuilding it needs a labelled set and
paid judge runs, so it was not done.

**Consequences.** A kill can be judge noise and a survivor can be a lenient
judge. The README states this under "Limits".

**Evidence.** [PR #5](https://github.com/OrenSegal/litmus/pull/5) (7d8ef98);
[PR #13](https://github.com/OrenSegal/litmus/pull/13) (48b6b9b);
[PR #18](https://github.com/OrenSegal/litmus/pull/18) (5563338); README
"Limits".

## 5. Published runs used `--runs 1`

**Context.** SPEC section 6 and the README ask for `--runs 3` on any number
that gets published, because with one run a single flaky case can fake a kill
or a survival. (That advice was later withdrawn: under the mean-of-runs rule
more runs raise false kills. See SPEC section 6.)

**Decision.** All three paid runs on cited, and both rootcause runs
(2026-10-15 and 2026-11-06), used `--runs 1`, and the README says so next to
every result.

**Alternatives considered and why rejected.** `--runs 2` for cited run 2:
rejected because the dry run estimated $5.40 against a $5 cap. `--runs 3`:
the reason for not using it on the other runs is not recorded beyond cost
caps of $5 per run.

**Consequences.** The 36% on cited run 3 is a first reading, not a settled
score. The two kills that rest on one regex grader are the most exposed.

**Evidence.** docs/dogfood.md ("Second paid run", "Third paid run"); README "Limits"; commit
3682244; reports under `docs/scores/`.

## 6. A promptfoo adapter that stages a copy and repairs mutants

**Context.** The only adapter that most teams could use was
`claude plugin eval`, and few teams use it. promptfoo is the most widely used
open eval config format. Third-party configs name providers that the person
who runs litmus may have no key for, and many configs keep their prompt
inline in the YAML.

**Decision.** The adapter copies the config and the files it references into
a staging directory, extracts inline prompts to files there, and can replace
the providers (`--provider`). The user's files are never changed. A mutant
that removes a template variable gets the variable back, and a mutant that
breaks a chat prompt or a nunjucks block is dropped. litmus uses promptfoo's
own pass or fail per row as the case score. A bundled Python provider runs
prompts through `claude -p`, so a run needs no API key.

**Alternatives considered and why rejected.**
- Mutate the config YAML in place. Rejected: line operators would also hit
  tests and assertions, and could make the YAML invalid.
- Count a mutant that drops `{{question}}` as a normal mutant. Rejected: the
  model then never sees its input, so nearly every case fails and the kill
  says nothing about the instructions.
- Use the share of passed assertions as the case score, as the old SPEC
  section 4.3 said. Rejected: promptfoo's pass rule already applies test
  thresholds and `weight: 0`, and a second rule would disagree with the
  runner the user trusts.

**Consequences.** The report's `suite.root` is a temporary path; the
original path is `suite.source`. A mutation run with `--provider` measures
the prompt on that provider, not on the config's own model. Code prompts and
code-generated tests are not supported.

**Evidence.** SPEC.md section 4.3; `litmus/adapters/promptfoo.py`;
`tests/test_promptfoo.py`; `litmus/demo/promptfoo-demo-recordings`.

## 7. Thin parts: cut, not kept as promises

**Context.** In 0.4.0 the goal is a tool that engineers other than the
author use. Four parts of the repository did not serve that goal. Each was
reviewed with one question: does a user outside this repository get value
from it today?

**Decision.**

| Part | Decision | Reason |
|---|---|---|
| `shelfie-substitution` adapter and its tests | Deleted | It ran only against one private app, so only the author could run it. It is in git history at `v0.3.0`. |
| npm package `litmus-skills` (`package.json`, `bin/install.js`) | Deleted | It was never published. `claude plugin install litmus@litmus` does the same job. Dependabot no longer watches npm. |
| `gemini-extension.json` | Deleted | It had no context file and no commands, so Gemini CLI loaded nothing from it. |
| `BUSINESS.md` | Deleted | Revenue plans, not something a user needs. |
| `vercel.json` | Kept | It disables Vercel deploys for this repository. Without it, a linked Vercel project builds every push. |
| `bin/litmus` | Kept | The Claude Code plugin puts `bin/` on the Bash tool's PATH; this wrapper is how `/litmus:mutate` finds the engine. |

**Alternatives considered and why rejected.**
- Keep the parts and mark them "experimental". Rejected: a marked part
  still costs CI time and reader attention, and it suggests support that
  does not exist.
- Publish the npm package. Rejected: a second installer for the same skill
  adds a release step and no capability.

**Consequences.** Claude Code CLI 2.1.337 warns in `claude plugin validate
--strict` that claude.ai refuses plugins with files in `bin/`. CI pins the
CLI to 2.1.330. Before that pin is removed, a person must decide: move the
wrapper out of `bin/` (and tell users to install the engine with pip), or
keep `bin/` and give up claude.ai plugin uploads.

**Evidence.** CHANGELOG.md 0.4.0 "Removed"; SPEC.md section 4.2;
`.github/workflows/ci.yml` (the CLI pin).
