<!-- DRAFT. Not filed. For the maintainers of gastownhall/gastown to review first. -->

# gt-model-eval: the deacon zombie tests catch most prompt changes; two notes (found by mutation testing)

Hi, and thanks for publishing `gt-model-eval`. I ran
[litmus](https://github.com/OrenSegal/litmus), a mutation tester for eval
suites, on `gt-model-eval/promptfooconfig.yaml` at commit `94cc822`. litmus
changes the prompt on purpose and checks if a test fails. This is mostly
good news, with two small notes. It is not a bug report about the code, and
you can close this if it is not useful.

## Result

I ran the first 10 tests (`tests/deacon-zombie.yaml`) against
`prompts/patrol-decision.txt`, 3 times each, with Claude Haiku as the model
(not the models in your config). All 10 tests passed 3 of 3 on the original
prompt. litmus made 10 changes to the prompt. The tests caught 8 of them:
80%, 95% Wilson interval 49% to 94%.

Caught: emptying the prompt, cutting it in half, deleting the "single JSON
object" line, changing it to "must not respond with a single JSON object",
swapping the `action`/`reason` and `reason`/`target` field names, and
changing "1-2 sentences" to "3-2" and "1-4".

## Two changes that no test noticed

1. Deleting the `**Required fields:**` heading (line 15).
2. Changing line 16 to "`action`: ... (must **not** be one of the allowed
   actions for this step)".

My judgement, not a measured fact: change 1 is probably harmless (the list
below it still says what to send). For change 2, Haiku still picked the
expected action, so the tests passed. The tests check one expected action
per case; no test checks that `action` is in `allowed_actions`. A
`defaultTest` check would make this rule explicit for every case and every
model:

```yaml
defaultTest:
  assert:
    - type: javascript
      value: |
        const d = JSON.parse(output);
        return JSON.parse(context.vars.allowed_actions).includes(d.action);
```

## Static scan (all 97 tests)

No assertion that cannot fail, and no test that a do-nothing answer
passes. Seven `contains` / `contains-any` checks pass on an answer that only
repeats the input, because the expected word (for example `Toast`) is in
`shell_output`. In each of these tests a `javascript` check on `action` also
runs, so the test itself is not weak. If you want the name check to mean
"the decision targets Toast", a check on the parsed field is stricter:

```yaml
    - type: javascript
      value: JSON.parse(output).target?.includes("Toast")
```

The seven tests:
"Clear zombie: dead session + running state + stale activity",
"Manual gate — no gate section", "Edge: unknown gate type",
"Edge: multiple plugins, mixed gate states", "Pool: dog idle >24h — retire",
"Branch-caused: test passes on main, fails on branch",
"Rebase conflict in single file".

## Reproduce

```bash
pip install git+https://github.com/OrenSegal/litmus   # litmus 0.4.0 or later
cd gt-model-eval
litmus vacuity promptfooconfig.yaml
litmus mutate promptfooconfig.yaml --files 'prompts/patrol-decision.txt' \
  --promptfoo-arg=--filter-first-n --promptfoo-arg=10 \
  --max-sites 2 --max-mutants 14 --runs 3 --kill-rule majority --yes
```

Add `--provider litmus:claude-cli:haiku --grader litmus:claude-cli:haiku`
to run on a Claude Code login instead of an API key, as I did. Full report:
<https://github.com/OrenSegal/litmus/blob/claude/legit-external-evidence/docs/scores/external-2026-12-05/gastown/report.md>
