# Amendment 1 to the pre-registration

Date: 2026-12-05. This amendment comes after experiment R part 1 and
before any run of experiment M. No mutant has run.

## 1. Why

Experiment R stopped at its $2 cost limit after 21 of 32 cases
(`partial: true`). The cost per run with the skill was about $0.031. The
pre-registration expected a much lower cost. At this cost, experiment M as
registered (14 suite runs of 32 cases) costs about $14. The limit for M is
$4.

The cost is in the cases with LLM-judge graders. A case with only regex
graders costs about $0.005 per run.

## 2. Changes

### 2.1 Experiment R, part 2

Run the 11 cases that part 1 did not reach. Use the same command and the
same settings, with the eval dir limited to these 11 cases. The cost limit
for part 2 is $1.20. Then use the 21 cases of part 1 and the cases of
part 2 together for N and M. The rules in section 3.2 do not change.

The 11 cases: `integration-removal-backup-offer`, `light-color-temp-kelvin`,
`media-player-song`, `motion-light-automation-mode`,
`os-upgrade-backup-apps`, `rename-entity-impact-analysis`,
`template-attributes-yaml-exception`, `timer-finished-automation`,
`vacuum-clean-area`, `vacuum-last-clean`, `zha-button-standard-triggers`.

### 2.2 Experiment M

Run experiment M only on the 11 cases that have no LLM-judge grader (only
regex graders and the `skill-fired` indicator):

`automation-storage-location`, `battery-low-notification`,
`card-docs-without-fetch`, `doorbell-flash-restore-lights`,
`floor-no-motion-lights-off`, `holdout-floor-occupancy-fans-off`,
`holdout-movie-mode-restore`, `holdout-script-mireds-to-kelvin`,
`light-color-temp-kelvin`, `os-upgrade-backup-apps`, `vacuum-clean-area`.

The selection rule is the grader type. It is not a result of any run. The
cases are copied without change into a second eval dir (`evals-det/`) in
the working copy, and litmus runs with `--eval-dir evals-det`.

The mutants, the kill rule and the other flags do not change. The cost
limit for M changes from $4 to $1.50.

## 3. Effect on the claim

The mutation result applies to the deterministic-grader part of the suite
only. It does not apply to the 21 cases that use an LLM judge.
