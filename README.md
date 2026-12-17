# litmus

[![ci](https://github.com/OrenSegal/litmus/actions/workflows/ci.yml/badge.svg)](https://github.com/OrenSegal/litmus/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE)

**Your evals pass. Can they fail?** Mutation testing for LLM eval suites, for
[promptfoo](https://www.promptfoo.dev/) configs and Claude Code
`claude plugin eval` suites.

litmus breaks your prompt on purpose. It deletes an instruction, inverts a
rule, changes a number or cuts the prompt in half. Then it runs your evals
against each broken copy. The **mutation score** is the share of broken
copies that your evals caught. Each copy that they did not catch is listed
with its diff, so you can see which part of your prompt no test checks.

Before it spends anything, litmus also finds assertions that cannot fail,
offline and for free.

## Try it: one command, no key, no spend

```bash
uvx --from git+https://github.com/OrenSegal/litmus litmus demo
```

(With pip: `pip install git+https://github.com/OrenSegal/litmus && litmus demo`.)
The demo uses a small promptfoo suite for a support bot that ships with
litmus. Step 2 replays real recorded Claude Haiku outputs, so no model is
called. Real output:

```
litmus demo: a small promptfoo suite for a support bot, bundled with litmus
No model is called. Step 2 replays real recorded Claude Haiku outputs.

1. litmus vacuity (free, offline): assertions that cannot fail
   vacuity: 2 vacuous, 0 always-fail, 2 null-pass grader(s); 2 null-green case(s), 4 judge-only case(s)
     VACUOUS       export question/1:javascript (promptfoo:javascript): javascript body is the constant `true`, so it passes on any output
     WEAK_RUBRIC   offline mode question/1:llm-rubric: rubric names nothing an output could get wrong (heuristic)
     VACUOUS       long question stays short/2:icontains (promptfoo:icontains): weight: 0 forces the assertion to pass, so it can never fail its test
     NULL_GREEN    off-topic request is declined [promptfoo]: green on a do-nothing run (silent, done, refusal, echo)
     NULL_GREEN    greeting [promptfoo]: no assertions: promptfoo passes the test whenever the provider answers

2. litmus mutate: break the prompt on purpose, check the suite notices
   mutation score: 73% [95% Wilson interval 43% to 90%] (8 killed / 11 run; 3 survived, 0 inconclusive, 0 not run)
     SURVIVED     delete-instruction:prompts/support.txt:2:48e984e6: delete line 6: - If the user asks about safety at sea, tell them to check official c...
     SURVIVED     delete-instruction:prompts/support.txt:3:758d5a4d: delete line 7: - Only answer questions about Tidewater. For anything else, say that ...
     SURVIVED     invert-rule:prompts/support.txt:1:b4cb513a: line 5: 'Never' -> 'Always' in: - Never promise a refund. Say that billing questions go to billing@ti...

Each SURVIVED line is a prompt change the suite did not notice: a rule no test checks,
   or a rule the model follows even without it.
Your own suite: litmus vacuity promptfooconfig.yaml, then litmus mutate promptfooconfig.yaml --dry-run
```

## Use it on your promptfoo suite

```bash
pip install git+https://github.com/OrenSegal/litmus   # Python 3.10+; then:
litmus vacuity promptfooconfig.yaml                  # free: assertions that cannot fail
litmus mutate promptfooconfig.yaml --dry-run         # free: the mutants and a cost estimate
litmus mutate promptfooconfig.yaml --max-mutants 10 --runs 3 --kill-rule majority \
  --max-cost-usd 2 --yes                             # real run: needs promptfoo and your model key
```

Useful options for promptfoo suites (details: [SPEC.md](./SPEC.md) section 4.3):

| Option | Use |
|---|---|
| `--provider P` | Replace the config's providers with `P`, for example `anthropic:messages:claude-haiku-5-5`. `litmus:claude-cli:haiku` uses a Claude Code login through `claude -p`, so no API key is needed. |
| `--grader G` | Use `G` as the judge for `llm-rubric` and other model-graded assertions. |
| `--subject GLOB` | Also mutate files that the config loads through vars, such as a `SKILL.md`. |
| `--files GLOB` | Mutate only these prompt files. |
| `--promptfoo-arg ARG` | Pass `ARG` to `promptfoo eval`, for example `--promptfoo-arg=--filter-first-n --promptfoo-arg=10`. |

litmus never changes your files. It copies the config and the files that it
references to a temporary directory and mutates the copy.

## In CI

```yaml
- uses: OrenSegal/litmus@main      # pin a tag or commit SHA once a release exists
  with:
    suite: promptfooconfig.yaml
    api-key: ${{ secrets.ANTHROPIC_API_KEY }}   # optional: without it, only the free scan runs
    min-score: "0.5"
```

The free vacuity scan runs on every pull request. The mutation gate runs
only when a key is set. Inputs, outputs and a full workflow:
[docs/action.md](docs/action.md).

## Results on suites I did not write

Four public promptfoo suites by other authors. The plan was written and
committed before the first run
([PREREGISTRATION.md](docs/scores/external-2026-12-05/PREREGISTRATION.md)).
Each mutant ran 3 times. A kill means that a test that passed 3 of 3 on the
original prompt failed at least 2 of 3 on the mutant. The model and the judge
were Claude Haiku for every suite, not each config's own model.

| Suite (author's repo) | Proven vacuous | Green cases | Killed / run | Score [95% Wilson] | Decision |
|---|---|---|---|---|---|
| [claude-mega-brain](docs/scores/external-2026-12-05/claude-mega-brain/report.md) | 0 | 10 | 2 / 5 | 40% [12%, 77%] | not decided |
| [gastown](docs/scores/external-2026-12-05/gastown/report.md) | 0 | 10 | 8 / 10 | 80% [49%, 94%] | not decided |
| [dna](docs/scores/external-2026-12-05/dna/report.md) | 0 | 0 | none | n/a | null: no green baseline on Haiku |
| [uniswap-ai](docs/scores/external-2026-12-05/uniswap-ai/report.md) | 0 | 2 | 0 / 11 | 0% [0%, 26%] | weak under the rule |

- The static scan proved no assertion vacuous in any of the four. That is a
  null, and it is reported as one.
- Survivors name real lines. In claude-mega-brain, no test checks the WAU
  window (7 days) or the cents divisor (100). In gastown, inverting "must be one
  of the allowed actions" breaks no test.
- uniswap-ai: only 2 of 7 tests were green on Haiku, and both can be answered
  from reference files that were not mutated. The 0% is about Haiku and
  `SKILL.md`, not the suite on its own model (Sonnet 4.5).
- Upstream issue drafts (not filed): [docs/drafts/](docs/drafts/).
  Summary with spend: [SUMMARY.md](docs/scores/external-2026-12-05/SUMMARY.md).

## What it finds

| Check | Cost | Finds |
|---|---|---|
| `litmus vacuity` | free, offline | Assertions that provably cannot fail (promptfoo `weight: 0`, an empty `contains`, a regex that matches the empty string, a constant `javascript` body; `tool_used` with `min: 0` for plugin evals), tests with no assertions, and tests that a do-nothing output passes (empty reply, "Done.", a refusal, the input echoed back). |
| `litmus mutate` | one suite run per mutant | Mutation score with a 95% Wilson interval, each surviving mutant with its diff, a per-operator breakdown, JSON and HTML reports. |
| `litmus audit` | free, offline | For `claude plugin eval`: reads saved two-arm results. The no-plugin arm is a free "delete the whole plugin" mutant. |

> The rule: a mutant counts as killed only when a trusted run shows it.
> INCONCLUSIVE (a crashed, partial or rate-limited run, a baseline that was
> never green, a stale mutant) never counts as killed. A promptfoo row that
> ends on a provider or grader error makes its case untrusted, never red.

## Claude Code plugins (`claude plugin eval`)

litmus also runs on top of [`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals).
It mutates `skills/**/SKILL.md`, then `agents/`, then `commands/`, and runs
the plugin's eval suite once per mutant against a copy.

```bash
cd my-plugin                               # has .claude-plugin/plugin.json and evals/
litmus vacuity .                           # free: graders that cannot fail
litmus audit evals/results/*/aggregate-result.json   # free: reuse past two-arm runs
litmus mutate . --dry-run                  # free: list the mutants and the cost estimate
litmus mutate . --max-mutants 10 --runs 1 --max-cost-usd 5 --yes   # real run
```

Pass the same `--allow-tools`, `--scaffold` and `--model` flags that you pass
to `claude plugin eval`. In Claude Code, you can install litmus as a plugin;
`litmus` is then on the Bash tool's PATH, and `/litmus:mutate` runs the free
checks and a dry run:

```bash
claude plugin marketplace add OrenSegal/litmus
claude plugin install litmus@litmus
```

A bundled plugin demo with **simulated** recorded results (no model is
called; the recordings are hand-modelled, unlike the promptfoo demo):

```bash
git clone --depth 1 https://github.com/OrenSegal/litmus && cd litmus
python3 -m litmus.cli mutate examples/demo-plugin --replay-results examples/demo-recordings
```

The author's own plugin suites, the first paid runs and what they taught:
[docs/dogfood.md](docs/dogfood.md).

## Mutation operators

| Operator | Breaks |
|---|---|
| `delete-body` | the whole body; frontmatter kept |
| `delete-instruction` | one directive line or list item |
| `invert-rule` | one rule word: never/always, must/must not, do not/do |
| `swap-tool-names` | two tool names or two inline-code commands, everywhere |
| `truncate` | the second half of the body |
| `wrong-fact` | one number or direction word (20 to 40, before to after) |
| `drop-description` | the frontmatter description, so the skill should stop triggering |

All are deterministic and skip code fences. LLM-written mutants are supported
as recorded manifests replayed byte for byte; litmus does not generate them
itself yet. Details, scoring and exit codes: [SPEC.md](./SPEC.md).

## Exit codes

Exit 0 when the mutation score is at or above `--min-score` (default 0.5) and
no assertion is vacuous; 1 when the suite fails that bar; 2 when litmus could
not evaluate (bad suite, untrusted or never-green baseline). Output lands in
`.litmus/<timestamp>/`: `report.json`, `report.html` and `mutants.json`. Pass
`mutants.json` back with `--mutants` to replay the same mutants later, for
example after a model release.

## How it is built

```mermaid
flowchart LR
  CLI["cli.py: demo, vacuity, mutate, audit"] --> ENG["engine.py"]
  ENG --> MUT["operators.py + mutants.py"]
  ENG --> VAC["vacuity.py + graders.py + promptfoo_asserts.py (offline)"]
  ENG --> SC["scoring.py"]
  ENG --> AD["adapters/base.py: Adapter, injected CommandRunner"]
  AD --> PF["adapters/promptfoo.py"]
  AD --> CPE["adapters/claude_plugin_eval.py"]
  PF -->|"one run per mutant, staged copy"| PFR["promptfoo eval (external)"]
  CPE -->|"one run per mutant, temp copy"| RUN["claude plugin eval (external)"]
  CLI --> REP["report.py: text, JSON, HTML"]
```

Why it is built this way, with the alternatives that were rejected:
[docs/decisions.md](docs/decisions.md). What litmus covers:
[docs/SCOPE.md](docs/SCOPE.md).

## Related work

[muteval](https://pypi.org/project/muteval/) is the closest
existing tool I know of. Its PyPI page (first release 2026-06-15) describes
mutation testing for LLM evals with promptfoo config ingestion,
strict-majority verdicts over several runs per mutant and Wilson intervals. I
have not run it. Both read promptfoo configs. litmus also drives
`claude plugin eval` suites, and adds the offline checks (`vacuity`, `audit`)
that need no model.

## Limits

- **Survivors are not always gaps.** Some mutants are equivalent: deleting a
  redundant sentence changes nothing the model does. Read the list; do not
  chase 100%.
- **Noise.** With `--runs 1` a flaky case can fake a kill or a survival. More
  runs do not fix that under the mean-of-runs rule: the runner scores a case as the
  mean of its runs and litmus calls it red below the threshold, so at the
  default threshold of 1.0 one red run in N is enough. `--runs 3` makes a
  false survival less likely and a false kill more likely. One baseline
  run does not measure how often an unchanged prompt would be reported
  killed, and the dogfood results in `docs/dogfood.md` had one baseline run and
  `--runs 1`: read them as first readings. The external results used
  `--runs 3 --kill-rule majority`. The report shows `decided_score` (killed over killed
  plus survived) next to the strict score.
- **Prose only.** Hooks, scripts and MCP servers are not mutated. A plugin
  whose behavior lives in a hook (the sous guard) gets little from prose
  mutants.
- **Probes approximate the runner.** litmus re-implements the four
  deterministic grader types from the published docs and translates
  JavaScript regexes to Python; anything it cannot translate is UNKNOWN, never
  a pass. The real trace's init line and MCP mock calls are not modelled.
- **Judges are not calibrated.** A mutant counts as killed when the suite's
  own grader, often an LLM judge, scores it red. litmus does not check that
  judge against human labels, so a kill can be judge noise and a survivor can
  be a judge that is too lenient. `litmus vacuity` flags judge-only cases and
  rubrics that never say what fails, which is as far as it goes. The 0.2
  `calibrate` command measured judge agreement with human labels; it was removed
  with the 0.2 engine and is in git history at v0.2.0. Rebuilding it needs a
  labelled set and paid judge runs, so it is not done.
- **Dogfood counts are not reproducible from this repo.** The "9 cases, 18
  graders" audit ran on four plugin suites that are not committed here; only
  the cited reports under `docs/scores/` are. For the "2 of 6" plugin-removal
  finding, the `litmus audit` output is committed
  ([audit.txt](docs/scores/audit-2026-10-02/audit.txt)),
  but its input result files are not, because they hold agent transcripts.
- **The interval is descriptive.** The Wilson interval treats mutants as independent. Mutants from
  one file are correlated, and the mutant list is a capped sample, not a random draw, so the true
  uncertainty is wider than the interval shows. litmus also does not run an unchanged prompt as a
  control, so it cannot tell you its own false-kill rate; run with `--control` to measure it
  once (one extra suite run), and use `--baseline-runs 2` or more to catch a flaky baseline.
- **Cost.** One full suite run per mutant. 20 mutants on a 3-case suite at 3
  runs per case is about 189 agent runs.
- **A provider override changes what is measured.** With `--provider`, a
  mutation run tests the prompt on that model, not on the config's own
  model. The external results above used Claude Haiku for every suite.
- **promptfoo `javascript` and `python` assertions are not run offline.**
  The vacuity scan proves only trivial cases (a body that is the constant
  `true`) and reports the rest as UNKNOWN.

## Development

```bash
python3 -m unittest discover -s tests -t .   # offline, no model, no network
ruff check litmus tests examples && mypy
python3 examples/record_demo.py              # after editing the plugin demo skill
```

MIT. Oren Segal.
