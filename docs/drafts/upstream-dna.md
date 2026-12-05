<!-- DRAFT. Not filed. For the maintainers of AcademySoftwareFoundation/dna to review first. -->

# Notes eval (iteration_01): a static scan, and why a mutation run was not possible on Haiku

Hi, and thanks for publishing the notes-generation eval with its reference
notes. I ran [litmus](https://github.com/OrenSegal/litmus), a mutation
tester for eval suites, on
`evals/promptfoo/20260620/iteration_01/promptfooconfig.yaml` at commit
`e16d760`. The result is mostly a null, and I report it as one. This is not
a bug report, and you can close this if it is not useful.

## Static scan (no model, all 7 tests, 84 assertions)

- No assertion that cannot fail, and no test that a do-nothing answer
  (empty, "Done.", a refusal) passes.
- The 56 `not-contains` checks in `defaultTest` pass on an empty answer.
  That is how exclusion checks work, and each test also has positive checks,
  so this is not a problem.
- One positive check passes on an answer that only repeats the input:
  `icontains-all [tree, smoke, prisoners]` in
  "TST_010_0030 — Comp/FX, foreground tree removal and fire bloom". All
  three words are in the transcript, so a model that copies the transcript
  passes this check. The `factuality` and `llm-rubric` checks in the same
  test still guard it.

## Mutation run: not possible on my setup

My plan (written before the run) used Claude Haiku as both model and judge,
not `claude-opus-4-6`, because of a spend cap. On the original
`prompts/notes_v5.txt`, no test passed 3 of 3 times on Haiku:

| Test | Passes of 3 |
|---|---|
| TST_010_0010 | 1 |
| TST_010_0020 | 0 |
| TST_010_0030 | 0 |
| TST_010_0040 | 2 |
| TST_020_0010 | 0 |
| TST_020_0020 | 2 |
| TST_020_0030 | 0 |

(The table shows the pass fraction × 3.) The failures were real assertion
failures, not errors. The most frequent ones were the `defaultTest`
`llm-rubric` ("The output must satisfy ALL of the following..."), the
per-test rubrics, `factuality`, and `icontains-all`. A mutation test needs
tests that pass on the original prompt, so litmus ran no mutants. This says
nothing about how strong the suite is on Opus 4.6, which is the model it
was written for.

If you run it on your own provider, the command below gives the mutation
score for `notes_v5.txt`.

## Reproduce

```bash
pip install git+https://github.com/OrenSegal/litmus   # litmus 0.4.0 or later
cd evals/promptfoo/20260620/iteration_01
litmus vacuity promptfooconfig.yaml
litmus mutate promptfooconfig.yaml --files 'prompts/notes_v5.txt' \
  --promptfoo-arg=--filter-prompts --promptfoo-arg=notes_v5 \
  --max-sites 2 --max-mutants 14 --runs 3 --kill-rule majority --yes
```

Full report:
<https://github.com/OrenSegal/litmus/blob/claude/legit-external-evidence/docs/scores/external-2026-12-05/dna/report.md>
