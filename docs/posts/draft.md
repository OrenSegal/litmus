<!-- DRAFT. Not published. Every number links to a committed file. -->

# Your evals pass. Can they fail?

A green eval suite tells you that your prompt passed your tests. It does not
tell you that your tests can fail. A test that passes on any output is
green forever, and it says nothing about the prompt.

Code has an old answer to this: mutation testing. You break the code on
purpose. If no test fails, the tests do not check that part of the code.
I built [litmus](https://github.com/OrenSegal/litmus) to do the same thing
for prompts and their eval suites. It reads a promptfoo config (or a
Claude Code `claude plugin eval` suite), breaks the prompt, and runs your
evals against each broken copy.

## How it works

```mermaid
flowchart LR
  C["promptfoo config"] --> V["1. vacuity scan<br/>(offline, free)"]
  C --> B["2. baseline run<br/>(each test 3 times)"]
  B --> M["3. mutants<br/>(7 operators)"]
  M --> R["4. eval run per mutant<br/>(each test 3 times)"]
  R --> S["mutation score<br/>+ Wilson interval<br/>+ diff per survivor"]
```

1. **Vacuity scan, free.** litmus reads the assertions and finds the ones
   that cannot fail: `weight: 0`, an empty `contains`, a regex that matches
   the empty string, a `javascript` body that is the constant `true`. Then it
   runs each test against four do-nothing outputs (empty, "Done.", a
   refusal, the input repeated back). A test that one of those passes is not
   testing the prompt.
2. **Baseline.** litmus runs the unchanged suite. Only a test that passes
   on every repeat can show a kill. If no test is green, litmus stops: a
   red baseline makes every mutant meaningless.
3. **Mutants.** Seven deterministic operators: delete the body, delete one
   instruction, invert one rule ("never" to "always"), swap two tool names,
   cut the prompt in half, change one number, drop the description.
4. **Score.** The mutation score is killed / (killed + survived +
   inconclusive), with a 95% Wilson interval. A crashed or rate-limited run
   is INCONCLUSIVE. It never counts as a kill.

## The free part finds real problems

The bundled demo is a small support-bot suite. With no model and no key,
`litmus demo` finds a `javascript` assertion whose body is `true`, an
assertion with `weight: 0` (promptfoo forces it to pass), a test with no
assertions, and a test that an empty reply passes. Each of these would be
green on any prompt.

Try it:

```bash
uvx --from git+https://github.com/OrenSegal/litmus litmus demo
```

## Results on suites I did not write

I picked four public promptfoo suites by other authors, and I wrote the
plan down before the first run:
[PREREGISTRATION.md](../scores/external-2026-12-05/PREREGISTRATION.md). Each
mutant ran 3 times. A kill means a test that passed 3 of 3 on the original
failed at least 2 of 3 on the mutant. The model and the judge were Claude
Haiku for every suite, not each config's own model, because of a spend cap.

| Suite (author's repo) | Proven vacuous | Green cases | Killed / run | Score [95% Wilson] | Decision |
|---|---|---|---|---|---|
| [claude-mega-brain](../scores/external-2026-12-05/claude-mega-brain/report.md) | 0 | 10 | 2 / 5 | 40% [12%, 77%] | not decided |
| [gastown](../scores/external-2026-12-05/gastown/report.md) | 0 | 10 | 8 / 10 | 80% [49%, 94%] | not decided |
| [dna](../scores/external-2026-12-05/dna/report.md) | 0 | 0 | none | n/a | null: no green baseline on Haiku |
| [uniswap-ai](../scores/external-2026-12-05/uniswap-ai/report.md) | 0 | 2 | 0 / 11 | 0% [0%, 26%] | weak under the rule |

What this shows, and what it does not:

- **No suite had an assertion that provably cannot fail.** That is a
  null result for the static scan on these four, and I report it as one.
  It also says these authors write careful assertions.
- **Survivors point at real lines.** In claude-mega-brain, changing the WAU
  window from 7 to 14 days and the cents divisor from 100 to 200 broke no
  test. No test asks about those facts. In gastown, inverting "must be one
  of the allowed actions" broke no test, because each test checks one
  expected action, not membership in the allowed list.
- **The intervals are wide.** With 5 to 11 mutants per suite, a score of 80%
  has a 95% interval of 49% to 94%. No suite reached "robust" under my
  pre-registered rule at this n. More mutants cost more model calls; the
  interval is the honest summary.
- **0 of 11 on uniswap-ai, and why.** Only 2 of its 7 tests passed 3 of 3 on
  Haiku. Both can be answered from reference files that the config injects
  next to `SKILL.md`, so emptying `SKILL.md` broke neither. The tests that
  check what the skill itself adds were not green on Haiku. The rule says
  "weak"; the honest reading is "on Haiku, no passing test depends on
  `SKILL.md`".
- **A red baseline is a null.** The dna suite was written for Opus 4.6. On
  Haiku, no test passed 3 of 3, so litmus ran no mutants. That says nothing
  about the suite on its own model.
- **The tool had a bug, and the experiment found it.** On the first
  uniswap-ai run, litmus merged 7 tests with no description into one case.
  I fixed the key, added a regression test, and ran the suite again. Both
  runs are committed, and the deviation is recorded in the plan.

## When to use it

- Before you trust a new eval suite: run the free scan.
- When you change a prompt: see which of its lines no test checks.
- In CI: the GitHub Action runs the free scan on every pull request, and the
  mutation gate only when you give it a key.

A survivor is not always a gap. Some mutants are equivalent: delete a
redundant sentence and the model does the same thing. Read the survivor
list; do not chase 100%.

litmus is MIT-licensed. Issues and suites to try are welcome.
