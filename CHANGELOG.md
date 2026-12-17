# Changelog

## 0.5.0

First release on PyPI: `pip install litmus-ci`.

Controls for noise and for what plugin code can read.

- `--control`: one extra run of the unmutated copy. The report shows the false-kill rate (`control`) and
  drops any case that went red on it from the green set, so noise cannot claim a kill. Off by default;
  it costs one more suite run and is counted in the estimate and the budget floor.
- Eval runners now get a scrubbed environment: PATH, HOME, locale, proxy and CA variables, and model
  provider keys (`ANTHROPIC_`, `CLAUDE_`, `OPENAI_`, ...). A GitHub, cloud or registry token is no longer
  passed to plugin code. `--pass-env NAME` adds a variable and `--inherit-env` restores 0.4 behaviour.
  Before: both adapters passed your whole environment.

## 0.4.0

promptfoo support, a GitHub Action, the first results on suites that the litmus author did not
write, and run and spend safety.

### Run and spend safety (2026-12-16 audit)

- `--timeout` now defaults to 1800 seconds per suite run (0 = no limit). A run past it is
  killed with its child processes and counted untrusted. Ctrl-C also kills the runner.
- `--max-cost-usd` caps each run (passed to `claude plugin eval` as the remaining budget),
  is refused when below the baseline estimate, and counts a failed run at the per-run
  estimate instead of $0. After 3 untrusted runs in a row no more mutants are launched.
- One crashing run is INCONCLUSIVE; it no longer aborts the command. Options (`--runs`,
  `--threshold`, `--max-sites`, `--max-cost-usd`) are validated before anything is paid.
- Runner stderr is redacted for API keys and bearer tokens. `--eval-dir` may not contain `..`.
  A result with no cases is untrusted. Infrastructure-error matching is tighter ("author",
  a bare 500) and wider (ETIMEDOUT, 403, fetch failed, expired token).
- The baseline-trust rule has one definition (`scoring.baseline_problem`); `NOT_RUN` is a verdict.
- New tests for the runner, CLI wiring, report escaping and the `claude -p` provider.
- promptfoo assertions that share a `metric` no longer share a grader name. Before, a later PASS could
  overwrite an earlier UNKNOWN judge in the vacuity probes, so a case read GREEN when it was UNKNOWN.
- A malformed grader config (`min: "many"`) is UNKNOWN instead of a traceback. A plugin grader with
  `weight: 0` keeps weight 0. Runner output that is not valid UTF-8 no longer fails the run. A mutant
  id of `..` cannot name the parent directory. Output directories carry microseconds, so two runs in the
  same second do not collide.
- `publish.yml` now refuses a tag that is not on `main` and installs PyYAML before its tests.

- Regex searches are cached per (pattern, text), so repeated vacuity probes cost one search each.
- `bin/litmus` checks for Python 3.10 or newer and says so, instead of failing with a syntax error.
- New tests for the regex time-boxing paths (alarm, child process, timeout, cache).

- CI: macOS test leg, concurrency (a new push cancels the old run), dev tools pinned once in
  `pyproject.toml` and installed from there.
- Release: refuses a tag that is not on `main`, runs the tests on Python 3.10 and 3.13, and ships `SHA256SUMS`.
  Rollback steps are in CONTRIBUTING.md.

### promptfoo, the Action and external results

- `litmus demo`: the no-key quickstart. It runs the free scan and replays a
  real recorded mutation run on a bundled promptfoo suite.
- GitHub Action (`action.yml`, see `docs/action.md`): a free vacuity gate on
  every PR, and a mutation-score gate when an API key is set.
- PyYAML is now a dependency, so `pip install litmus-ci` reads promptfoo
  configs. The `yaml` extra still installs and adds nothing.
- The promptfoo demo moved to `litmus/demo/` so the wheel ships it.

- `promptfoo` adapter (SPEC section 4.3). `litmus vacuity` and
  `litmus mutate` read a `promptfooconfig.yaml`, mutate its prompt files and
  inline prompts, and run `promptfoo eval` once per mutant. `--adapter auto`
  (the new default) selects it for a promptfoo config. `--provider` and
  `--grader` replace the config's model; `litmus:claude-cli[:model]` runs on
  a Claude Code login through `claude -p`.
- Offline vacuity for promptfoo assertions: `weight: 0`, empty `contains`
  values, regexes that match the empty string, constant `javascript` bodies,
  tests with no assertions, tests a do-nothing output passes, and generic
  `llm-rubric` text. No model, no spend.
- `litmus/demo/promptfoo-demo` with real recorded outputs
  (`litmus/demo/promptfoo-demo-recordings`), replayed in CI with no key.
- promptfoo options: `--subject GLOB` mutates files the config loads through
  vars (a SKILL.md, a system prompt); `--promptfoo-arg` passes filters such
  as `--filter-first-n` to `promptfoo eval`; `--grader` also replaces each
  assertion's own `provider` and the `defaultTest.options.provider` judge in
  the copy. `cost` and `latency` assertions are reported `NOT_OUTPUT`.
- Engine: an adapter may repair or drop a mutant before it runs
  (`repair_mutant`). `Suite.source` keeps the user's path when the adapter
  stages a copy. `ReplayRunner` also replays `-o` output paths.
- `publish.yml` uploads a tagged release to PyPI as `litmus-ci` through
  trusted publishing. It can also be run by hand against an existing tag
  (such as v0.3.0) and refuses a branch.
- README: Claude Code plugin install commands. The skill says how to install
  the engine when `litmus` is missing.
- promptfoo case keys: a test with no description now gets a unique key
  (staging root stripped, hash of the full vars), found on uniswap-ai.

### Removed

- `shelfie-substitution` adapter: it ran only against one private app, so
  only the author could use it. It is in git history at `v0.3.0`.
- The npm package `litmus-skills` (`package.json`, `bin/install.js`): it was
  never published, and the Claude Code plugin install does the same job.
- `gemini-extension.json`: it had no context file or commands, so Gemini CLI
  loaded nothing from it.
- `BUSINESS.md`: plans for revenue, not something a user needs.
- Dependabot no longer watches npm (no `package.json`).

## 0.3.0

litmus is now a mutation tester for eval suites ("Can your eval fail?"). The
0.2 regression engine is removed. See [docs/SCOPE.md](docs/SCOPE.md) for
what litmus covers.

### Added

- `shelfie-substitution` adapter: the first adapter for a prompt an app
  sends to a model. It drives Shelfie's own eval runner, one case per
  train-split fixture. Adapters may set `case_run_cost_usd` for the dry-run
  estimate.
- `litmus mutate`: seven deterministic operators (`delete-body`,
  `delete-instruction`, `invert-rule`, `swap-tool-names`, `truncate`,
  `wrong-fact`, `drop-description`), a baseline run and one
  `claude plugin eval --ablation none` run per mutant, a mutation score where
  INCONCLUSIVE never counts as killed, JSON and HTML reports, and a replayable
  `mutants.json` manifest (also the format for recorded LLM-written mutants).
- `litmus vacuity`: offline proofs that a grader cannot fail, and null probes
  (empty reply, "Done.", refusal, echoed prompt) that find cases a do-nothing
  run passes, in both scoring modes.
- `litmus audit`: reads existing `aggregate-result.json` files and reports
  cases that stayed green with the plugin removed, and graders that never failed.
- Adapter interface (`litmus/adapters/base.py`) with a `claude-plugin-eval`
  adapter; runners are injected, so tests and the demo never call a model.
- `examples/demo-plugin` with simulated recordings; `SPEC.md`.

### Removed

- The 0.2 engine and its commands: `run`, `gate`, `bless`, `matrix`, `index`,
  `capture`, `calibrate`, `status`, the assertion library, the judge, the
  example suites, `LITMUS_SPEC.md` and `calibration/`. They remain in git
  history at v0.2.0.

## 0.2.x (never released)

### Changed

- One description for the package, npm installer and plugin, checked by a test.
- `LITMUS_SPEC.md` is now the engine's design document only, and matches the
  code (`samples` defaults to 1; `ordering`, `capture`, `calibrate` and
  `status` are documented).
- `litmus capture` now writes the run's `transcript` too; it was parsed and
  then dropped from the file.
- `litmus index` output is headed `litmus index`.
- `pyproject.toml` reads the version from `litmus.__version__`.

### Removed

- The blank `calibration/WRITEUP.md` template.
- `litmus.adapters.transcript` and `AgentRun.load`, which nothing used.
  Run files are read by `litmus.case.load_runs`.

## 0.2.0

Security and correctness hardening. Every fix below has a test in
`tests/test_hardening.py` that failed before the fix.

### Fixed

- A crafted case could read any file on disk through `runs:`, `schema.ref`
  or a judge anchor (and send the anchor to the judge model). Every path a
  suite names must now resolve inside the suite directory, symlinks included.
- `matches` with a catastrophic regex (e.g. `^(a+)+$`) hung the grader. The
  search is now time-boxed (`timeout`, default 2 s) and a timeout is a FAIL.
- Vacuous greens: `grounded` passed when no source was an http(s) URL and
  silently dropped claims when claim and source counts differed; `budget: {}`
  passed. These now FAIL or are INCONCLUSIVE.
- A case with a SKIP assertion could never be green, which hid its later
  regressions from the gate. SKIP no longer affects the roll-up; a case with
  fewer runs than its `samples` is INCONCLUSIVE.
- `gate` passed when baseline cases disappeared, when an assertion went from
  PASS to FAIL on an already-red case, and against a file that was not a
  baseline at all. All three are now caught.
- `matrix --reference` with an unknown model exited 0.
- Malformed suite, case and run files, and duplicate case ids, raised a
  traceback with exit 1, indistinguishable from a red result. They now exit 2
  with a one-line message (or fail only the affected case, for a bad run file).
- The judge read any first line containing "PASS" as a pass, so
  "FAIL - would not PASS review" was a PASS. The first word now decides, and an
  unparseable reply is a judge error.
- The judge and `capture` passed the prompt in argv, which failed with E2BIG on
  large artifacts. Both now use stdin.
- `capture` wrote a run file even when the Claude CLI failed (e.g. a bad API
  key). It now exits 2 and writes nothing.
- The fetcher built a User-Agent header but never sent it.
- `litmus --version` reported 0.1.0 while the manifests said 0.1.1.

### Added

- `evals/`: two offline `claude plugin eval` cases for the litmus skill (fires
  and writes a case; does not fire on an unrelated request). Not run in CI.
- `litmus status <suite>`: captured versus fixture runs, missing samples, judge
  coverage and baseline provenance. Captured runs are stamped
  `meta.captured_by` and `meta.captured_at`.
- `scripts/capture-real-run.sh` to capture a real run for a case (costs money;
  never run in CI).
- Plugin slash commands `/litmus:run`, `/litmus:gate`, `/litmus:new-case`, and
  `bin/litmus`, which runs the bundled engine without a pip install.
- The judge runs with tools disabled, no MCP servers, no saved session and an
  empty temporary working directory.
- Baselines record the Litmus version and judge model; `gate` warns on a judge
  or suite-name mismatch.
- Type hints throughout (`py.typed`, strict mypy), ruff, CI on Python
  3.10-3.13, an 85% branch-coverage floor, strict plugin validation, a release
  workflow that attaches the sdist and wheel to a GitHub Release, dependabot,
  CONTRIBUTING and CODE_OF_CONDUCT.

### Changed

- Requires Python 3.10 or newer.
- `--drift-tol` must be between 0 and 1.

## 0.1.1

- CI runs `claude plugin validate` against the plugin manifest.
- Added SECURITY.md.

## 0.1.0

- Engine, `claude-code` capture adapter, judge calibration, matrix and index.