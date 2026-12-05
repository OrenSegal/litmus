"""Offline checks for promptfoo assertions: which ones cannot fail.

promptfoo assertions grade one model output (a string). Many of them are
deterministic string checks, so litmus can grade them against the same
do-nothing outputs it uses for `claude plugin eval` graders (an empty reply,
"Done.", a refusal, the prompt echoed back) without a model.

Semantics follow promptfoo's documented assertion types and, where the docs
are silent, its source (promptfoo 0.127, `dist/src/evaluator-*.js`):

- `not-<type>` inverts `<type>`.
- `weight: 0` forces the assertion's result to pass (`applyAssertionWeight`),
  so a weight-0 assertion can never fail its test.
- A test passes when every assertion passes, or, with a test `threshold`, when
  the weighted mean score reaches it.

Model-graded types (`llm-rubric`, `factuality`, `g-eval`, `similar`, ...) are
always UNKNOWN on probes: litmus never calls a judge. `javascript` and
`python` assertions are never executed. litmus only proves the trivial cases
(a body that is the literal `true`), and reports the rest UNKNOWN.

A grader produced by the promptfoo adapter has `type` `promptfoo:<type>` and
keeps the raw assertion in `config`.
"""

from __future__ import annotations

import json
import re
from typing import Any, List, Optional, Tuple

from .graders import GraderResult, Outcome, ProbeRun, UntranslatableRegex, js_regex
from .models import Grader
from .regex import RegexTimeout, search_any

__all__ = ["PREFIX", "evaluate", "static", "is_guard", "weak_rubric", "base_type", "inverse", "render"]

PREFIX = "promptfoo:"
REGEX_TIMEOUT = 2.0

# Types that need a model (a judge, an embedding or a classifier). Never graded offline.
MODEL_GRADED = {
    "llm-rubric", "model-graded-closedqa", "model-graded-factuality", "factuality", "g-eval", "similar",
    "answer-relevance", "context-faithfulness", "context-recall", "context-relevance", "conversation-relevance",
    "classifier", "moderation", "select-best", "max-score", "pi", "search-rubric", "human", "trajectory:goal-success",
    "guardrails", "llm-as-judge",
}
# Types that do not look at the output text. A do-nothing run is cheap and
# fast, so on probes they pass; they never show that the prompt did its job.
NOT_OUTPUT = {"cost", "latency", "finish-reason", "perplexity", "perplexity-score"}
_CODE = {"javascript", "python", "ruby", "webhook"}
_ALWAYS_TRUE = re.compile(r"^\s*(?:return\s+)?(?:true|True|!0|!!1|1)\s*;?\s*$")
_ALWAYS_FALSE = re.compile(r"^\s*(?:return\s+)?(?:false|False|!1|0)\s*;?\s*$")
_TEMPLATE = re.compile(r"\{\{\s*([A-Za-z_][\w.]*)\s*\}\}")
# A rubric made only of these words names no property a specific output could
# lack: "The response is helpful and relevant." Heuristic, reported, never fails CI.
_GENERIC = set("""a an the and or of to is are be it its this that response output answer reply text model assistant
helpful relevant good appropriate coherent reasonable sensible clear useful polite friendly professional well written
high quality makes sense accurate correct complete fluent natural grammatical concise informative engaging
""".split())


def base_type(g: Grader) -> str:
    t = g.type[len(PREFIX):] if g.type.startswith(PREFIX) else g.type
    return t[4:] if t.startswith("not-") else t


def inverse(g: Grader) -> bool:
    t = g.type[len(PREFIX):] if g.type.startswith(PREFIX) else g.type
    return t.startswith("not-")


def render(value: Any, variables: dict) -> Tuple[Optional[str], str]:
    """Substitute `{{ var }}` from the test's vars. Anything more complex is not rendered."""
    if not isinstance(value, str):
        return None, "value is not a string"
    if value.startswith("file://"):
        return None, "value is loaded from a file"

    def sub(m: "re.Match[str]") -> str:
        cur: Any = variables
        for part in m.group(1).split("."):
            if not isinstance(cur, dict) or part not in cur:
                raise KeyError(m.group(1))
            cur = cur[part]
        return str(cur)

    try:
        out = _TEMPLATE.sub(sub, value)
    except KeyError as exc:
        return None, f"template variable {exc} is not in the test's vars"
    if "{{" in out or "{%" in out:
        return None, "nunjucks template litmus does not render"
    return out, ""


def _values(g: Grader) -> Tuple[Optional[List[str]], str]:
    raw = g.config.get("value")
    variables = g.config.get("_vars") or {}
    items = raw if isinstance(raw, list) else [raw]
    out = []
    for it in items:
        s, why = render(it if not isinstance(it, (int, float)) else str(it), variables)
        if s is None:
            return None, why
        out.append(s)
    return out, ""


def _base_pass(g: Grader, output: str) -> Tuple[Optional[bool], str]:
    """Outcome of the non-inverted assertion on `output`; None when litmus cannot tell."""
    t = base_type(g)
    if t in MODEL_GRADED or t.startswith("model-graded") or t.startswith("trajectory"):
        return None, f"{t} needs a judge model"
    if t in _CODE:
        return None, f"{t} assertions are not executed offline"
    if t in NOT_OUTPUT:
        return True, f"{t} does not check the output text; a do-nothing run is cheap and fast"
    if t in ("is-json",):
        try:
            json.loads(output)
            return True, "output parses as JSON"
        except ValueError:
            return False, "output is not JSON"
    if t == "word-count":
        v = g.config.get("value")
        n = len(output.split())
        if isinstance(v, (int, float)):
            return n == int(v), f"{n} words"
        if isinstance(v, dict):
            lo, hi = v.get("min"), v.get("max")
            return (lo is None or n >= int(lo)) and (hi is None or n <= int(hi)), f"{n} words"
        return None, "word-count value not understood"
    vals, why = _values(g)
    if vals is None:
        return None, why
    if t == "equals":
        return output == vals[0], "equals"
    if t == "contains":
        return vals[0] in output, "contains"
    if t == "icontains":
        return vals[0].lower() in output.lower(), "icontains"
    if t == "starts-with":
        return output.startswith(vals[0]), "starts-with"
    if t == "contains-any":
        return any(v in output for v in vals), "contains-any"
    if t == "icontains-any":
        return any(v.lower() in output.lower() for v in vals), "icontains-any"
    if t == "contains-all":
        return all(v in output for v in vals), "contains-all"
    if t == "icontains-all":
        return all(v.lower() in output.lower() for v in vals), "icontains-all"
    if t == "regex":
        try:
            py, flags = js_regex(vals[0], "")
        except UntranslatableRegex as exc:
            return None, str(exc)
        try:
            return search_any(py, [output], REGEX_TIMEOUT, flags), f"regex /{vals[0]}/"
        except RegexTimeout:
            return None, "regex timed out"
    return None, f"assertion type {t!r} is not modelled offline"


def evaluate(g: Grader, run: ProbeRun) -> GraderResult:
    if g.weight == 0:
        return GraderResult(Outcome.PASS, "weight 0: promptfoo forces the result to pass")
    ok, why = _base_pass(g, run.last_message)
    if ok is None:
        return GraderResult(Outcome.UNKNOWN, why)
    if inverse(g):
        ok = not ok
    return GraderResult(Outcome.PASS if ok else Outcome.FAIL, why)


def static(g: Grader) -> Optional[Tuple[str, str]]:
    """A proof that the assertion cannot fail (VACUOUS) or cannot pass (ALWAYS_FAILS), or None."""
    t, inv = base_type(g), inverse(g)
    if g.weight == 0:
        return ("VACUOUS", "weight: 0 forces the assertion to pass, so it can never fail its test")
    if t in NOT_OUTPUT:
        return None
    if t in _CODE:
        body = g.config.get("value")
        if isinstance(body, str) and not body.startswith("file://"):
            if _ALWAYS_TRUE.match(body):
                return ("ALWAYS_FAILS", f"inverted {t} body is constantly true") if inv else \
                    ("VACUOUS", f"{t} body is the constant `{body.strip()}`, so it passes on any output")
            if _ALWAYS_FALSE.match(body):
                return ("VACUOUS", f"inverted {t} body is constantly false") if inv else \
                    ("ALWAYS_FAILS", f"{t} body is the constant `{body.strip()}`")
        return None
    raw = g.config.get("value")
    if t in ("contains", "icontains", "starts-with") and raw == "":
        return ("ALWAYS_FAILS", f"not-{t} with an empty value can never hold") if inv else \
            ("VACUOUS", f"{t} with an empty value passes on any output")
    if t in ("contains-any", "icontains-any") and isinstance(raw, list):
        if "" in raw and not inv:
            return ("VACUOUS", f"{t} lists an empty string, which every output contains")
    if t in ("contains-all", "icontains-all") and isinstance(raw, list) and not raw and not inv:
        return ("VACUOUS", f"{t} with an empty list passes on any output")
    if t == "regex" and isinstance(raw, str) and "{{" not in raw:
        try:
            py, flags = js_regex(raw, "")
        except UntranslatableRegex:
            return None
        if re.search(py, "", flags) is not None:
            return ("ALWAYS_FAILS", "not-regex pattern matches the empty string, so it can never hold") if inv \
                else ("VACUOUS", "regex matches the empty string, so it passes on any output")
    return None


def is_guard(g: Grader) -> bool:
    """An absence check: meant to pass when the output lacks something."""
    return inverse(g) and base_type(g) not in MODEL_GRADED


def weak_rubric(g: Grader) -> bool:
    """Heuristic: an `llm-rubric` that names nothing an output could get wrong."""
    if base_type(g) not in ("llm-rubric", "g-eval", "model-graded-closedqa"):
        return False
    v = g.config.get("value")
    if not isinstance(v, str) or v.startswith("file://"):
        return False
    words = [w.lower() for w in re.findall(r"[A-Za-z']+", v)]
    return len(words) < 3 or all(w in _GENERIC for w in words)
