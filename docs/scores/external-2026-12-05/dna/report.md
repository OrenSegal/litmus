# AcademySoftwareFoundation/dna: litmus results

Config `evals/promptfoo/20260620/iteration_01/promptfooconfig.yaml` at commit `e16d760`. Plan: [PREREGISTRATION.md](../PREREGISTRATION.md).

## Vacuity scan (free, whole config)

- Tests: 7; assertions: 84 (DISCRIMINATES 6, NULL_PASS 57, UNKNOWN 21).
- Proven VACUOUS: 0; ALWAYS_FAILS: 0; NULL_GREEN tests: 0; tests with no assertions: 0; weak rubrics (heuristic): 0.
- 1 non-guard assertion(s) pass on a do-nothing probe:
  - `TST_010_0030 — Comp/FX, foreground tree removal and fire bloom` / `11:icontains-all`: passes on probe(s): echo

## Mutation run

- Runs per case: 3, kill rule: majority, threshold 1.0.
- Baseline: trusted; green on 3 of 3: 0; not green on every repeat: 7.
- Mutation score: **n/a** (95% Wilson interval n/a to n/a); 0 killed, 0 survived, 0 inconclusive, 0 not run.
- Decision rule: null: no baseline-green case, so no mutants (stop rule).
- Spend: $0.06 list price.

### Cases not green on every baseline repeat (cannot show a kill)

| Case | Baseline pass fraction |
|---|---|
| prompt 1 :: TST_010_0010 — Comp, blown-out sky and desert dust | 0.33 |
| prompt 1 :: TST_010_0020 — Anim/Lookdev, digi-doubles movement and throne highlights | 0.00 |
| prompt 1 :: TST_010_0030 — Comp/FX, foreground tree removal and fire bloom | 0.00 |
| prompt 1 :: TST_010_0040 — Camera, rack focus to Ornithopter over Harvester | 0.67 |
| prompt 1 :: TST_020_0010 — Lighting, bulb glow approved for tech check | 0.00 |
| prompt 1 :: TST_020_0020 — Comp, desert contrast and haze adjustment | 0.67 |
| prompt 1 :: TST_020_0030 — FX/Comp, smoke plumes approved and cruiser reposition | 0.00 |

### Null result

No case was green on 3 of 3 baseline repeats. Under the pre-registered stop rule, litmus ran no mutants. This is a null (INCONCLUSIVE). It does not show that the suite is weak.

