# Inventory (litmus, 2026-12-16)
- Surfaces: litmus/cli.py (mutate|vacuity|audit|operators), bin/litmus (sh), bin/install.js, .claude-plugin/{plugin,marketplace}.json, commands/mutate.md, skills/litmus/SKILL.md
- Engine: litmus/{engine,models,scoring,report,audit,operators,mutants,frontmatter,vacuity,graders,regex}.py
- Spend path: litmus/adapters/claude_plugin_eval.py runs 'claude' via subprocess_runner (adapters/base.py). Gates: --yes (cli.py ~100,165), --max-mutants (20), --max-cost-usd (engine.py ~136), --dry-run, --replay-results (no claude).
- Other spawn: litmus/regex.py python child for time-boxed regex.
- Data: files only (mutants.json, report.json, examples/demo-recordings, results/upstream-audit-2026-11 = third-party audit output, skip).
- Manifests: pyproject.toml, package.json, vercel.json, .github/dependabot.yml; no lock files.
- CI: .github/workflows/ci.yml (unittest 3.10-3.13, replay demo, wrapper; quality: ruff, mypy, coverage floor, build+twine), release.yml (tag==version, tests, gh release create).
- Tests: tests/ 5 files, offline: python3 -m unittest discover -s tests -t .
- Constraints: AGENTS.md, SPEC.md (stdlib-only engine; INCONCLUSIVE never killed; unevaluable grader = UNKNOWN; tests never call claude; SPEC in step with code).
