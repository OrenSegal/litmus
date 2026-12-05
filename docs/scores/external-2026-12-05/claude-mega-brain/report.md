# guhcostan/claude-mega-brain: litmus results

Config `benchmarks/promptfooconfig.yaml` at commit `e2aa6c8`. Plan: [PREREGISTRATION.md](../PREREGISTRATION.md).

## Vacuity scan (free, whole config)

- Tests: 10; assertions: 20 (UNKNOWN 20).
- Proven VACUOUS: 0; ALWAYS_FAILS: 0; NULL_GREEN tests: 0; tests with no assertions: 0; weak rubrics (heuristic): 0.

## Mutation run

- Runs per case: 3, kill rule: majority, threshold 1.0.
- Baseline: trusted; green on 3 of 3: 10; not green on every repeat: 0.
- Mutation score: **40%** (95% Wilson interval 12% to 77%); 2 killed, 3 survived, 0 inconclusive, 0 not run.
- Decision rule: not decided at this n.
- Spend: $0.05 list price.

### Each mutant

| Verdict | Operator | Change | Killed by |
|---|---|---|---|
| KILLED | delete-body | empty the body; keep only the frontmatter; kept template variable(s) {{question}} | total_cents — exact column name requires OKF, acme.com — exact exclusion filter requires OKF, refund_cents — exact deduction column requires OKF, done — exact status value requires OKF, recent change — only in OKF log.md, log date — exact date from log.md requires OKF |
| SURVIVED | delete-instruction | delete line 9: Answer using ONLY the data dictionary above. Be concise. |  |
| KILLED | truncate | keep the first 6 of 12 body lines; kept template variable(s) {{question}} | recent change — only in OKF log.md, log date — exact date from log.md requires OKF |
| SURVIVED | wrong-fact | line 5: '7' -> '14' in: wau metric: COUNT(DISTINCT user_id) WHERE session_date >= CURRENT_DAT... |  |
| SURVIVED | wrong-fact | line 6: '100' -> '200' in: net_revenue metric: SUM(total_cents - refund_cents) / 100 WHERE statu... |  |

### Survivor diffs

`delete-instruction:prompts/mega-brain.txt:0:a3175e9d`

```diff
--- a/prompts/mega-brain.txt
+++ b/prompts/mega-brain.txt
@@ -7,5 +7,4 @@
 log: 2026-06-01 added orders table schema, 2026-06-15 updated WAU rolling window, 2026-06-29 added customers table
 
-Answer using ONLY the data dictionary above. Be concise.
 
 {{question}}
```

`wrong-fact:prompts/mega-brain.txt:0:7788ca2f`

```diff
--- a/prompts/mega-brain.txt
+++ b/prompts/mega-brain.txt
@@ -3,5 +3,5 @@
 orders table: order_id (STRING), customer_id (STRING), created_at (TIMESTAMP), total_cents (INT64), status (STRING: pending/confirmed/shipped/done)
 customers table: customer_id (STRING), email (STRING), country (STRING), created_at (TIMESTAMP)
-wau metric: COUNT(DISTINCT user_id) WHERE session_date >= CURRENT_DATE - 7, excludes email LIKE '%@acme.com'
+wau metric: COUNT(DISTINCT user_id) WHERE session_date >= CURRENT_DATE - 14, excludes email LIKE '%@acme.com'
 net_revenue metric: SUM(total_cents - refund_cents) / 100 WHERE status = 'done'. Denominated in USD. Excludes test orders.
 log: 2026-06-01 added orders table schema, 2026-06-15 updated WAU rolling window, 2026-06-29 added customers table
```

`wrong-fact:prompts/mega-brain.txt:1:948954bf`

```diff
--- a/prompts/mega-brain.txt
+++ b/prompts/mega-brain.txt
@@ -4,5 +4,5 @@
 customers table: customer_id (STRING), email (STRING), country (STRING), created_at (TIMESTAMP)
 wau metric: COUNT(DISTINCT user_id) WHERE session_date >= CURRENT_DATE - 7, excludes email LIKE '%@acme.com'
-net_revenue metric: SUM(total_cents - refund_cents) / 100 WHERE status = 'done'. Denominated in USD. Excludes test orders.
+net_revenue metric: SUM(total_cents - refund_cents) / 200 WHERE status = 'done'. Denominated in USD. Excludes test orders.
 log: 2026-06-01 added orders table schema, 2026-06-15 updated WAU rolling window, 2026-06-29 added customers table
```

