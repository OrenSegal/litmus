"""Adapter for promptfoo (`promptfoo eval`), the most widely used open eval config format.

Suite: a `promptfooconfig.yaml` (or any promptfoo YAML/JSON config). Subject:
the prompts it lists, from files or inline. Run: `promptfoo eval` once per
mutant against a copy, with a JSON output file. One litmus case is one promptfoo
test row: a test (after array vars expand), times a prompt, times a provider.

How a suite is staged. litmus never edits the user's files. `load_suite`
copies the config and every file it references into a staging directory,
then rewrites the copied config:

- each inline prompt goes to `litmus-prompts/prompt-<n>.txt` and the config
  points at it, so the line operators can mutate it like any prompt file;
- with `provider`, the `providers` list is replaced by that one provider (the
  whole point of a mutation run is to test the prompt, and a third-party
  config may name a provider you have no key for).

The staging directory is the suite root the engine snapshots and copies per
mutant. Prompts that are code (`.js`, `.py`, `file://x.py:fn`) are left as
they are and not mutated.

Mutants are checked before they run (`repair_mutant`): a mutant that removes a
template variable such as `{{question}}` gets the missing variables put back
at the end, so a mutant tests the instructions, not whether the model needs its
input; a mutant that breaks a JSON or YAML chat prompt, or unbalances a
nunjucks `{% %}` block, is dropped.

Scoring. promptfoo decides pass or fail per row (all assertions pass, or the
weighted score reaches the test `threshold`). litmus uses that decision: a
row scores 1.0 when promptfoo passed it and 0.0 when it failed on its
assertions. With `--runs N` the adapter passes `--repeat N`; the case score is
the mean, and `run_scores` lists each repeat for `--kill-rule majority`. A row
promptfoo marks as an error (provider error, render error, a grader that could
not run) makes its case untrusted, never red.
"""

from __future__ import annotations

import atexit
import csv
import fnmatch
import glob as _glob
import hashlib
import itertools
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from ..models import Case, CaseRun, Grader, Suite, SuiteRun
from ..promptfoo_asserts import PREFIX
from .base import CommandRunner, child_env, redact, subprocess_runner

__all__ = ["PromptfooAdapter", "PromptfooError", "find_config", "parse_promptfoo_result", "CLAUDE_CLI_PROVIDER",
           "is_promptfoo_target"]

CONFIG_NAMES = ("promptfooconfig.yaml", "promptfooconfig.yml", "promptfooconfig.json")
TEXT_PROMPT_EXT = {".txt", ".md", ".j2", ".jinja", ".jinja2", ".prompt", ".njk", ""}
CHAT_PROMPT_EXT = {".json", ".yaml", ".yml", ".jsonl"}
CODE_EXT = {".js", ".cjs", ".mjs", ".ts", ".py", ".rb", ".sh", ".go"}
INLINE_DIR = "litmus-prompts"
PROVIDER_FILE = Path(__file__).with_name("promptfoo_claude_provider.py")
CLAUDE_CLI_PROVIDER = "litmus:claude-cli"
# Exit 100: some test failed (promptfoo's default failure code). Exit 0: all passed.
_NORMAL_EXITS = (0, 100)
_VAR = re.compile(r"\{\{\s*([A-Za-z_][\w]*)[^}]*\}\}")
_BLOCK_OPEN = re.compile(r"\{%-?\s*(if|for|macro|block|raw|call|filter|set\s+\w+\s*%)")
_BLOCK_END = re.compile(r"\{%-?\s*end(if|for|macro|block|raw|call|filter|set)\b")


class PromptfooError(ValueError):
    pass


def _yaml() -> Any:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - CI installs it
        raise PromptfooError("the promptfoo adapter needs PyYAML: pip install 'litmus-ci[yaml]'") from exc
    return yaml


def _load_data(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise PromptfooError(f"{path}: {exc}") from exc
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    try:
        return _yaml().safe_load(text)
    except Exception as exc:  # yaml.YAMLError, without importing yaml at module level
        raise PromptfooError(f"{path}: {exc}") from exc


def find_config(target: Path) -> Path:
    """The promptfoo config at `target`: the file itself, or a known name inside the directory."""
    if target.is_file():
        return target.resolve()
    for name in CONFIG_NAMES:
        p = target / name
        if p.is_file():
            return p.resolve()
    raise PromptfooError(f"{target}: no promptfoo config ({', '.join(CONFIG_NAMES)})")


def is_promptfoo_target(target: Path) -> bool:
    """True when `target` looks like a promptfoo config or a directory holding one (and no Claude plugin)."""
    if target.is_file():
        if target.suffix not in (".yaml", ".yml", ".json"):
            return False
        try:
            head = target.read_text(encoding="utf-8")[:20000]
        except OSError:
            return False
        return bool(re.search(r"^(prompts|tests|providers|targets)\s*:", head, re.M)) or "promptfoo" in head
    if (target / ".claude-plugin" / "plugin.json").is_file():
        return False
    return any((target / n).is_file() for n in CONFIG_NAMES)


def _strip_file(ref: str) -> str:
    return ref[len("file://"):] if ref.startswith("file://") else ref


def _split_fn(path: str) -> Tuple[str, Optional[str]]:
    """'prompts.py:make' -> ('prompts.py', 'make'). Windows drive letters are not handled."""
    m = re.match(r"^(.*\.(?:py|js|cjs|mjs|ts|rb)):(\w+)$", path)
    return (m.group(1), m.group(2)) if m else (path, None)


def _file_refs(obj: Any) -> Iterable[str]:
    if isinstance(obj, str):
        if obj.startswith("file://"):
            yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _file_refs(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _file_refs(v)


def _expand(base: Path, ref: str) -> List[Path]:
    path, _fn = _split_fn(_strip_file(ref))
    p = Path(path) if Path(path).is_absolute() else base / path
    if any(ch in path for ch in "*?["):
        return sorted(Path(os.path.normpath(x)) for x in _glob.glob(str(p), recursive=True))
    return [Path(os.path.normpath(p))]


# ---- prompts ---------------------------------------------------------------

@dataclass
class PromptEntry:
    """One entry of the config's `prompts` list, after staging."""

    kind: str  # "file" | "inline" | "code" | "other"
    files: List[str] = field(default_factory=list)  # relative to the staging root
    label: str = ""


# ---- tests -----------------------------------------------------------------

_EXPECTED = re.compile(r"^(not-)?([a-z][a-z0-9-]*):\s?(.*)$", re.S)


def _csv_assertion(cell: str) -> Optional[Dict[str, Any]]:
    """promptfoo's `__expected` cell syntax: `contains: x`, `grade: rubric`, `fn: code`, or a plain equals."""
    cell = cell.strip()
    if not cell:
        return None
    m = _EXPECTED.match(cell)
    if m:
        neg, kind, val = m.group(1) or "", m.group(2), m.group(3)
        alias = {"grade": "llm-rubric", "fn": "javascript", "eval": "javascript", "similar": "similar"}
        kind = alias.get(kind, kind)
        if kind in ("javascript", "python", "llm-rubric", "contains", "icontains", "regex", "equals", "starts-with",
                    "is-json", "contains-json", "contains-any", "contains-all", "icontains-any", "icontains-all",
                    "similar", "levenshtein", "word-count", "cost", "latency"):
            if kind in ("contains-any", "contains-all", "icontains-any", "icontains-all"):
                return {"type": neg + kind, "value": [v.strip() for v in val.split(",")]}
            return {"type": neg + kind, "value": val}
    return {"type": "equals", "value": cell}


def _load_tests_file(path: Path) -> List[Dict[str, Any]]:
    if path.suffix == ".csv":
        with path.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        tests = []
        for row in rows:
            t: Dict[str, Any] = {"vars": {}, "assert": []}
            for k, v in row.items():
                if k is None:
                    continue
                if k.startswith("__expected"):
                    a = _csv_assertion(v or "")
                    if a:
                        t["assert"].append(a)
                elif k == "__description":
                    t["description"] = v
                elif k.startswith("__"):
                    continue
                else:
                    t["vars"][k] = v
            tests.append(t)
        return tests
    if path.suffix in CODE_EXT:
        raise PromptfooError(f"{path}: tests generated by code are not supported (litmus needs to read them)")
    data = _load_data(path)
    if isinstance(data, dict):
        data = data.get("tests", [data])
    if not isinstance(data, list):
        raise PromptfooError(f"{path}: tests file is not a list")
    return [t for t in data if isinstance(t, dict)]


def _flatten_asserts(items: Any) -> List[Dict[str, Any]]:
    out = []
    for a in items or []:
        if not isinstance(a, dict):
            continue
        if a.get("type") == "assert-set":
            for child in _flatten_asserts(a.get("assert")):
                child = dict(child)
                if a.get("threshold") is not None:
                    child["_in_set_with_threshold"] = True
                out.append(child)
        else:
            out.append(a)
    return out


def _expand_vars(variables: Dict[str, Any]) -> List[Dict[str, Any]]:
    """promptfoo runs every combination of array-valued vars."""
    keys = [k for k, v in variables.items() if isinstance(v, list)]
    if not keys:
        return [dict(variables)]
    combos = []
    for values in itertools.product(*(variables[k] for k in keys)):
        v = dict(variables)
        v.update(dict(zip(keys, values)))
        combos.append(v)
    return combos


def _canon(variables: Dict[str, Any]) -> str:
    return json.dumps(variables, sort_keys=True, ensure_ascii=False, default=str)


def _short(s: str, n: int = 60) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1] + "..."


# ---- the adapter -----------------------------------------------------------

class PromptfooAdapter:
    name = "promptfoo"
    # One case run is one model call plus, for model-graded assertions, one
    # judge call. Haiku through `claude -p` measured $0.0002 to $0.0003 per
    # call on 2026-12-05. Used only for the estimate before a baseline exists.
    case_run_cost_usd = 0.002

    def __init__(self, runner: Optional[CommandRunner] = None, *, runs: int = 1, provider: Optional[str] = None,
                 grader: Optional[str] = None, model: Optional[str] = None, case_glob: Optional[str] = None,
                 timeout: Optional[float] = None, promptfoo_bin: Optional[str] = None,
                 files_glob: Optional[str] = None, max_concurrency: int = 4,
                 subject_globs: Optional[List[str]] = None, promptfoo_args: Optional[List[str]] = None,
                 inherit_env: bool = False, pass_env: Optional[List[str]] = None, **_unused: Any) -> None:
        # **_unused: the CLI passes every adapter the claude-plugin-eval options.
        self.runner = runner or subprocess_runner
        self.inherit_env = inherit_env
        self.pass_env = list(pass_env or [])
        self.runs = runs
        self.model = model
        self.provider = provider
        self.grader = grader
        self.case_glob = case_glob
        self.timeout = timeout
        self.promptfoo_bin = promptfoo_bin or os.environ.get("LITMUS_PROMPTFOO_BIN") or "promptfoo"
        self.files_glob = files_glob
        self.subject_globs = list(subject_globs or [])
        self.promptfoo_args = list(promptfoo_args or [])
        self.graders_overridden = 0
        self.max_concurrency = max_concurrency
        self.prompts: List[PromptEntry] = []
        self.config_rel = ""
        self.multi_prompt = False
        self.multi_provider = False
        self.case_keys: Dict[Tuple[str, str], str] = {}
        self._roots: List[str] = []

    # ---- providers ---------------------------------------------------------

    def provider_spec(self, spec: str) -> Any:
        """A provider id as promptfoo takes it. `litmus:claude-cli[:model]` is the bundled
        provider that calls `claude -p` with no tools, so a run can use a Claude login instead of an API key."""
        if spec == CLAUDE_CLI_PROVIDER or spec.startswith(CLAUDE_CLI_PROVIDER + ":"):
            model = spec[len(CLAUDE_CLI_PROVIDER) + 1:] or self.model or "haiku"
            return {"id": f"file://{PROVIDER_FILE}", "label": f"claude-cli-{model}", "config": {"model": model}}
        return spec

    def _grader_arg(self) -> Optional[str]:
        if not self.grader:
            return None
        spec = self.provider_spec(self.grader)
        if isinstance(spec, dict):
            return str(spec["id"])  # --grader takes an id; the bundled provider reads its model from the env
        return str(spec)

    # ---- staging -----------------------------------------------------------

    def load_suite(self, target: Path) -> Suite:
        config_path = find_config(target)
        cfg = _load_data(config_path)
        if not isinstance(cfg, dict):
            raise PromptfooError(f"{config_path}: not a mapping")
        if cfg.get("redteam"):
            raise PromptfooError(f"{config_path}: red-team configs are not eval suites; litmus does not mutate them")
        if cfg.get("scenarios"):
            raise PromptfooError(f"{config_path}: `scenarios` is not supported yet")
        cdir = config_path.parent
        refs = [p for r in _file_refs(cfg) for p in _expand(cdir, r)]
        missing = [p for p in refs if not p.exists()]
        if missing:
            raise PromptfooError(f"{config_path}: referenced file not found: {missing[0]}")
        base = Path(os.path.commonpath([str(cdir)] + [str(p.parent) for p in refs]))
        if base == Path(base.anchor):
            raise PromptfooError(f"{config_path}: referenced files share no directory below the filesystem root")
        stage = Path(tempfile.mkdtemp(prefix="litmus-promptfoo-")) / "suite"
        atexit.register(shutil.rmtree, stage.parent, True)
        self._copy_refs(base, stage, config_path, refs)
        scfg_dir = stage / cdir.relative_to(base)
        self.config_rel = (cdir.relative_to(base) / config_path.name).as_posix()

        cfg = self._stage_prompts(cfg, scfg_dir, stage)
        if self.provider:
            cfg.pop("targets", None)
            cfg["providers"] = [self.provider_spec(self.provider)]
        if self.grader:
            cfg = self._override_graders(cfg, scfg_dir)
        providers = cfg.get("providers", cfg.get("targets"))
        self.multi_provider = isinstance(providers, list) and len(providers) > 1
        staged_config = stage / self.config_rel
        if staged_config.suffix == ".json":
            staged_config.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        else:
            staged_config.write_text(_yaml().safe_dump(cfg, sort_keys=False, allow_unicode=True, width=10 ** 6),
                                     encoding="utf-8")
        cases = self._cases(cfg, scfg_dir, stage)
        if self.case_glob:
            cases = [c for c in cases if fnmatch.fnmatch(c.name, self.case_glob)]
        if not cases:
            raise PromptfooError(f"{config_path}: no tests found")
        return Suite(root=stage, eval_dir=scfg_dir, cases=cases, adapter=self.name, source=config_path)

    def _override_graders(self, cfg: Dict[str, Any], cdir: Path) -> Dict[str, Any]:
        """With `--grader`, every judge in the copy is that grader: `defaultTest.options.provider`,
        each test's `options.provider` and each assertion's own `provider`, which promptfoo
        prefers over `--grader`. Test files (YAML, JSON) in the copy are rewritten the same way."""
        spec = self.provider_spec(str(self.grader))

        def walk(obj: Any) -> Any:
            if isinstance(obj, list):
                return [walk(x) for x in obj]
            if not isinstance(obj, dict):
                return obj
            out = {k: walk(v) for k, v in obj.items()}
            if "provider" in out:
                if out["provider"] != spec:
                    self.graders_overridden += 1
                out["provider"] = spec
            return out

        cfg = dict(cfg)
        dt = cfg.get("defaultTest")
        if isinstance(dt, dict):
            dt = walk(dt)
            dt.setdefault("options", {})
            if isinstance(dt["options"], dict):
                dt["options"]["provider"] = spec
            cfg["defaultTest"] = dt
        else:
            cfg["defaultTest"] = {"options": {"provider": spec}} if dt is None else dt
        tests = cfg.get("tests")
        if isinstance(tests, list):
            cfg["tests"] = [walk(t) if isinstance(t, dict) else t for t in tests]
            files = [p for t in tests if isinstance(t, str)
                     for p in _expand(cdir, t if t.startswith("file://") else "file://" + t)]
        elif isinstance(tests, str):
            files = _expand(cdir, tests if tests.startswith("file://") else "file://" + tests)
        else:
            files = []
        for f in files:
            if f.is_file() and f.suffix in (".yaml", ".yml", ".json"):
                data = walk(_load_data(f))
                text = (json.dumps(data, indent=2, ensure_ascii=False) if f.suffix == ".json"
                        else _yaml().safe_dump(data, sort_keys=False, allow_unicode=True, width=10 ** 6))
                f.write_text(text, encoding="utf-8")
        return cfg

    @staticmethod
    def _copy_refs(base: Path, stage: Path, config_path: Path, refs: List[Path]) -> None:
        """Copy the config and what it references. A code file brings its whole directory
        (a Python or JS assertion may import its neighbours)."""
        todo = {config_path}
        for p in refs:
            todo.add(p)
            if p.is_file() and p.suffix in CODE_EXT:
                todo.update(q for q in p.parent.iterdir() if q.is_file())
        for p in sorted(todo):
            dest = stage / p.relative_to(base)
            if p.is_dir():
                shutil.copytree(p, dest, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns(".git", "node_modules", "__pycache__", ".env*"))
            elif p.is_file() and not p.name.startswith(".env"):
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dest)

    def _stage_prompts(self, cfg: Dict[str, Any], cdir: Path, stage: Path) -> Dict[str, Any]:
        raw = cfg.get("prompts")
        if raw is None:
            raise PromptfooError("config has no prompts")
        items = raw if isinstance(raw, list) else [raw]
        self.prompts = []
        out: List[Any] = []
        n = 0
        for item in items:
            label = ""
            ref: Any = item
            if isinstance(item, dict):
                label = str(item.get("label") or "")
                ref = item.get("id") or item.get("raw")
                if item.get("raw") is not None and not str(item.get("raw")).startswith("file://"):
                    ref = None  # a {raw: ...} entry is inline text
            if isinstance(ref, str) and ref.startswith("file://"):
                path, fn = _split_fn(_strip_file(ref))
                files = _expand(cdir, ref)
                if fn or any(f.suffix in CODE_EXT for f in files):
                    self.prompts.append(PromptEntry("code", [], label or ref))
                else:
                    rel = [f.relative_to(stage).as_posix() for f in files if f.is_file()]
                    self.prompts.append(PromptEntry("file", rel, label or ref))
                out.append(item)
                continue
            text = item.get("raw") if isinstance(item, dict) else item
            if isinstance(text, str):
                n += 1
                f = cdir / INLINE_DIR / f"prompt-{n}.txt"
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(text, encoding="utf-8")
                rel_from_cfg = f.relative_to(cdir).as_posix()
                entry: Any = f"file://{rel_from_cfg}"
                # Keep promptfoo's label stable: an inline prompt's default label is its text.
                entry = {"id": entry, "label": label or _short(text, 80)}
                self.prompts.append(PromptEntry("inline", [f.relative_to(stage).as_posix()], label or _short(text)))
                out.append(entry)
                continue
            self.prompts.append(PromptEntry("other", [], label or _short(json.dumps(item, default=str))))
            out.append(item)
        cfg = dict(cfg)
        cfg["prompts"] = out
        self.multi_prompt = len(out) > 1
        return cfg

    def _cases(self, cfg: Dict[str, Any], cdir: Path, stage: Path) -> List[Case]:
        default = cfg.get("defaultTest") or {}
        if isinstance(default, str) and default.startswith("file://"):
            default = _load_data(_expand(cdir, default)[0]) or {}
        if not isinstance(default, dict):
            default = {}
        raw_tests = cfg.get("tests")
        if raw_tests is None:
            raw_tests = []
        if not isinstance(raw_tests, list):
            raw_tests = [raw_tests]
        tests: List[Dict[str, Any]] = []
        for t in raw_tests:
            if isinstance(t, str):
                for p in _expand(cdir, t if t.startswith("file://") else "file://" + t):
                    tests.extend(_load_tests_file(p))
            elif isinstance(t, dict):
                tests.append(t)
        cases: List[Case] = []
        self.case_keys = {}
        d_asserts = _flatten_asserts(default.get("assert"))
        d_vars = default.get("vars") if isinstance(default.get("vars"), dict) else {}
        for i, t in enumerate(tests):
            variables = {**d_vars, **(t.get("vars") if isinstance(t.get("vars"), dict) else {})}
            asserts = d_asserts + _flatten_asserts(t.get("assert"))
            threshold = t.get("threshold")
            options = {**(default.get("options") or {}), **(t.get("options") or {})}
            desc = str(t.get("description") or "")
            combos = _expand_vars(variables)
            for j, v in enumerate(combos):
                name = desc or f"test {i + 1}"
                if len(combos) > 1:
                    name += f" [{_short(_canon(v), 40)}]"
                if name in {c.name for c in cases}:
                    name += f" #{i + 1}.{j + 1}"
                self.case_keys[(desc, _canon(v))] = name
                graders: List[Grader] = []
                for k, a in enumerate(asserts):
                    atype = str(a.get("type") or "")
                    if not atype:
                        continue
                    gname = str(a.get("metric") or f"{k + 1}:{atype}")
                    if gname in {g.name for g in graders}:  # a shared metric must not let a PASS hide an UNKNOWN judge
                        gname = f"{k + 1}:{atype}"
                    gcfg = {key: val for key, val in a.items() if key not in ("type", "weight")}
                    gcfg["_vars"] = v
                    w = a.get("weight", 1)
                    graders.append(Grader(name=gname, type=PREFIX + atype,
                                          weight=float(1 if w is None else w), config=gcfg, body=""))
                meta: Dict[str, Any] = {"vars": v, "test_index": i}
                if threshold is not None:
                    meta["threshold"] = float(threshold)
                if options.get("transform") or t.get("transform"):
                    meta["transform"] = True
                # The echo probe repeats the test's input, not the template: a template
                # that states its own sign-off would otherwise make every check for it null-pass.
                prompt = "\n".join(str(x) for x in v.values() if isinstance(x, (str, int, float)))
                cases.append(Case(name=name, directory=cdir, prompt=prompt, graders=graders, meta=meta))
        return cases

    # ---- subject -----------------------------------------------------------

    def subject_files(self, suite: Suite) -> List[Path]:
        files: List[Path] = []
        for pe in self.prompts:
            if pe.kind not in ("file", "inline"):
                continue
            for rel in pe.files:
                p = suite.root / rel
                if p.is_file() and p not in files:
                    if not self.files_glob or fnmatch.fnmatch(rel, self.files_glob):
                        files.append(p)
        # --subject: files the config loads through vars (a SKILL.md, a system prompt) are subject too.
        for pattern in self.subject_globs:
            for p in sorted(suite.root.rglob("*")):
                rel = p.relative_to(suite.root).as_posix()
                if p.is_file() and fnmatch.fnmatch(rel, pattern) and p not in files and not rel.startswith(INLINE_DIR):
                    if not self.files_glob or fnmatch.fnmatch(rel, self.files_glob):
                        files.append(p)
        return files

    def results_rel(self, suite: Suite) -> Optional[str]:
        return None

    def repair_mutant(self, rel: str, original: str, patched: str) -> Optional[Tuple[str, str]]:
        """(patched text, note) for a mutant that can run, or None to drop it. See the module docstring."""
        before = list(dict.fromkeys(_VAR.findall(original)))
        after = set(_VAR.findall(patched))
        lost = [v for v in before if v not in after]
        if _block_balance(original) == 0 and _block_balance(patched) != 0:
            return None
        suffix = Path(rel).suffix.lower()
        if suffix in CHAT_PROMPT_EXT:
            if lost:
                return None
            try:
                if suffix == ".json":
                    json.loads(patched)
                elif suffix == ".jsonl":
                    [json.loads(x) for x in patched.splitlines() if x.strip()]
                else:
                    _yaml().safe_load(patched)
            except Exception:
                return None
            return patched, ""
        if not lost:
            return patched, ""
        tail = "\n".join("{{" + v + "}}" for v in lost)
        sep = "" if patched.endswith("\n") or not patched else "\n"
        note = "; kept template variable(s) " + ", ".join("{{" + v + "}}" for v in lost)
        return patched + sep + tail + "\n", note

    # ---- running -----------------------------------------------------------

    def command(self, workdir: Path, out_json: Path) -> List[str]:
        argv = [self.promptfoo_bin, "eval", "-c", str(workdir / self.config_rel), "-o", str(out_json),
                "--no-cache", "--no-progress-bar", "--no-table", "--no-write", "--no-share",
                "-j", str(self.max_concurrency)]
        if self.runs > 1:
            argv += ["--repeat", str(self.runs)]
        g = self._grader_arg()
        if g:
            argv += ["--grader", g]
        return argv + self.promptfoo_args

    def describe_command(self, target: Path) -> str:
        return " ".join(self.command(target, Path("<out>/result.json")))

    def env(self, out_dir: Path) -> Dict[str, str]:
        env = child_env(self.inherit_env, self.pass_env)
        env.update({"PROMPTFOO_DISABLE_TELEMETRY": "1", "PROMPTFOO_DISABLE_UPDATE": "1",
                    "PROMPTFOO_CACHE_ENABLED": "false", "LITMUS_COST_LEDGER": str(out_dir.resolve() / "costs.jsonl")})
        if self.grader and self.grader.startswith(CLAUDE_CLI_PROVIDER):
            env["LITMUS_CLAUDE_MODEL"] = self.grader[len(CLAUDE_CLI_PROVIDER) + 1:] or self.model or "haiku"
        return env

    def run(self, workdir: Path, suite: Suite, out_dir: Path, label: str) -> SuiteRun:
        out_dir.mkdir(parents=True, exist_ok=True)
        out_json = out_dir.resolve() / "result.json"
        out_json.unlink(missing_ok=True)
        ledger = out_dir.resolve() / "costs.jsonl"
        ledger.unlink(missing_ok=True)
        cwd = (workdir / self.config_rel).parent
        res = self.runner(self.command(workdir, out_json), cwd, self.timeout, label, env=self.env(out_dir))
        (out_dir / "stderr.txt").write_text(redact((res.stderr or "") + (res.stdout or "")[-4000:]), encoding="utf-8")
        if res.returncode == 124:  # litmus killed the runner: whatever it wrote is incomplete
            return SuiteRun(ok=False, error=f"timed out: {redact(res.stderr or '').strip()}")
        if not out_json.is_file():
            why = (res.stderr or res.stdout or "").strip().splitlines()[-1:] or [f"exit {res.returncode}"]
            return SuiteRun(ok=False, error=f"no result written (exit {res.returncode}): {why[0]}")
        try:
            doc = json.loads(out_json.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return SuiteRun(ok=False, error=f"result is not JSON: {exc}")
        self._roots = sorted({str(workdir), str(workdir.resolve())}, key=len, reverse=True)
        run = parse_promptfoo_result(doc, res.returncode, self.case_name)
        ledger_cost = _ledger_cost(ledger)
        if ledger_cost is not None:
            run.cost_usd = ledger_cost  # includes judge calls, which promptfoo's per-row cost leaves out
        return run

    def case_name(self, row: Dict[str, Any], doc: Dict[str, Any]) -> str:
        tc = row.get("testCase") or {}
        desc = str(tc.get("description") or "")
        raw_vars = row.get("vars") if isinstance(row.get("vars"), dict) else tc.get("vars")
        variables: Dict[str, Any] = raw_vars if isinstance(raw_vars, dict) else {}
        canon = _canon(variables)
        name = self.case_keys.get((desc, canon))
        if name is None:
            # promptfoo can rewrite file:// vars to absolute paths in the staged copy. Strip the
            # staging root so that the key is the same in the baseline and in every mutant run,
            # and add a hash of the full vars so that tests with a long shared prefix stay apart.
            for root in self._roots:
                canon = canon.replace(root, "<suite>")
            digest = hashlib.sha1(canon.encode("utf-8")).hexdigest()[:8]
            name = (desc or "test") + f" [{_short(canon, 40)} #{digest}]"
        if self.multi_prompt:
            name = f"prompt {int(row.get('promptIdx', 0)) + 1} :: {name}"
        if self.multi_provider:
            prov = row.get("provider") or {}
            name = f"{prov.get('label') or prov.get('id')} :: {name}"
        return name


def _block_balance(text: str) -> int:
    return len(_BLOCK_OPEN.findall(text)) - len(_BLOCK_END.findall(text))


def _ledger_cost(path: Path) -> Optional[float]:
    if not path.is_file():
        return None
    total = 0.0
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            total += float(json.loads(line).get("cost_usd") or 0)
        except (ValueError, AttributeError):
            continue
    return total


def _default_name(row: Dict[str, Any], doc: Dict[str, Any]) -> str:
    tc = row.get("testCase") or {}
    return f"{tc.get('description') or 'test'} [{_short(_canon(row.get('vars') or {}), 40)}]"


def parse_promptfoo_result(doc: Dict[str, Any], returncode: int = 0, name_fn: Any = None) -> SuiteRun:
    """Turn `promptfoo eval -o result.json` output into a SuiteRun."""
    name_fn = name_fn or _default_name
    results = doc.get("results")
    if not isinstance(results, dict) or not isinstance(results.get("results"), list):
        return SuiteRun(ok=False, error="not a promptfoo eval JSON output (no results.results)", raw=doc)
    rows = results["results"]
    cost = sum(float(r.get("cost") or 0) for r in rows)
    if returncode not in _NORMAL_EXITS:
        return SuiteRun(ok=False, error=f"promptfoo eval exited {returncode}", cost_usd=cost, raw=doc)
    if not rows:
        return SuiteRun(ok=False, error="promptfoo ran no test rows", cost_usd=cost, raw=doc)
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        grouped.setdefault(name_fn(r, doc), []).append(r)
    cases: Dict[str, CaseRun] = {}
    for name, rs in grouped.items():
        errors = [r for r in rs if _is_error(r)]
        scores = [1.0 if r.get("success") else 0.0 for r in rs]
        err = None
        if errors:
            e = errors[0]
            why = str(e.get("error") or (e.get("response") or {}).get("error") or "error")
            err = f"{len(errors)} row(s) errored: {_short(why, 160)}"
        cases[name] = CaseRun(score=None if errors else sum(scores) / len(scores), error=err,
                              run_scores=None if errors else scores)
    return SuiteRun(ok=True, cases=cases, cost_usd=cost, raw=doc)


def _is_error(row: Dict[str, Any]) -> bool:
    """promptfoo's failureReason 2 is ERROR (provider, render or grader failure), 1 is an assertion failure."""
    if row.get("failureReason") == 2:
        return True
    resp = row.get("response") or {}
    return bool(resp.get("error")) and not row.get("success") and row.get("failureReason") != 1
