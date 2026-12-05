# Candidate suites, 2026-12-05

A background search on 2026-12-05 looked at about 760 promptfoo config paths
found through GitHub code search (6 queries). It kept repositories with 5 or
more stars that are not archived and not forks, and it read each config and
test file. Stars and push dates are from the GitHub search API. The search
could not read the date of the last commit to each config file.

## Selected

See `PREREGISTRATION.md`. Reasons for the choice among the shortlist:
smallest suites first (cost), deterministic assertions where possible, the
prompt (or skill) is what the project ships, and only a model key is needed.

## Shortlisted, not selected

| Repository | Config | Tests | Why not selected |
|---|---|---|---|
| pancakeswap/pancakeswap-ai | `evals/suites/farming-planner/promptfoo.yaml` | 8 | Same layout as the Uniswap suite; one skill suite of this kind is enough at this budget. |
| BenjaminDobler/adorable | `evals/promptfooconfig.yaml` | 17 | 5 stars. |
| atretyak1985/swarmery | `evals/promptfooconfig.yaml` | 48 | 9 stars; tests pick an Opus tier. |
| antryu2b/_y | `promptfoo/promptfooconfig.yaml` | 11 | The instructions are in each test's vars, not in the prompt. |
| SuffolkLITLab/FormFyxer | `promptfooconfig.yaml` | 1150 | Too large; would need a subsample. |
| canonical/use-workshop-skill | `.github/skills/use-workshop/tests/promptfooconfig.yaml` | 114 | Too large; needs OpenRouter models. |

## Rejected

| Repository | Reason |
|---|---|
| Nexus-JPF/note-companion | The inline prompt never uses its vars, so every test sends the same text. |
| Gsync/jobsync | The prompt and the assertions are TypeScript. |
| mintuz/skills | Agent provider (`openai:codex-sdk`) with only agent rubrics. |
| ali-master/audit | The prompt, transform and assertion are `.cjs` code. |
| Treasure-hub-agent/interactive-fiction-skill | Referenced files do not resolve. |
| tsaol/finetuning-on-aws | The YAML does not parse (tab after a provider id). |
| Others | Custom or agent providers (codex-security, AtomicBot-ai, centaur, DataDog and others), code prompts (NVIDIA/TensorRT-LLM, smartcontractkit and others), or fewer than 5 tests. |
