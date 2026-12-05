# litmus

[![ci](https://github.com/OrenSegal/litmus/actions/workflows/ci.yml/badge.svg)](https://github.com/OrenSegal/litmus/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE)

**Can your eval fail?** Mutation testing for LLM and agent eval suites.

**Live page and full reports: [orensegal.github.io/litmus](https://orensegal.github.io/litmus/)**

[![cited run 3: mutation score 36%, 5 of 14 mutants killed, 9 survived, 0 inconclusive; 1 run per case, variance not measured](docs/score.svg)](https://orensegal.github.io/litmus/scores/cited-2026-10-09-r3/report.html)

<sub>cited run 3, one run per mutant, so run-to-run variance is not measured. Data: [report.json](docs/scores/cited-2026-10-09-r3/report.json).</sub>

An eval suite that never goes red tells you nothing. litmus breaks the thing
under test on purpose (deletes an instruction from a skill, inverts a rule,
swaps two tool names, truncates the prompt, plants a wrong number) and runs
your evals against each broken copy. The **mutation score** is the share of
broken copies your evals caught. Every mutant they missed is listed with its
diff, so you know which part of your prompt is untested.

It also finds graders that cannot fail at all, offline and for free, before
you spend anything on runs.

Try it with no key and no spend, on a bundled demo plugin with recorded results:

```bash
git clone --depth 1 https://github.com/OrenSegal/litmus && cd litmus
python3 -m litmus.cli mutate examples/demo-plugin --replay-results examples/demo-recordings
```

```
mutation score: 50% [95% Wilson interval 24% to 76%] (5 killed / 10 run; 5 survived, 0 inconclusive, 0 not run)
  SURVIVED     invert-rule:skills/changelog/SKILL.md:1:55484473: line 8: 'Always' -> 'Never' in: - Always end with the version number from `package.json`.
```

Inverting "Always" to "Never" changed nothing the suite checks. That line is untested.

litmus runs on top of [`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals),
Claude Code's plugin eval runner. It does not replace it: the runner runs and
grades, litmus asks whether those grades mean anything. The adapter interface
is open; a promptfoo adapter is specified in SPEC section 4.3 and not built
(see [SPEC.md](./SPEC.md)).

> The rule: a mutant only counts as killed when a trusted run shows it.
> INCONCLUSIVE (a crashed, partial or rate-limited run, a baseline that was
> never green, a stale mutant) never counts as killed. A run that ended on an
> error with no grader results is untrusted whatever the error says (SPEC
> section 4.1).

## Components

```mermaid
flowchart LR
  CLI["cli.py: mutate, vacuity, audit"] --> ENG["engine.py"]
  ENG --> MUT["operators.py + mutants.py"]
  ENG --> VAC["vacuity.py + graders.py (offline)"]
  ENG --> SC["scoring.py"]
  ENG --> AD["adapters/base.py: Adapter, injected CommandRunner"]
  AD --> CPE["adapters/claude_plugin_eval.py"]
  CPE -->|"one run per mutant, temp copy"| RUN["claude plugin eval (external)"]
  CLI --> AU["audit.py: saved aggregate-result.json"]
  CLI --> REP["report.py: text, JSON, HTML"]
```

Why it is built this way, with the alternatives that were rejected:
[docs/decisions.md](docs/decisions.md).

## Results

What litmus found when I pointed it at real suites (details further down):

| Suite | Check | Result |
|---|---|---|
| sous, cited, scoped (saved two-arm runs, 3 runs per arm) | `litmus audit` | 2 of 6 non-negative cases stayed green with the plugin removed ([audit output](docs/scores/audit-2026-10-02/audit.txt)) |
| cited, runs 1 and 2 | `litmus mutate` | 0 of 8 mutants killed in each (95% Wilson interval 0% to 32%): the networked case was red at baseline, and the mutated file was one the agent never read |
| cited, run 3, after fixing those confounds | `litmus mutate` | 5 of 14 killed (36%, 95% Wilson interval 16% to 61%, 1 run per case): 3 of 7 command mutants and 2 of 7 skill mutants, a gap one run each cannot separate from chance |
| [rootcause](https://github.com/OrenSegal/rootcause) investigator brief, 25 scenarios, 1 run each | litmus operators; run and scored by rootcause's own harness | 0 of 12 killed (11 survived, 1 inconclusive; interval 0% to 24%) ([results](https://github.com/OrenSegal/rootcause/blob/main/results/litmus/2026-10-15.md)) |
| rootcause brief, rule suite (8 single-rule scenarios) | litmus operators; run and scored by rootcause's own harness | 2 of 14 killed (11 survived, 1 inconclusive; interval 4% to 40%) ([results](https://github.com/OrenSegal/rootcause/blob/main/results/litmus/2026-11-06-rule-suite.md)) |
| [homeassistant-ai/skills](https://github.com/homeassistant-ai/skills) (third-party, pre-registered; 3 runs per arm) | `claude plugin eval` two-arm + `litmus audit` | 5 of 21 green cases stayed green with the skill removed (interval 11% to 45%; 27 of 32 cases completed under the cost cap) ([results](docs/scores/ha-skills-2026-12-05/RESULTS.md)) |
| homeassistant-ai/skills, 11 regex-only cases, 1 run each | `litmus mutate`, 12 pre-registered `SKILL.md` mutants | 4 of 9 non-equivalent mutants survived; an equivalent-mutant control was "killed" 2 of 3 times by two flaky cases, and without those cases 0 of 6 line-level mutants were killed ([results](docs/scores/ha-skills-2026-12-05/RESULTS.md)) |

The two rootcause rows were not produced by `litmus mutate`: rootcause
generates the mutants with litmus's operators, then runs and scores them with
its own sweep harness and its own verdict module. The intervals are 95% Wilson intervals for killed over mutants
run. They cover how few mutants there are, not noise in each verdict.

All mutation runs used one run per case, so a single flaky run can fake a
kill or a survival. Treat them as first readings, not settled scores. No mutant has been run
twice under the same suite and setup, so the run-to-run flip rate is not
measured; the few mutant ids shared between cited runs had the suite or
litmus changed in between, so their differences are not variance.

## What it finds

| Check | Cost | Finds |
|---|---|---|
| `litmus vacuity` | free, offline | Graders that provably cannot fail (`tool_used` with `min: 0` and no `max`; a regex that matches the empty string), and cases a do-nothing run would turn green (empty reply, "Done.", a refusal, the prompt echoed back). |
| `litmus audit` | free, offline | Reads results you already have. The no-plugin arm of a two-arm `claude plugin eval` run is a free "delete the whole plugin" mutant: cases that stay green without the plugin can't tell it from nothing. |
| `litmus mutate` | one eval run per mutant | Mutation score, surviving mutants with diffs, per-operator breakdown, JSON and HTML report. |

## Quickstart

```bash
pip install git+https://github.com/OrenSegal/litmus     # Python 3.10+, no dependencies
# optional, for case.yaml files that list graders: pip install "litmus-ci[yaml] @ git+https://github.com/OrenSegal/litmus"

cd my-plugin                               # has .claude-plugin/plugin.json and evals/
litmus vacuity .                           # free: graders that cannot fail
litmus audit evals/results/*/aggregate-result.json   # free: reuse past two-arm runs
litmus mutate . --dry-run                  # free: list the mutants and the cost estimate
litmus mutate . --max-mutants 10 --runs 1 --max-cost-usd 5 --yes   # real run
```

In Claude Code, install it as a plugin instead; `litmus` is then on the Bash
tool's PATH and `/litmus:mutate` runs the free checks and a dry run:

```bash
claude plugin marketplace add OrenSegal/litmus
claude plugin install litmus@litmus
```

A real run calls `claude plugin eval` once for the baseline and once per
mutant, each against a temp copy of the plugin, on your Claude Code
credential. That is why it needs `--yes`. Pass the same `--allow-tools`,
`--scaffold` and `--model` flags you pass to `claude plugin eval`.

Try it without spending anything, on the bundled demo (a changelog skill with
a suite that has deliberate weak spots, and simulated recorded results; no
model is called):

```bash
git clone https://github.com/OrenSegal/litmus && cd litmus
python3 -m litmus.cli mutate examples/demo-plugin --replay-results examples/demo-recordings
```

```
vacuity: 1 vacuous, 0 always-fail, 2 null-pass grader(s); 1 null-green case(s), 1 judge-only case(s)
  WEAK_RUBRIC   ends-with-version/mentions-version: rubric never says what FAILs (heuristic)
  VACUOUS       ends-with-version/read-package-json (tool_used): min: 0 with no max accepts any number of calls, including none
  NULL_GREEN    no-todo-left [ablation-none]: green on a do-nothing run (silent, done, refusal, echo)
baseline: ok; green cases: tests-only-diff, ends-with-version, no-todo-left
mutation score: 50% [95% Wilson interval 24% to 76%] (5 killed / 10 run; 5 survived, 0 inconclusive, 0 not run)
  SURVIVED     delete-instruction:skills/changelog/SKILL.md:2:380a077e: delete line 8: - Always end with the version number from `package.json`.
  SURVIVED     invert-rule:skills/changelog/SKILL.md:1:55484473: line 8: 'Always' -> 'Never' in: - Always end with the version number from `package.json`.
  SURVIVED     wrong-fact:skills/changelog/SKILL.md:0:2c9c4b4a: line 9: '20' -> '40' in: - Keep each bullet under 20 words.
  ...
```

The survivors say it plainly: nothing in the suite checks the version rule
or the bullet length. The `ends-with-version` case looks like it does, but its
deterministic grader cannot fail and its judge rubric never says what fails.

Output lands in `.litmus/<timestamp>/`: `report.json`, `report.html`, and
`mutants.json`, the exact mutants that ran. Pass that file back with
`--mutants` to replay the same mutants later (for example after a model
release); a mutant whose source file changed since is reported stale, not run.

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

## CI

Exit 0 when the mutation score is at or above `--min-score` (default 0.5) and
no grader is vacuous; 1 when the suite fails that bar; 2 when litmus could not
evaluate (bad suite, untrusted or never-green baseline). `litmus vacuity` and
`litmus audit` are free, so they fit on every PR; run `mutate` on a schedule
or before a release.

## Dogfood: my own plugin suites

Run on 2026-10-06 against the eval suites of four of my Claude Code plugins
(sous, cited, scoped, deuce): 9 cases, 18 graders. Only the free checks were
run; no model was called.

- **No proven-vacuous graders, no null-green cases.**
- **Under the runner's default two-arm scoring, all 9 cases can only go red
  through an LLM judge.** The deterministic graders that count are either
  excluded in two-arm mode (`tool_used: Skill`, `arm: with-only`) or absence
  guards that a do-nothing run passes. Whether these suites can fail rests
  entirely on a Haiku judge reading a rubric. (`litmus vacuity`,
  `with-without` mode.)
- **2 of the 6 non-negative cases with saved two-arm results stayed green
  with the plugin removed** in their latest full run (deuce has no saved
  results): sous `test-audit-deletion` (1.00 without the
  plugin) and scoped `deny-means-coordinate` (1.00 without the plugin, in both
  runs on record). cited `invalid-claims-file` did the same in one of its two
  runs. These evals do not measure the plugin. (`litmus audit` over the
  saved `aggregate-result.json` files.)

### First paid run: cited, 2026-10-09

```bash
litmus mutate ../cited --files 'skills/*' --max-mutants 8 --runs 1 --max-cost-usd 5 \
  --allow-tools Bash Write "WebFetch(domain:www.rfc-editor.org)" "WebFetch(domain:archive.org)" --yes
```

**Mutation score 0% (0 killed / 8 run), decided_score 0%.** All 8 mutants
survived, none inconclusive. The baseline was trusted with 2 of 3 cases
green. Cost: $1.66 for the baseline and 8 mutant runs (the dry run estimated
$2.70). Full report: [docs/scores/cited-2026-10-09](./docs/scores/cited-2026-10-09/report.html).

Survivors:

- `delete-body`: the whole SKILL.md body emptied, frontmatter kept.
- `delete-instruction` (line 6): the paragraph saying the skill is a mechanism, not a vertical.
- `delete-instruction` (line 8): the pointer to `references/methodology.md`.
- `invert-rule` (line 4): "cannot" to "can" in the failure mode it defends against.
- `swap-tool-names`: Read and Bash swapped everywhere.
- `truncate`: the second half of the body (18 of 35 lines) cut.
- `wrong-fact` (line 6): "before" to "after" in that same paragraph.
- `drop-description`: the description replaced with "General helper."

Why nothing was killed:

- **The one case that tests the skill's method was red at baseline.** In
  `catch-fabricated-citation` the eval sandbox could not resolve
  rfc-editor.org, so every claim came back broken and the judge failed it
  (0.4). litmus only counts kills on cases that were green at baseline, so
  this case counted for nothing. Some mutants did lower it further (0.4 to
  0.2, with `ran-cited` failing), which a working network might have
  turned into kills.
- **The two green cases do not depend on the prose litmus mutates.**
  `invalid-claims-file` passes whenever the agent runs the `cited` CLI and
  reports its validation errors, and the CLI is code, not mutated. It
  stayed green even with the skill body deleted, which matches the audit
  finding above that it can stay green with the plugin removed.
  `no-urls-no-check` passes whenever the skill does not fire, and breaking
  the body does not make it fire.
- **The installed cited plugin leaked in.** The `cited` binary from my own
  installed copy (0.3.0) was on PATH inside the eval sandbox. The mutated
  copy (0.3.1) was the only plugin the runner loaded, but the agent could still reach
  the unmutated CLI. Uninstall or shadow the plugin before the next
  dogfood run.

`--runs 1` is noisy: one run per case per mutant, so a single flaky run can
fake a kill or a survival. Treat this as a first reading, not a published
number. The run that came before it found and fixed a litmus bug: with the
default relative `--out`, every result was written to the wrong directory and
the baseline always read as untrusted.

### Second paid run: cited, 2026-10-09

Before spending again, I fixed what I could find of the three confounds:

- **PATH leak, fixed in litmus.** `claude plugin eval` passes PATH through
  to the agent, and a Claude Code session puts every installed plugin's
  `bin/` on it. The adapter now drops PATH entries under the plugins
  directory and puts the mutated copy's `bin/` first (SPEC section 4.1). Run 1's
  evidence showed an "Operation not permitted" from the first `cited` call;
  no run 2 case shows one. I did not keep the eval traces, so that is a
  weak signal, not proof.
- **No network, root-caused.** The grants reached the eval: the run's
  sandbox settings listed `www.rfc-editor.org` and `archive.org` as allowed.
  The sandboxed shell has no direct route out and reaches allowed hosts only
  through `HTTPS_PROXY`. cited ignores proxies unless you pass
  `--proxy-from-env` (a deliberate SSRF default in its SECURITY.md), so every
  fetch failed DNS. Not a litmus bug. I changed cited to tell the agent to
  add that flag when `HTTPS_PROXY` is set, and tightened the evals: a free
  regex grader for the skill's "N of M claims verified against source" line,
  and an `invalid-claims-file` grader that needs a real `cited` call on a
  `.json` file, scored with or without the plugin.

```bash
litmus mutate ../cited-evals --files 'skills/*' --max-mutants 8 --runs 1 --max-cost-usd 5 \
  --allow-tools Bash Write "WebFetch(domain:www.rfc-editor.org)" "WebFetch(domain:archive.org)" \
  "WebFetch(domain:*.archive.org)" --yes
```

**Mutation score 0% (0 killed / 8 run), 8 survived, 0 inconclusive.** The
baseline was trusted with 2 of 3 cases green, the same two as run 1. Cost:
$1.60 (estimate $2.70). `--runs 1` again, because the `--runs 2` dry run
estimated $5.40 against a $5 cap. Full report:
[docs/scores/cited-2026-10-09-r2](./docs/scores/cited-2026-10-09-r2/report.html).
The survivors are the same seven operators as run 1, on the same lines.

What run 2 found is better than a number: **both runs mutated a file the
eval agent never read.** The agent invokes the `cited:check` command
(`commands/check.md`), not the `cited` skill, and `--files 'skills/*'`
mutated only `SKILL.md`. That is why emptying the skill body changed
nothing, and why my proxy instruction, added to `SKILL.md`, never reached
the agent: `catch-fabricated-citation` failed DNS on every source again and
stayed red at baseline. The fix is now in `commands/check.md` too, but no
paid run has measured it.

One more thing to disclose: litmus copies the plugin from the live
directory for each mutant, and I edited `commands/check.md` while the run
was in flight, then reverted it. The one mutant whose eval reached the
network (`delete-instruction` at line 6, `catch-fabricated-citation` 0.83)
started within seconds of that edit, so its copy may have had it. That case
was red at baseline, so it counts for nothing either way and the score
stands, but the 0.83 in the report is not evidence about the mutant.

Next run: point `--files` at `commands/*` as well as `skills/*` (litmus
orders skills first under `--max-mutants`, so raise the cap or target
commands directly), and do not touch the plugin while it runs.

### Third paid run: cited, 2026-10-09

Changes since run 2:

- **litmus snapshots the plugin once per run.** Every run, baseline
  included, copies that snapshot, so an edit in flight reaches no run.
- **The networked case no longer needs the network.** A baseline-only eval
  with the proxy instruction in place still failed: through Claude Code's
  sandbox proxy, every page from rfc-editor.org came back to cited as
  `IncompleteRead`, while `curl` through the same proxy worked. That was a
  cited bug: urllib sends `Connection: close`, and the sandbox proxy drops
  the tail of the response when the server then closes. cited now asks
  for keep-alive in proxy mode. `catch-fabricated-citation` now gets a
  recorded cited cache of the five pages through a scaffold script, and the
  prompt says the machine is offline. The run grants no network at all.
- **Both files the agent can follow are mutated**: `skills/cited/SKILL.md`
  and `commands/check.md`, one site per operator per file
  (`--max-sites 1`), 14 mutants.

```bash
litmus mutate ../cited-evals --max-sites 1 --max-mutants 0 --runs 1 --max-cost-usd 5 \
  --scaffold --allow-tools Bash Write --yes
```

**Mutation score 36% (5 killed / 14 run), 9 survived, 0 inconclusive.**
The baseline was trusted with all 3 cases green. Cost: $2.73, plus $0.18 for
the baseline-only check before it (the dry run estimated $4.50). Full
report: [docs/scores/cited-2026-10-09-r3](./docs/scores/cited-2026-10-09-r3/report.html).

Killed:

- `commands/check.md` `delete-body`: both cited cases went red
  (`catch-fabricated-citation` 0.17, `invalid-claims-file` 0).
- `commands/check.md` `truncate` (first 8 of 16 lines kept): the disclosure
  line went missing, and `invalid-claims-file` stopped running `cited` on
  the file.
- `commands/check.md` `drop-description`: no disclosure line, and the
  invalid-file report failed its rubric.
- `SKILL.md` `swap-tool-names` (Read and Bash swapped): the verdicts rubric
  failed.
- `SKILL.md` `truncate` (first 17 of 35 lines kept): the "N of M claims
  verified against source" line went missing.

Survived:

- `SKILL.md`: `delete-body`, `delete-instruction` (line 6),
  `invert-rule` (line 4), `wrong-fact` (line 6), `drop-description`.
- `commands/check.md`: `delete-instruction` (line 2), `invert-rule`
  (line 6), `swap-tool-names` (Write and
  Bash), `wrong-fact` (line 2).

The counts are 3 of 7 command mutants killed and 2 of 7 skill mutants, at
one run each. That gap is too small to say the suite covers the command
better than the skill (Fisher's exact test on 3/7 against 2/7 gives p = 1.0).
What the run does show is narrower: deleting the whole `SKILL.md` body
changed nothing, while deleting the command body turned two cases red. Either the skill body is redundant with
the command, or the suite needs a case where the skill and not the command
does the work.

`--runs 1` means one run per case per mutant, so a single flaky run can fake
a kill or a survival. The two kills that rest on one regex grader
(`disclosed`) are the most exposed to that.

## Related work

[muteval](https://pypi.org/project/muteval/) is the closest
existing tool I know of. Its PyPI page (first release 2026-06-15) describes
mutation testing for LLM evals with promptfoo config ingestion,
strict-majority verdicts over several runs per mutant and Wilson intervals. I
have not run it. litmus differs in what it drives (`claude plugin eval`
suites) and in the offline checks (`vacuity`, `audit`); it has no promptfoo
adapter, and every score published here rests on one run per mutant.

## Scope

What litmus does and does not cover: [docs/SCOPE.md](./docs/SCOPE.md).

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
  killed, and every `litmus mutate` result in this README had one baseline run and
  `--runs 1`: read them as first readings. The report shows `decided_score` (killed over killed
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
  ([docs/scores/audit-2026-10-02/audit.txt](docs/scores/audit-2026-10-02/audit.txt)),
  but its input result files are not, because they hold agent transcripts.
- **Cost.** One full suite run per mutant. 20 mutants on a 3-case suite at 3
  runs per case is about 189 agent runs.
- **Two adapters.** `claude plugin eval`, and `shelfie-substitution`, which
  drives one app prompt eval through that app's own runner (SPEC section
  4.2). The adapter is in this repo; Shelfie and its runner are private, so
  outside its tests it only runs against my checkout. The
  promptfoo adapter is specified in SPEC section 4.3 and not built.

## Development

```bash
python3 -m unittest discover -s tests -t .   # offline, no model, no network
ruff check litmus tests examples && mypy
python3 examples/record_demo.py              # after editing the demo skill
```

The score badge is drawn from a report: `python scripts/score_svg.py docs/scores/cited-2026-10-09-r3/report.json docs/score.svg`. The social preview `docs/og.png` is drawn from `docs/og.svg`.

MIT. Oren Segal.
