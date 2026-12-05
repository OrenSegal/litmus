# Dogfood: litmus on the author's own suites

These runs came before litmus had a promptfoo adapter. All are on suites that the litmus author wrote, so they are weak evidence. The results on third-party suites are in [docs/scores/external-2026-12-05](scores/external-2026-12-05/SUMMARY.md).

What litmus found when I pointed it at real suites (details further down):

| Suite | Check | Result |
|---|---|---|
| sous, cited, scoped (saved two-arm runs, 3 runs per arm) | `litmus audit` | 2 of 6 non-negative cases stayed green with the plugin removed ([audit output](scores/audit-2026-10-02/audit.txt)) |
| cited, runs 1 and 2 | `litmus mutate` | 0 of 8 mutants killed in each (95% Wilson interval 0% to 32%): the networked case was red at baseline, and the mutated file was one the agent never read |
| cited, run 3, after fixing those confounds | `litmus mutate` | 5 of 14 killed (36%, 95% Wilson interval 16% to 61%, 1 run per case): 3 of 7 command mutants and 2 of 7 skill mutants, a gap one run each cannot separate from chance |
| [rootcause](https://github.com/OrenSegal/rootcause) investigator brief, 25 scenarios, 1 run each | litmus operators; run and scored by rootcause's own harness | 0 of 12 killed (11 survived, 1 inconclusive; interval 0% to 24%) ([results](https://github.com/OrenSegal/rootcause/blob/main/results/litmus/2026-10-15.md)) |
| rootcause brief, rule suite (8 single-rule scenarios) | litmus operators; run and scored by rootcause's own harness | 2 of 14 killed (11 survived, 1 inconclusive; interval 4% to 40%) ([results](https://github.com/OrenSegal/rootcause/blob/main/results/litmus/2026-11-06-rule-suite.md)) |

The two rootcause rows were not produced by `litmus mutate`: rootcause
generates the mutants with litmus's operators, then runs and scores them with
its own sweep harness and its own verdict module. The intervals are 95% Wilson intervals for killed over mutants
run. They cover how few mutants there are, not noise in each verdict.

All mutation runs used one run per case, so a single flaky run can fake a
kill or a survival. Treat them as first readings, not settled scores. No mutant has been run
twice under the same suite and setup, so the run-to-run flip rate is not
measured; the few mutant ids shared between cited runs had the suite or
litmus changed in between, so their differences are not variance.


## Free checks on four plugin suites, 2026-10-06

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
$2.70). Full report: [docs/scores/cited-2026-10-09](scores/cited-2026-10-09/report.html).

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
[docs/scores/cited-2026-10-09-r2](scores/cited-2026-10-09-r2/report.html).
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
report: [docs/scores/cited-2026-10-09-r3](scores/cited-2026-10-09-r3/report.html).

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

