# Arch Replay Curriculum Sample Prior

- generated_utc: `2026-08-13T18:13:35+00:00`
- data: `recordings/imitation/arch_top10_focus_live_20260813_1808Z_curriculum.jsonl`
- data_sha256: `ff8f7d66d904`
- manifest: `recordings/intel/arch_replay_curriculum_manifest_20260809.json`
- device: `cuda`
- rows: `39725` train `31716` val `8009`
- model: `artifacts/arch_top10_focus_live_prior_20260813_1808Z/arch_replay_curriculum_sample_prior.pt`
- boundary: research only; no runtime/deck/registry/package/floor/counter/submit state changed

## Final Metrics

- val weighted CE: `1.2977`
- val top1: `53.12%`
- val top3: `81.18%`

## Validation Groups

- `type:top10_public_decision` rows `8009` top1 `53.12%` top3 `81.18%` CE `1.2977`

## Row Mix

- `top10_public_decision`: `39725`

## High-Weight Validation Misses

- `top10_public_decision` weight `3.25` turn `6` pred_pos `0` pred `PLAY:1121:None` chosen `END:None:None` tags `top10_public_imitation,context:MAIN,rank_le:1,team:flg,opponent:Raihan Ramadistra,reward:1,legal_retreat_seen,turn:6,turn_5_10,my_bench_count:5,opp_bench_count:3,my_prize_count:6,opp_prize_count:6,hand_size:7` gap `4.352`
- `top10_public_decision` weight `2.85` turn `8` pred_pos `0` pred `EVOLVE:121:None` chosen `END:None:None` tags `top10_public_imitation,context:MAIN,rank_le:5,team:LiamK,opponent:カントー地方マスター(KantoRegionMaster),reward:1,legal_retreat_seen,turn:8,turn_5_10,my_bench_count:5,opp_bench_count:3,my_prize_count:4,opp_prize_count:5,hand_size:10` gap `4.625`
- `top10_public_decision` weight `2.85` turn `7` pred_pos `0` pred `ABILITY:120:None` chosen `END:None:None` tags `top10_public_imitation,context:MAIN,rank_le:5,team:LiamK,opponent:Redi_,reward:1,legal_retreat_seen,turn:7,turn_5_10,my_bench_count:5,opp_bench_count:3,my_prize_count:4,opp_prize_count:6,hand_size:5` gap `4.240`
- `top10_public_decision` weight `2.85` turn `10` pred_pos `0` pred `EVOLVE:121:None` chosen `END:None:None` tags `top10_public_imitation,context:MAIN,rank_le:5,team:LiamK,opponent:JB Bryant,reward:1,legal_retreat_seen,turn:10,turn_5_10,my_bench_count:5,opp_bench_count:5,my_prize_count:4,opp_prize_count:6,hand_size:10` gap `4.064`
- `top10_public_decision` weight `2.85` turn `14` pred_pos `0` pred `PLAY:1121:None` chosen `ATTACH:7:None` tags `top10_public_imitation,context:MAIN,rank_le:5,team:LiamK,opponent:zzholo,reward:1,legal_retreat_seen,turn:14,turn_gt10,my_bench_count:5,opp_bench_count:2,my_prize_count:3,opp_prize_count:4,hand_size:6` gap `3.876`
- `top10_public_decision` weight `3.25` turn `4` pred_pos `0` pred `PLAY:1081:None` chosen `ATTACH:19:None` tags `top10_public_imitation,context:MAIN,rank_le:2,team:palsystem,opponent:ropeadope,reward:1,legal_retreat_seen,turn:4,turn_le4,my_bench_count:5,opp_bench_count:0,my_prize_count:6,opp_prize_count:6,hand_size:10` gap `3.250`
- `top10_public_decision` weight `3.25` turn `17` pred_pos `0` pred `ATTACH:6:None` chosen `ATTACH:6:None` tags `top10_public_imitation,context:MAIN,rank_le:1,team:flg,opponent:Redi_,reward:1,legal_retreat_seen,turn:17,turn_gt10,my_bench_count:5,opp_bench_count:5,my_prize_count:3,opp_prize_count:4,hand_size:9` gap `3.239`
- `top10_public_decision` weight `3.25` turn `16` pred_pos `0` pred `PLAY:1152:None` chosen `ATTACH:7:None` tags `top10_public_imitation,context:MAIN,rank_le:3,team:Luca,opponent:fishcat,reward:1,legal_retreat_seen,turn:16,turn_gt10,my_bench_count:4,opp_bench_count:3,my_prize_count:1,opp_prize_count:3,hand_size:6` gap `3.111`
- `top10_public_decision` weight `2.85` turn `9` pred_pos `0` pred `PLAY:1231:None` chosen `END:None:None` tags `top10_public_imitation,context:MAIN,rank_le:5,team:LiamK,opponent:HCRL,reward:1,legal_retreat_seen,turn:9,turn_5_10,my_bench_count:5,opp_bench_count:4,my_prize_count:5,opp_prize_count:4,hand_size:8` gap `3.606`
- `top10_public_decision` weight `2.85` turn `7` pred_pos `0` pred `PLAY:1086:None` chosen `ABILITY:140:None` tags `top10_public_imitation,context:MAIN,rank_le:4,team:ANDPAD kaggler team,opponent:szlachetny snieg,reward:1,legal_retreat_seen,turn:7,turn_5_10,my_bench_count:2,opp_bench_count:5,my_prize_count:3,opp_prize_count:3,hand_size:16` gap `3.597`
- `top10_public_decision` weight `2.85` turn `12` pred_pos `0` pred `ABILITY:120:None` chosen `END:None:None` tags `top10_public_imitation,context:MAIN,rank_le:9,team:LumenLiquidity,opponent:flg,reward:1,legal_retreat_seen,turn:12,turn_gt10,my_bench_count:5,opp_bench_count:3,my_prize_count:5,opp_prize_count:5,hand_size:5` gap `3.590`
- `top10_public_decision` weight `2.85` turn `9` pred_pos `0` pred `PLAY:1080:None` chosen `END:None:None` tags `top10_public_imitation,context:MAIN,rank_le:4,team:ANDPAD kaggler team,opponent:Jonathan Donham,reward:1,legal_retreat_seen,turn:9,turn_5_10,my_bench_count:5,opp_bench_count:3,my_prize_count:3,opp_prize_count:3,hand_size:4` gap `3.570`

## Decision

- status: `CURRICULUM_OPTION_PRIOR_ONLY`
- read: The sample is now consumable by a weighted CUDA option-prior trainer, but this is imitation/curriculum evidence only.
- next_step: `mine high-loss validation mistakes into one exact predicate before any paired A/B`
