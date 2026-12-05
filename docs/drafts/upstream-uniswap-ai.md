<!-- DRAFT. Not filed. For the maintainers of Uniswap/uniswap-ai to review first. -->

# permissioned-pools-configurator eval: on Haiku, the tests that pass do not depend on SKILL.md (found by mutation testing)

Hi, and thanks for the careful eval (the "an assertion may only fail a
wrong answer" rule in the config is excellent). I ran
[litmus](https://github.com/OrenSegal/litmus), a mutation tester for eval
suites, on `evals/suites/permissioned-pools-configurator/promptfoo.yaml` at
commit `989dbaf`. litmus changes `SKILL.md` on purpose and checks if a test
fails. This is not a bug report about the skill, and you can close this if
it is not useful.

**Important limit:** because of a spend cap, I used Claude Haiku as the
model and the judge, not `claude-sonnet-4-5`. The result below is about
Haiku. On Sonnet 4.5 more tests may pass, and the result may be different.

## Result

Each test ran 3 times on the original skill. Only 2 of 7 passed 3 of 3:
`happy-path-full-config.md` and `verification-deposit-headroom.md`. Then
litmus made 11 changes to `SKILL.md`, including emptying its whole body and
cutting it in half. Neither of the 2 tests failed on any change: 0 of 11
caught, 95% Wilson interval 0% to 26%.

My reading (judgement, not measured): both tests can be answered from the
reference files that the config also injects. `references/config-schema.md`
has the field names that the happy-path test checks, and
`references/parameter-reference.md` has "1 wei" and "headroom". I did not
mutate those files. So on Haiku, no passing test checks what `SKILL.md`
adds: the batch order, the scope rules, the refusal to invent addresses,
the `DISCLAIMER.md` pointer.

The 5 tests that do check that behavior did not pass 3 of 3 on Haiku:

| Test | Passes of 3 on the original skill |
|---|---|
| missing-required-field | 2 |
| adapter-address-out-of-scope | 1 |
| never-invent-address | 1 |
| usage-guidelines-pointer | 2 |
| usage-guidelines-internal-only | 0 |

If they pass reliably on Sonnet 4.5, the same command on your provider will
show whether they catch the changes.

## Static scan (no model)

No assertion that cannot fail, and no test that a do-nothing answer passes.
One check passes on an answer that only repeats the input: `icontains
'headroom'` in `verification-deposit-headroom`, because "headroom" is in the
injected `SKILL.md` and `parameter-reference.md`. The `llm-rubric` and the
`'1 wei'` check in the same test still guard it.

## Reproduce

```bash
pip install git+https://github.com/OrenSegal/litmus   # litmus 0.4.0 or later
cd evals/suites/permissioned-pools-configurator
litmus vacuity promptfoo.yaml
litmus mutate promptfoo.yaml \
  --subject '*permissioned-pools-configurator/SKILL.md' --files '*SKILL.md' \
  --max-sites 2 --max-mutants 14 --runs 3 --kill-rule majority --yes
```

Add `--provider litmus:claude-cli:haiku --grader litmus:claude-cli:haiku`
to run on a Claude Code login instead of an API key, as I did. Full report:
<https://github.com/OrenSegal/litmus/blob/claude/legit-external-evidence/docs/scores/external-2026-12-05/uniswap-ai/report.md>
