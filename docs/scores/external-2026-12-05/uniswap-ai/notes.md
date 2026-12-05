- Only 2 of 7 tests were green on 3 of 3 baseline repeats on Haiku:
  `happy-path-full-config.md` and `verification-deposit-headroom.md`. The
  other 5 (pass fractions 0 to 0.67) cannot show a kill. These 5 are the
  tests that check the skill's own behavior: scope refusal, no invented
  addresses, the `DISCLAIMER.md` pointer.
- The 2 green tests can be answered from the reference files that the
  config also injects (`references/config-schema.md` has the field names;
  `references/parameter-reference.md` has "1 wei" and "headroom"). The
  pre-registered subject was `SKILL.md` only, so those files were not
  mutated. That explains why emptying the `SKILL.md` body (prompt 47k to 27k
  characters, checked in the staged run) broke no green test.
- Thus the score says: on Haiku, no green test depends on `SKILL.md`. It
  does not say how the suite behaves on Sonnet 4.5, its own model, where
  more tests may be green.
- `run1-collapsed-keys/` is the first run, which an adapter defect made
  useless (see PREREGISTRATION.md, deviation 5).
