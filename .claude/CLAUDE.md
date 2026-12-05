@../AGENTS.md

## Claude Code

`.claude/hooks/fast-gates.sh` (copied from sous: `hooks/fast-gates.sh`) runs each `fast` of `.brigade/config.yaml` before `git commit` and `git push`. It blocks the call when a gate fails. It does not run `verify`. Run the tests yourself.
