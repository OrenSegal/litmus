"""A promptfoo Python provider that answers through `claude -p` (the Claude Code CLI).

litmus's promptfoo adapter uses it for `--provider litmus:claude-cli[:model]`
and `--grader litmus:claude-cli[:model]`, so a mutation run can use a Claude
login instead of an API key. promptfoo imports this file and calls `call_api`.
It must not import litmus: promptfoo loads it as a standalone module.

The call runs with no tools, no MCP servers, no settings files and a fixed
neutral system prompt, so the model sees the rendered promptfoo prompt and
nothing else. A chat-format prompt (a JSON list of {role, content}) sends its
system messages as the system prompt and the rest as the user turn.

Each call appends {"cost_usd": ...} to $LITMUS_COST_LEDGER when it is set. The
cost is the CLI's own `total_cost_usd`, a list-price figure.
"""

import json
import os
import subprocess
import time
from typing import Any, Dict, Optional, Tuple

SYSTEM = "You are a helpful assistant."


def _split_chat(prompt: str) -> Tuple[str, str]:
    try:
        msgs = json.loads(prompt)
    except (ValueError, TypeError):
        return SYSTEM, prompt
    if not isinstance(msgs, list) or not all(isinstance(m, dict) and "content" in m for m in msgs):
        return SYSTEM, prompt
    system = "\n\n".join(str(m["content"]) for m in msgs if m.get("role") == "system") or SYSTEM
    rest = [m for m in msgs if m.get("role") != "system"]
    if len(rest) == 1:
        return system, str(rest[0]["content"])
    return system, "\n\n".join(f"{m.get('role', 'user').upper()}: {m['content']}" for m in rest)


def call_api(prompt: str, options: Optional[Dict[str, Any]] = None,
             context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = (options or {}).get("config") or {}
    model = cfg.get("model") or os.environ.get("LITMUS_CLAUDE_MODEL") or "haiku"
    system, user = _split_chat(prompt)
    argv = [os.environ.get("LITMUS_CLAUDE_BIN", "claude"), "-p", user, "--model", str(model),
            "--system-prompt", system, "--tools", "", "--strict-mcp-config", "--setting-sources", "",
            "--no-session-persistence", "--output-format", "json"]
    last = ""
    for attempt in range(3):
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=float(cfg.get("timeout", 180)))
        except subprocess.TimeoutExpired:
            last = "claude -p timed out"
            continue
        try:
            d = json.loads(p.stdout)
        except ValueError:
            last = f"claude -p exited {p.returncode}: {(p.stderr or p.stdout).strip()[-300:]}"
            time.sleep(2 * (attempt + 1))
            continue
        cost = float(d.get("total_cost_usd") or 0)
        ledger = os.environ.get("LITMUS_COST_LEDGER")
        if ledger:
            with open(ledger, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"cost_usd": cost, "model": str(model)}) + "\n")
        if d.get("is_error"):
            last = f"claude -p error: {str(d.get('result'))[:300]}"
            time.sleep(2 * (attempt + 1))
            continue
        return {"output": d.get("result") or "", "cost": cost}
    return {"error": last}
