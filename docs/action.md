# GitHub Action: litmus in CI

The action runs litmus on an eval suite in a pull request. It has two steps:

1. **Vacuity scan.** Always runs. It needs no model and costs nothing. It
   fails the job when an assertion cannot fail, or when a do-nothing output
   passes a test.
2. **Mutation run.** Runs only when you give an API key (`mutate: auto`). It
   fails the job when the mutation score is below `min-score`.

```mermaid
flowchart TD
  PR["pull request"] --> VAC["litmus vacuity (free)"]
  VAC -->|"finding and allow-vacuous: false"| FAIL1["job fails"]
  VAC -->|"no finding, or allow-vacuous: true"| KEY{"api-key set?"}
  KEY -->|"no"| DONE["job passes: free check only"]
  KEY -->|"yes"| MUT["litmus mutate --yes (spends model credit)"]
  MUT -->|"score below min-score"| FAIL2["job fails"]
  MUT -->|"score at or above min-score"| PASS["job passes"]
```

## Copy-paste workflow

Put this file at `.github/workflows/litmus.yml`. Change `suite` to your
config. Add the secret `ANTHROPIC_API_KEY` to enable the mutation step.
Without the secret, only the free scan runs.

```yaml
name: litmus
on:
  pull_request:
    paths: ["evals/**", "prompts/**", "promptfooconfig.yaml"]

permissions:
  contents: read

jobs:
  litmus:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4
      - uses: OrenSegal/litmus@main   # pin a release tag or commit SHA once one exists
        id: litmus
        with:
          suite: promptfooconfig.yaml
          api-key: ${{ secrets.ANTHROPIC_API_KEY }}
          provider: anthropic:messages:claude-haiku-5-5
          min-score: "0.5"
          max-mutants: "10"
          max-cost-usd: "2"
      - uses: actions/upload-artifact@v4
        if: always() && steps.litmus.outputs.report-dir != ''
        with:
          name: litmus-report
          path: ${{ steps.litmus.outputs.report-dir }}
```

A pull request from a fork gets no secrets. On such a pull request the
mutation step is skipped and the free scan still runs.

## Inputs

| Input | Default | Description |
|---|---|---|
| `suite` | (required) | A promptfoo config, the directory that holds `promptfooconfig.yaml`, or a Claude Code plugin directory. |
| `adapter` | `auto` | `auto`, `promptfoo` or `claude-plugin-eval`. |
| `allow-vacuous` | `false` | `true` reports vacuity findings and does not fail on them. |
| `mutate` | `auto` | `auto`: run the mutation step only with an API key. `true`: always. `false`: never. |
| `api-key` | empty | The model API key, from a secret. |
| `api-key-env` | `ANTHROPIC_API_KEY` | The variable the key is exported as. Use `OPENAI_API_KEY` for OpenAI configs. |
| `provider` | empty | promptfoo: use this provider instead of the config's providers. |
| `grader` | empty | promptfoo: use this judge for model-graded assertions. |
| `min-score` | `0.5` | The job fails below this mutation score. |
| `max-mutants` | `10` | Cap on mutants. |
| `runs` | `1` | Runs per case per mutant. |
| `max-cost-usd` | `2` | litmus starts no mutant past this estimated spend. |
| `extra-args` | empty | More `litmus mutate` arguments, such as `--files 'prompts/*'`. They are split like a shell command line. |
| `replay-results` | empty | Recorded results to replay instead of calling a model (for demos and tests). |
| `promptfoo-version` | `0.127.0` | The promptfoo version for the mutation step. |
| `python-version` | `3.12` | The Python version that runs litmus. |

## Outputs

| Output | Description |
|---|---|
| `vacuity-exit-code` | 0: no finding. 1: a finding. 2: litmus could not read the suite. |
| `mutation-score` | The score from 0 to 1. Empty when the mutation step did not run. |
| `report-dir` | The directory with `report.json`, `report.html` and `mutants.json`. |

## Cost and noise

The mutation step runs the whole suite once for the baseline and once for
each mutant. Cost is about (1 + `max-mutants`) x tests x `runs` model calls,
plus judge calls. With `runs: 1`, one flaky test can fake a kill or a
survival. For a gate, use `runs: 3` and `extra-args: --kill-rule majority`,
or run the mutation step on a schedule and keep the free scan on each pull
request.

## This repository

The `action` job in `.github/workflows/ci.yml` uses the action on
`litmus/demo/promptfoo-demo`. It checks three things: the strict scan fails on
the demo's deliberate findings, the gate passes on the recorded results
(8 of 11 mutants killed), and a `min-score` of 0.9 fails the job.
