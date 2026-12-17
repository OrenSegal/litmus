# litmus audit, 2026-12-16

Lenses: decision-complexity, delivery, production-readiness, runtime-performance. 55 findings in 17 root-cause clusters; raw findings in findings/*.jsonl (IDs below refer to them).
Skipped (no surface): client-apps, backend-systems, revenue-systems. systems-and-state is not shipped.

## Verdict
The paid path is not safe to run unattended. No timeout reaches the claude subprocess, and the cost cap is only a pre-launch estimate (cli.py:47 hardcodes max_cost_usd=None; failed runs add $0). A timed-out or infra-failed case can score KILLED, which conflicts with the INCONCLUSIVE-never-killed invariant. The rest is moderate: installer deletes, unpinned CI, a release job on any tag, test gaps on the spend, regex and vendor-contract paths.

## Top 10
1. No timeout on the paid claude subprocess; grandchildren survive it (R1, SEC-SP-2, R2, R9, testing-1).
2. Spend cap is soft or dead (R3, SEC-SP-1, cx-06, R4, R8, R10, testing-5).
3. Timeouts and infra errors can score KILLED (testing-7, R7). INVARIANT FLAG: tests/test_adapter_scoring.py:103-107 locks in timeout=kill; check against SPEC.md before acting.
4. One exception mid-loop aborts mutate and loses all paid results (R5).
5. A stale result.json is accepted as fresh (R6).
6. Installer recursively deletes unguarded paths and swallows failure (dec-4, ci-6, SEC-SP-4; bin/install.js:39).
7. Every run passes --trust-plugin, so an untrusted target plugin runs with the user's credentials (SEC-SP-3, 5, 6). Inferred.
8. Release job runs on any v* tag from any commit; one OS only (ci-2, ci-5, ci-10).
9. CI supply chain unpinned: actions on mutable tags, claude CLI at latest, no timeouts (ci-1, 3, 4, 7, 8, dec-5).
10. Test blind spots: regex.py untested, PyYAML test skipped in all CI jobs, fixtures hide vendor schema drift (testing-2, 3, 4).

Also: baseline-trust rule duplicated in engine.py:119, scoring.py:55, cli.py:124 (cx-01, fix with #3); mutate() is ~100 lines (engine.py:59); regex grading spawns one child per grader per probe (RP-ALG-1, sev 2, unmeasured).

## Not checked
Mostly static reads. No real claude run, no test or coverage run, no CI history or branch protection, nothing measured for performance. R2, R7 and several complexity items are inferred.

## Open questions
- Should timeout count as INCONCLUSIVE? (SPEC.md decides.)
- Is --trust-plugin required, or can it be opt-in?
- Is the SPEC dependency on claude plugin eval schemaVersion 1 worth a written revisit condition?

## Proposed decision docs
Spend-cap semantics (pre-estimate vs enforced); timeout/INCONCLUSIVE policy; trust model for target plugins; install channels.

## Disposition of all 55 findings (added when the fixes landed)

The audit ran on a checkout older than `origin/main`. Each finding was re-checked against current main before
anything was changed.

**Fixed (run and spend safety #43, regex cache #44, CI and release #45):** R1, SEC-SP-2 (default 1800s timeout, `--timeout`), R2 (kill the process group), R9 (OSError),
R3, cx-06, SEC-SP-1 (per-run cost cap, baseline floor check, estimate for failed runs), R4, R5 (a crashing run is
INCONCLUSIVE; the checkpoint already existed), R7 (infra-error matching), R8 (circuit breaker), R10 (option
validation), SEC-SP-5 (redaction), SEC-SP-6 (`--eval-dir`), cx-01 (`baseline_problem`), cx-03 (report written once),
cx-07 (parser defaults in one place), cx-11 (`MutateOptions` is a dataclass), testing-9 (score string derived from the report), cx-09 (one list of deterministic grader types, tested), cx-10 (`NOT_RUN` verdict), RP-ALG-1 and RP-ALG-2 (regex
cache; the child-per-call cost remains off the main thread), testing-1, testing-2, testing-5, testing-6 (new
tests), testing-3 (PyYAML is now a dependency, so the YAML test runs everywhere), ci-2, ci-3, ci-5, ci-7, ci-8,
ci-9, ci-10, dec-5.

**Already fixed on main before this PR:** R6 (`result.json` unlinked before each run), ci-1 and ci-4 (actions and
CLI pinned), dec-1 and dec-6 (npm channel and Vercel config cut), dec-4, ci-6, SEC-SP-4 (`bin/install.js` removed),
dec-2 and dec-3 (recorded in `docs/decisions.md`).

**Not changed, with the reason:**
- testing-7: a case timeout that the runner graded counts as behavior. SPEC.md 4.1 says so; kept, test renamed to cite it.
- testing-4: recorded results are simulated, so schema drift is only guarded (an unrecognised shape is now untrusted), not detected.
- SEC-SP-3: `--trust-plugin` is still passed; there is now a warning on every real run and `--yes` is the consent.
- cx-02 (`mutate()` length), cx-04 (untyped report dict), cx-05 (two frontmatter splitters with different jobs),
  cx-08 (`mutants.py` mix), cx-12
  (`swap-tool-names` bundles two mutations; splitting renames an operator in recorded manifests): structure only,
  no defect.
- testing-8 (no mutation testing of litmus itself): litmus mutates plugin eval suites and has none for its own code.
