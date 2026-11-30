# Arch Weak4 END -> Ultra Ball Follow-up

- generated_utc: `2026-08-13T19:14Z`
- source signal: Top10 live prior miss mine, Arch-compatible shadow candidate `PLAY:1121` over `END`
- boundary: research only; no runtime/deck/registry/package/floor/CAP/Kaggle state changed

## Candidate

Replace a MAIN `END` pick with legal `Ultra Ball` (`PLAY:1121`) in a narrow
weak4 route-starved pocket:

- active id `169`
- line count `<= 2`
- line energy max `0`
- route not ready
- attacker not ready
- no route candidate legal
- no legal attack
- Ultra Ball legal

## Screens

| scope | control | candidate | delta | 2*SE | override pairs | verdict |
|---|---:|---:|---:|---:|---:|---|
| pooled weak4 g240 | `548/960 = 57.08%` | `588/960 = 61.25%` | `+4.17pp` | `4.46pp` | `1/5/5` | `NULL_SCREEN` |
| Ryota Alakazam g480 | `236/480 = 49.17%` | `265/480 = 55.21%` | `+6.04pp` | `6.82pp` | `1/3/3` | `NULL_SCREEN` |
| real_iono g480 | `287/480 = 59.79%` | `286/480 = 59.58%` | `-0.21pp` | `6.45pp` | `1/3/4` | `NULL_SCREEN` |
| top_mined_alakazam g480 | `274/480 = 57.08%` | `294/480 = 61.25%` | `+4.17pp` | `6.37pp` | `0/1/2` | `NULL_SCREEN` |
| dragapult_ex_sample g480 | `297/480 = 61.88%` | `305/480 = 63.54%` | `+1.67pp` | `6.16pp` | `2/4/2` | `NULL_SCREEN` |

Across the four g480 opponent splits, aggregate control was
`1094/1920 = 56.98%` and candidate was `1150/1920 = 59.90%`, a `+2.92pp`
surface lift versus `2*SE = 3.18pp`. More importantly, the actual override
pairs were `4/11/11`, so the causal slice is negative.

## Decision

`REJECT_SCREEN / NO_RUNTIME / NO_PACKAGE / NO_SUBMIT`.

The Top10 prior found a real shadow discrepancy, but paired local evidence did
not support the runtime lever. The surface lift is below the predeclared
`2*SE` bar, real_iono is flat/slightly negative, and the override-pair slice is
negative. Do not wire `END -> Ultra Ball` from this pocket.
