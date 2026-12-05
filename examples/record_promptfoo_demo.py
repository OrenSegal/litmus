"""Copy the results of a real promptfoo mutation run into replay recordings.

Unlike examples/record_demo.py, these recordings are REAL model outputs: each
file is the `promptfoo eval -o` output of one run (the baseline or one mutant)
from a real `litmus mutate` on litmus/demo/promptfoo-demo, cut down to the fields
litmus reads. The staged config, absolute paths and token counts are dropped.

Record again after editing the demo (this spends a few cents):

    litmus mutate litmus/demo/promptfoo-demo --provider litmus:claude-cli:haiku \\
        --grader litmus:claude-cli:haiku --allow-vacuous --yes --out /tmp/pf-demo
    python3 examples/record_promptfoo_demo.py /tmp/pf-demo
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "litmus" / "demo" / "promptfoo-demo-recordings"
KEEP_ROW = ("promptIdx", "testIdx", "success", "score", "failureReason", "error", "cost", "vars")


def slim_row(r: Dict[str, Any]) -> Dict[str, Any]:
    row = {k: r[k] for k in KEEP_ROW if k in r}
    row["testCase"] = {"description": (r.get("testCase") or {}).get("description")}
    row["provider"] = {"id": "litmus:claude-cli:haiku", "label": "claude-cli-haiku"}
    row["response"] = {"output": (r.get("response") or {}).get("output")}
    comps = (r.get("gradingResult") or {}).get("componentResults") or []
    row["gradingResult"] = {"pass": (r.get("gradingResult") or {}).get("pass"),
                            "componentResults": [{"pass": c.get("pass"), "reason": c.get("reason"),
                                                  "assertion": c.get("assertion")} for c in comps]}
    return row


def main(run_dir: str) -> int:
    runs = Path(run_dir) / "runs"
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.json"):
        old.unlink()
    n = 0
    for d in sorted(runs.iterdir()):
        src = d / "result.json"
        if not src.is_file():
            continue
        doc = json.loads(src.read_text(encoding="utf-8"))
        slim = {"recorded_from": "litmus mutate litmus/demo/promptfoo-demo, provider and grader claude-cli haiku",
                "results": {"results": [slim_row(r) for r in doc["results"]["results"]]}}
        (OUT / f"{d.name}.json").write_text(json.dumps(slim, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        n += 1
    print(f"wrote {n} recording(s) to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
