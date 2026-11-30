# Arch Route Availability Prior

- generated_utc: `2026-08-08T23:23:03+00:00`
- source: `recordings/imitation/arch_route_availability_curriculum_20260809.jsonl`
- source_sha256: `793fc0a6438d`
- out_dir: `artifacts/arch_route_availability_prior_20260809`
- device: `cuda`
- rows: `1932`
- train_rows: `1932`
- boundary: research only; no runtime/deck/registry/package/floor/submit state changed

## Targets
| target | variant | rows | positives | prevalence | features | mean AUC | std AUC |
|---|---|---:|---:|---:|---:|---:|---:|
| `route_failure` | `state` | 1932 | 480 | 24.84% | 58 | 0.878 | 0.013 |
| `route_failure` | `state_action` | 1932 | 480 | 24.84% | 91 | 0.888 | 0.008 |
| `loss` | `state` | 1932 | 735 | 38.04% | 58 | 0.671 | 0.038 |
| `loss` | `state_action` | 1932 | 735 | 38.04% | 91 | 0.681 | 0.029 |

## Route Failure Coefficients
### state
| route-risk feature | coef | protective feature | coef |
|---|---:|---|---:|
| `state:body_search_legal:False` | 3.333 | `state:attack_legal:True` | -5.142 |
| `state:active_id:57` | 1.857 | `state:opp_active_id:678` | -3.897 |
| `state:route_candidate_legal:True` | 1.762 | `state:direct_basic_play_legal:True` | -3.406 |
| `state:active_id:169` | 1.575 | `state:opp_active_id:673` | -3.239 |
| `state:engine_play_legal:False` | 1.526 | `state:body_search_legal:True` | -2.743 |
| `state:legal_family:fml` | 1.484 | `state:active_id:666` | -1.783 |
| `state:legal_family:attach` | 1.427 | `state:hand:duraludon` | -1.179 |
| `state:legal_family:end` | 1.402 | `state:attack_legal:False` | -1.036 |

### state_action
| route-risk feature | coef | protective feature | coef |
|---|---:|---|---:|
| `state:body_search_legal:False` | 2.388 | `action:chosen_score:score_le10000` | -4.448 |
| `state:active_id:57` | 1.930 | `action:chosen_family:explorer` | -2.112 |
| `state:route_candidate_legal:True` | 1.755 | `action:chosen_card_id:1185` | -2.090 |
| `state:active_id:169` | 1.707 | `state:opp_active_id:673` | -2.065 |
| `state:line_count_le0` | 1.288 | `state:opp_active_id:678` | -1.946 |
| `state:line_attach_legal:False` | 1.210 | `state:body_search_legal:True` | -1.890 |
| `state:engine_play_legal:False` | 1.198 | `state:active_id:666` | -1.826 |
| `action:chosen_target_id:666` | 1.098 | `action:best_alt_family:explorer` | -1.642 |

## Replacement Mining Queue
| key | rows | avg route-failure score | WR | top example |
|---|---:|---:|---:|---|
| `active57|opp677|chosenexplorer|card1185|targetNone|altlillie` | 2 | 0.859 | 100.00% (2/2) | `top1_empty_bench_first_event#2` |
| `active169|opp676|chosenfml|card1244|targetNone|altexplorer` | 1 | 0.743 | 100.00% (1/1) | `top1_empty_bench_first_event#378` |
| `active169|opp677|chosenexplorer|card1185|targetNone|altlillie` | 2 | 0.415 | 50.00% (1/2) | `top1_empty_bench_first_event#339` |
| `active169|opp675|chosenfml|card1244|targetNone|altexplorer` | 3 | 0.322 | 100.00% (3/3) | `top1_empty_bench_first_event#216` |
| `active666|opp675|chosenattach|card8|target666|altexplorer` | 1 | 0.283 | 100.00% (1/1) | `top1_empty_bench_first_event#247` |
| `active169|opp677|chosenexplorer|card1185|targetNone|altexplorer` | 3 | 0.280 | 66.67% (2/3) | `top1_empty_bench_first_event#92` |
| `active169|opp677|chosenbench_basic|card57|targetNone|altexplorer` | 1 | 0.255 | 100.00% (1/1) | `top1_empty_bench_first_event#219` |
| `active169|opp676|chosenboss|card1182|targetNone|altfml` | 1 | 0.253 | 100.00% (1/1) | `top1_empty_bench_first_event#49` |
| `active169|opp676|chosenfml|card1244|targetNone|altlillie` | 4 | 0.191 | 100.00% (4/4) | `top1_empty_bench_first_event#14` |
| `active169|opp676|chosenfml|card1244|targetNone|altfml` | 4 | 0.191 | 100.00% (4/4) | `top1_empty_bench_first_event#230` |
| `active169|opp673|chosenfml|card1244|targetNone|altexplorer` | 1 | 0.153 | 0.00% (0/1) | `top1_empty_bench_first_event#29` |
| `active666|opp677|chosenattach|card8|target666|altexplorer` | 2 | 0.142 | 50.00% (1/2) | `top1_empty_bench_first_event#81` |

## Starved Exact Groups
| key | rows | avg route-failure score | WR |
|---|---:|---:|---:|
| `active57|opp676|chosenattach|card8|target57|altend` | 1 | 1.000 | 0.00% (0/1) |
| `active57|opp677|chosenattach|card8|target57|altend` | 2 | 1.000 | 0.00% (0/2) |
| `active169|opp677|chosenattach|card8|target169|altend` | 2 | 0.999 | 0.00% (0/2) |
| `active666|opp675|chosenattach|card8|target666|altend` | 1 | 0.999 | 0.00% (0/1) |
| `active666|opp676|chosenattach|card8|target666|altend` | 1 | 0.997 | 0.00% (0/1) |
| `active666|opp677|chosenattach|card8|target666|altend` | 2 | 0.993 | 0.00% (0/2) |
| `active57|opp677|chosenattach|card8|target57|altnone` | 2 | 0.987 | 0.00% (0/2) |
| `active169|opp677|chosenattach|card8|target169|altnone` | 2 | 0.982 | 0.00% (0/2) |
| `active57|opp676|chosenattach|card8|target57|altnone` | 1 | 0.979 | 0.00% (0/1) |
| `active666|oppnone|chosenend:none|cardnone|targetnone|altnone` | 3 | 0.970 | 33.33% (1/3) |
| `active57|oppnone|chosenattach:8|cardnone|targetnone|altnone` | 12 | 0.954 | 25.00% (3/12) |
| `active169|oppnone|chosenend:none|cardnone|targetnone|altnone` | 1 | 0.920 | 0.00% (0/1) |

## Framework Receipts
- ok: `True`
- prior receipt: `recordings/framework_rl/archaludon_public/receipts/a76d2200b0e435064f76a20f41c8ceff72dbbe2a87c24689c27aa602f2261800.json`
- prior receipt hash: `a76d2200b0e435064f76a20f41c8ceff72dbbe2a87c24689c27aa602f2261800`
- training boundary: `recordings/framework_rl/archaludon_public/receipts/1f1164bc074c584f693d0c79182c6552a991d47a59028a4a62ee12cfdee60bea.json`
- exact eligible: `False`; reasons: `paired_denominator_incomplete, cutoff_present, not_proved`

## Decision
- status: `ROUTE_PRIOR_USE_FOR_MINING_QUEUE`
- next_step: `Mine the top replacement_candidate_groups with an exact hand/legal denominator. Do not wire learned scores into runtime.`
- read: This is a mining/sampling prior only. It cannot authorize runtime wiring or submission.
