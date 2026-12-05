# AGENTS.md

litmus: mutation testing for LLM and agent eval suites. "Can your eval fail?"

- **Engine**: `litmus/`, pure Python, stdlib-only (PyYAML optional). Operators
  (`operators.py`), mutant manifests (`mutants.py`), offline vacuity probes
  (`vacuity.py`, `graders.py`), scoring (`scoring.py`), audit of existing
  results (`audit.py`), reports (`report.py`), orchestration (`engine.py`).
- **Adapters**: `litmus/adapters/`. `claude_plugin_eval.py` is the only one
  that runs anything, and only through an injected `CommandRunner`.
- **CLI**: `litmus mutate | vacuity | audit | operators`.
- **Spec**: `SPEC.md`. Keep it and the code in step.
- **Tests**: `python3 -m unittest discover -s tests -t .` (offline, no model).

The invariant: INCONCLUSIVE never counts as killed, and a grader litmus
cannot evaluate is UNKNOWN, never PASS. A real run spends the user's credit, so
`mutate` without `--dry-run` requires `--yes`; tests never call `claude`.

When extending: a new operator needs a test that it is deterministic, keeps
the frontmatter and skips code fences, plus a row in SPEC.md section 2. A new
adapter implements the `Adapter` protocol in `adapters/base.py` and is tested
with a fake runner.

## Gates

CI (`.github/workflows/ci.yml`) runs these commands. `.brigade/config.yaml` holds the same commands. Change them there and here together.

Run all gates before each commit and push. Do not merge while CI is red or running.

```bash
# setup
python -m pip install "coverage>=7" "ruff==0.9.9" "mypy==1.11.2" "build>=1" "twine>=5" "pyyaml>=6"
# fast (static checks; uvx runs the versions CI pins)
uvx ruff@0.9.9 check litmus tests examples
uvx mypy@1.11.2
# The six validate commands fail on main with Claude Code 2.1.337 (bin/ warning under --strict).
# They are not in the hook. CI still runs them.
claude plugin validate . --strict
claude plugin validate .claude-plugin/plugin.json --strict
claude plugin validate .claude-plugin/marketplace.json --strict
claude plugin validate commands --strict
claude plugin validate skills --strict
claude plugin validate examples/demo-plugin --strict
# verify (tests and build)
python -m unittest discover -s tests -t .
python -m litmus.cli mutate examples/demo-plugin --replay-results examples/demo-recordings --allow-vacuous --min-score 0.5 --quiet --out "$(mktemp -d)/demo"
bin/litmus operators
coverage run -m unittest discover -s tests -t . && coverage report
python -m build && twine check dist/*
d=$(mktemp -d) && node bin/install.js --dir "$d/skill" && test -f "$d/skill/SKILL.md"
```

Each number in a doc, CHANGELOG or commit message must come from a file or a command run in the session. Put the file or the command next to the number.

Reasons (measured 2026-12-05 with `gh api`):

- Gates and merges: 0 of the last 100 CI runs failed, and 0 of 32 merged PRs merged red or with a check still running. These rules keep it so.
- Numbers: a past commit had to "put n next to every score" and back the 2-of-6 audit claim in the README.
