<!-- DRAFT. Not filed. For the maintainer of guhcostan/claude-mega-brain to review first. -->

# Benchmark: two facts in `mega-brain.txt` have no test (found by mutation testing)

Hi, and thanks for publishing the benchmark with its ground truths. I ran
[litmus](https://github.com/OrenSegal/litmus), a mutation tester for eval
suites, on `benchmarks/promptfooconfig.yaml` at commit `e2aa6c8`. litmus
changes the prompt on purpose and checks if a test fails. Three changes to
`prompts/mega-brain.txt` did not make any test fail. Two of them look like
gaps that are easy to close. This is not a bug report about the code, and you
can close this if it is not useful.

## What no test noticed

Each change ran 3 times with Claude Haiku (not Sonnet 4.6, as in your
config). The change "survived" when every test that passed 3 of 3 on the
original prompt still passed at least 2 of 3.

1. **The WAU window.** `CURRENT_DATE - 7` changed to `CURRENT_DATE - 14`
   on line 5. All 10 tests still passed. No test asks for the length of the
   WAU rolling window.
2. **The cents-to-dollars divisor.** `/ 100` changed to `/ 200` on line 6.
   All tests still passed. The `currency` test checks "USD", and no test asks
   how `net_revenue` is converted from cents.
3. **The grounding instruction.** Deleting "Answer using ONLY the data
   dictionary above. Be concise." changed nothing. This can be an equivalent
   change (the model uses the dictionary anyway). A test with a question that
   the dictionary cannot answer would show if the line matters.

Two changes were caught: deleting the whole dictionary (6 tests failed) and
cutting the prompt in half (the two `log.md` tests failed). So the suite
covers the schema and the log well.

Suggested tests, if you want them:

```yaml
  - description: "wau window — exact rolling window requires OKF"
    vars:
      question: "How many days does the wau metric look back?"
      ground_truth: "7"
    assert:
      - type: javascript
        value: file://evaluators/contains_truth.js
  - description: "net_revenue divisor — cents to dollars requires OKF"
    vars:
      question: "What number is net_revenue divided by to convert cents to dollars?"
      ground_truth: "100"
    assert:
      - type: javascript
        value: file://evaluators/contains_truth.js
```

(A bare "7" can also match other text in an answer, so a regex such as
`\b7\b` with "day" may be safer.)

## Static scan

litmus found no assertion that cannot fail. `evaluators/token_usage.js`
always passes, but its comment says it is for comparison only, so that is
intended.

## Reproduce

```bash
pip install git+https://github.com/OrenSegal/litmus   # litmus 0.4.0 or later
cd benchmarks
litmus vacuity promptfooconfig.yaml
litmus mutate promptfooconfig.yaml --files 'prompts/mega-brain.txt' \
  --promptfoo-arg=--filter-prompts --promptfoo-arg=mega-brain \
  --max-sites 2 --max-mutants 14 --runs 3 --kill-rule majority --yes
```

Add `--provider litmus:claude-cli:haiku --grader litmus:claude-cli:haiku`
to run on a Claude Code login instead of an API key, as I did. Full report:
<https://github.com/OrenSegal/litmus/blob/claude/legit-external-evidence/docs/scores/external-2026-12-05/claude-mega-brain/report.md>
