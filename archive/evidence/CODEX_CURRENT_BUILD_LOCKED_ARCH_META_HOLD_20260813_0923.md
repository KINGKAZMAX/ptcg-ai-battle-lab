# Current Build Locked Arch Meta HOLD

- generated_local: `2026-08-13 09:23 +08`
- generated_utc: `2026-08-13T01:23Z`
- decision: `HOLD / NO_SUBMIT / NO_PACKAGE / NO_RUNTIME_PROMOTION`

## Guard

- CAP remains `2/5` used for UTC `2026-08-13`; `3/5` submissions remain.
- Latest active slots at `2026-08-13T01:23:04Z`:
  - S02 ref `55469346`: `744.8`
  - S01 ref `55469314`: `832.3`
- One new submission would evict the stronger S01 slot and pair a fresh low-confidence row with S02.
- `NO_SUBMIT` remains present.

## Current Build Gate

The current on-disk build is `b66aee65bd3d5756`. Earlier floor refresh attempts across build changes were correctly rejected as mixed-brain or stale.

To get a stable current-build answer, the `archaludon_agent` fleet lock was held while running a default-config Arch meta shard gate:

- label: `codex_arch_meta_default_g1000_locked_current_20260813_0910`
- build: `b66aee65bd3d5756`
- build_stable: `true`
- role: `arch`
- suite: `meta`
- shards: `8`
- games: approx `1000`
- mean: `80.25%`
- stderr: `0.30`
- director floor value: `79.6815`
- ship floor: `83.0`

Director accepted this row and remains red:

- reason: `arch 79.6815 < 83.0`
- Iono, Crustle, and dual also lack current-build floor rows, but Arch alone blocks submission.

## Research Read

The latest Dragapult/Ryo route-not-ready work is useful for mining but not shippable:

- T4 route-not-ready is a real observational splitter.
- Focused oversampling and reverse replay did not produce repeated exact same-state support.
- Forced replay checks had `forced_seen=0` and `exact_matched=0`.
- CUDA route priors had strong route-failure AUC but `exact_eligible=False`.

Do not wire route-prior scores into runtime, do not reopen broad Boss-to-hand forcing, and do not submit from this build without fresh same-build green floors.
