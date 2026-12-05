# External evidence, 2026-12-05: summary

Four promptfoo suites by other authors. Model under test and judge: Claude Haiku through `claude -p` (`litmus:claude-cli:haiku`), not each config's own model. Plan, written before the first run: [PREREGISTRATION.md](PREREGISTRATION.md).

| Suite | Proven vacuous | Baseline-green cases | Mutants run | Killed | Survived | Inconclusive | Score [95% Wilson] | Decision | Spend |
|---|---|---|---|---|---|---|---|---|---|
| [guhcostan/claude-mega-brain](claude-mega-brain/report.md) | 0 | 10 | 5 | 2 | 3 | 0 | 40% [12%, 77%] | not decided at this n | $0.05 |
| [gastownhall/gastown](gastown/report.md) | 0 | 10 | 10 | 8 | 2 | 0 | 80% [49%, 94%] | not decided at this n | $0.15 |
| [AcademySoftwareFoundation/dna](dna/report.md) | 0 | 0 | 0 | 0 | 0 | 0 | n/a [n/a, n/a] | null: no baseline-green case, so no mutants (stop rule) | $0.06 |
| [Uniswap/uniswap-ai](uniswap-ai/report.md) | 0 | 2 | 11 | 0 | 11 | 0 | 0% [0%, 26%] | weak (upper bound < 50%) | $1.02 |

Pooled over the suites that ran: 10 killed of 26 mutants run. Total mutation-run spend: $1.28 list price.

