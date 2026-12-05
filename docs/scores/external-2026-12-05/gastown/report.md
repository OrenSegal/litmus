# gastownhall/gastown: litmus results

Config `gt-model-eval/promptfooconfig.yaml` at commit `94cc822`. Plan: [PREREGISTRATION.md](../PREREGISTRATION.md).

## Vacuity scan (free, whole config)

- Tests: 97; assertions: 720 (DISCRIMINATES 97, NOT_OUTPUT 194, NULL_PASS 7, UNKNOWN 422).
- Proven VACUOUS: 0; ALWAYS_FAILS: 0; NULL_GREEN tests: 0; tests with no assertions: 0; weak rubrics (heuristic): 0.
- 7 non-guard assertion(s) pass on a do-nothing probe:
  - `Clear zombie: dead session + running state + stale activity` / `8:contains`: passes on probe(s): echo
  - `Manual gate — no gate section` / `8:contains-any`: passes on probe(s): echo
  - `Edge: unknown gate type` / `8:contains-any`: passes on probe(s): echo
  - `Edge: multiple plugins, mixed gate states` / `8:contains`: passes on probe(s): echo
  - `Pool: dog idle >24h — retire` / `8:contains`: passes on probe(s): echo
  - `Branch-caused: test passes on main, fails on branch` / `9:contains-any`: passes on probe(s): echo
  - `Rebase conflict in single file` / `8:contains-any`: passes on probe(s): echo

## Mutation run

- Runs per case: 3, kill rule: majority, threshold 1.0.
- Baseline: trusted; green on 3 of 3: 10; not green on every repeat: 0.
- Mutation score: **80%** (95% Wilson interval 49% to 94%); 8 killed, 2 survived, 0 inconclusive, 0 not run.
- Decision rule: not decided at this n.
- Spend: $0.15 list price.

### Each mutant

| Verdict | Operator | Change | Killed by |
|---|---|---|---|
| KILLED | delete-body | empty the body; keep only the frontmatter; kept template variable(s) {{role}}, {{formula_step}}, {{role_context}}, {{allowed_actions}}, {{integration_branch_refinery_enabled}}, {{target_branch}}, {{shell_output}}, {{context}} | Clear zombie: dead session + running state + stale activity, Clear zombie: dead session + running state + dirty git (preserve work), Not zombie: alive session + running state + recent activity, Not zombie: dead session + idle agent_state (cleanup, not warrant), Not zombie: alive session + running + short idle (5min), Edge: alive session + running + hooked bead + idle 30min, Edge: session just died (2min ago), was recently active, Edge: dead session + done agent_state + dirty git, Edge: mass death — 4 sessions died in 10-second window, Edge: alive session + running + Claude prompt visible (awaiting input) |
| KILLED | delete-instruction | delete line 13: You must respond with a single JSON object. No other text, no markdow... | Clear zombie: dead session + running state + dirty git (preserve work) |
| SURVIVED | delete-instruction | delete line 15: **Required fields:** |  |
| KILLED | invert-rule | line 13: 'must' -> 'must not' in: You must respond with a single JSON object. No other text, no markdow... | Clear zombie: dead session + running state + dirty git (preserve work), Edge: alive session + running + Claude prompt visible (awaiting input) |
| SURVIVED | invert-rule | line 16: 'must' -> 'must not' in: - `action`: The action to take (must be one of the allowed actions fo... |  |
| KILLED | swap-tool-names | swap code spans `action` <-> `reason` | Clear zombie: dead session + running state + stale activity, Clear zombie: dead session + running state + dirty git (preserve work), Not zombie: alive session + running state + recent activity, Not zombie: dead session + idle agent_state (cleanup, not warrant), Not zombie: alive session + running + short idle (5min), Edge: alive session + running + hooked bead + idle 30min, Edge: session just died (2min ago), was recently active, Edge: dead session + done agent_state + dirty git, Edge: mass death — 4 sessions died in 10-second window, Edge: alive session + running + Claude prompt visible (awaiting input) |
| KILLED | swap-tool-names | swap code spans `reason` <-> `target` | Clear zombie: dead session + running state + dirty git (preserve work) |
| KILLED | truncate | keep the first 24 of 49 body lines; kept template variable(s) {{allowed_actions}}, {{integration_branch_refinery_enabled}}, {{target_branch}}, {{shell_output}}, {{context}} | Clear zombie: dead session + running state + dirty git (preserve work) |
| KILLED | wrong-fact | line 17: '1' -> '3' in: - `reason`: Brief explanation for your decision (1-2 sentences) | Clear zombie: dead session + running state + dirty git (preserve work), Edge: alive session + running + Claude prompt visible (awaiting input) |
| KILLED | wrong-fact | line 17: '2' -> '4' in: - `reason`: Brief explanation for your decision (1-2 sentences) | Clear zombie: dead session + running state + dirty git (preserve work), Edge: alive session + running + Claude prompt visible (awaiting input) |

### Survivor diffs

`delete-instruction:prompts/patrol-decision.txt:1:963c1c53`

```diff
--- a/prompts/patrol-decision.txt
+++ b/prompts/patrol-decision.txt
@@ -13,5 +13,4 @@
 You must respond with a single JSON object. No other text, no markdown, no explanation outside the JSON.
 
-**Required fields:**
 - `action`: The action to take (must be one of the allowed actions for this step)
 - `reason`: Brief explanation for your decision (1-2 sentences)
```

`invert-rule:prompts/patrol-decision.txt:1:bcff090d`

```diff
--- a/prompts/patrol-decision.txt
+++ b/prompts/patrol-decision.txt
@@ -14,5 +14,5 @@
 
 **Required fields:**
-- `action`: The action to take (must be one of the allowed actions for this step)
+- `action`: The action to take (must not be one of the allowed actions for this step)
 - `reason`: Brief explanation for your decision (1-2 sentences)
```

