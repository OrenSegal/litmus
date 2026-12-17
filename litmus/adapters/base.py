"""The adapter contract and the command runners adapters shell out through."""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Protocol, Sequence

from ..models import Suite, SuiteRun

__all__ = ["Adapter", "CommandResult", "CommandRunner", "subprocess_runner", "ReplayRunner", "redact",
           "DEFAULT_TIMEOUT_S", "scrub_env", "child_env"]

# What an eval runner needs and an unrelated secret (a GitHub, cloud or registry token) does not. The plugin
# under test executes as the user, so the runner gets this list plus model-provider keys, and nothing else.
_ENV_EXACT = frozenset({"PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LANGUAGE", "TERM", "TMPDIR", "TZ",
                        "CI", "NO_COLOR", "FORCE_COLOR", "COLORTERM", "SSL_CERT_FILE", "SSL_CERT_DIR",
                        "REQUESTS_CA_BUNDLE", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY",
                        "http_proxy", "https_proxy", "no_proxy", "all_proxy", "NODE_EXTRA_CA_CERTS"})
_ENV_PREFIX = ("LC_", "XDG_", "ANTHROPIC_", "CLAUDE_", "PROMPTFOO_", "LITMUS_", "OPENAI_", "AZURE_OPENAI_",
               "GEMINI_", "GOOGLE_API_KEY", "MISTRAL_", "COHERE_", "GROQ_", "OPENROUTER_")


def scrub_env(env: Mapping[str, str], pass_env: Sequence[str] = ()) -> Dict[str, str]:
    """`env` reduced to the allowlist above plus the names in `pass_env`."""
    extra = set(pass_env)
    return {k: v for k, v in env.items() if k in _ENV_EXACT or k in extra or k.startswith(_ENV_PREFIX)}


def child_env(inherit: bool = False, pass_env: Sequence[str] = ()) -> Dict[str, str]:
    """The environment a runner gets: ours scrubbed, or all of ours with `inherit`."""
    return dict(os.environ) if inherit else scrub_env(os.environ, pass_env)

# One eval-runner invocation (the whole suite, all runs) may not take longer than this unless --timeout says so.
DEFAULT_TIMEOUT_S = 1800.0

_SECRET = re.compile(r"sk-ant-[\w-]+|(?i:(?:api[_-]?key|token|secret|password|authorization)\s*[:=]\s*(?:bearer\s+)?\S+)"
                     r"|(?i:bearer\s+[\w.~+/=-]+)")


def redact(text: str) -> str:
    """Mask credentials a runner might echo before the text is written to a report or log."""
    return _SECRET.sub("[redacted]", text)


@dataclass
class CommandResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""


class CommandRunner(Protocol):
    """(argv, cwd, timeout_seconds, label, env) -> CommandResult. `label` is
    "baseline" or a mutant id; real runners ignore it, replay and fake runners
    key on it. `env` replaces the child's environment; None inherits ours."""

    def __call__(self, argv: List[str], cwd: Path, timeout: Optional[float], label: str,
                 env: Optional[Dict[str, str]] = None) -> CommandResult: ...


def subprocess_runner(argv: List[str], cwd: Path, timeout: Optional[float], label: str,
                      env: Optional[Dict[str, str]] = None) -> CommandResult:
    if shutil.which(argv[0], path=(env or {}).get("PATH")) is None:
        return CommandResult(127, "", f"{argv[0]}: not found on PATH")
    try:
        # own session: a timeout kills the whole process tree, not just the direct child
        p = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
                             errors="replace", start_new_session=True)
    except OSError as exc:
        return CommandResult(126, "", f"{argv[0]}: {exc}")
    try:
        out, err = p.communicate(timeout=timeout)
    except BaseException as exc:  # timeout, or Ctrl-C: the child has its own session and would not see SIGINT
        _kill_tree(p)
        p.communicate()
        if isinstance(exc, subprocess.TimeoutExpired):
            return CommandResult(124, "", f"timed out after {timeout}s")
        raise
    return CommandResult(p.returncode, out, err)


def _kill_tree(p: "subprocess.Popen[str]") -> None:
    try:
        if hasattr(os, "killpg"):
            os.killpg(p.pid, signal.SIGKILL)
        else:  # shortcut: Windows kills only the direct child, upgrade if Windows is supported
            p.kill()
    except (ProcessLookupError, PermissionError):
        pass


class ReplayRunner:
    """Replays recorded result files instead of running anything.

    `results_dir/<label>.json` is copied to the path the adapter asked the
    runner to write (the argument after `--json`, or after `-o` for promptfoo). A label with no recording
    behaves like a failed run (exit 2), which litmus reports INCONCLUSIVE.
    Used by tests and by the offline demo in examples/.
    """

    def __init__(self, results_dir: Path) -> None:
        self.results_dir = results_dir
        self.calls: List[List[str]] = []

    @staticmethod
    def safe(label: str) -> str:
        return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in label)

    def __call__(self, argv: List[str], cwd: Path, timeout: Optional[float], label: str,
                 env: Optional[Dict[str, str]] = None) -> CommandResult:
        self.calls.append(list(argv))
        src = self.results_dir / f"{self.safe(label)}.json"
        if not src.is_file():
            return CommandResult(2, "", f"no recording for {label} at {src}")
        flag = next(f for f in ("--json", "-o", "--output") if f in argv)
        out = Path(argv[argv.index(flag) + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        return CommandResult(0, "", "")


class Adapter(Protocol):
    name: str

    def load_suite(self, target: Path) -> Suite:
        """Read the suite. Raises ValueError with a readable message on a bad suite."""
        ...

    def subject_files(self, suite: Suite) -> List[Path]:
        """Files under suite.root that mutants may change. Never files of the suite itself."""
        ...

    def results_rel(self, suite: Suite) -> Optional[str]:
        """Path (relative to root) the runner writes results into; not copied into mutants."""
        ...

    def run(self, workdir: Path, suite: Suite, out_dir: Path, label: str) -> SuiteRun:
        """Run the whole suite once against `workdir` (a copy of suite.root)."""
        ...

    def describe_command(self, target: Path) -> str:
        """The real command one run executes, for docs and --dry-run output."""
        ...
