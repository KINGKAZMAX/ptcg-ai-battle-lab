# Official pilots, community pilots and deck variants

Checked on **2026-11-30**. A pilot and its 60-card deck form one evaluation unit. Restoring an official sample does not restore the historical enhanced pilot or reproduce its measured result.

## Official originals / 官方原始材料

The four organizer starter notebooks belong to `kiyotah`:

| Starter pilot | Official deck dataset | Local restoration target |
| --- | --- | --- |
| [Iono](https://www.kaggle.com/code/kiyotah/a-sample-rule-based-agent-iono-s-deck) | [iono-deck](https://www.kaggle.com/datasets/kiyotah/iono-deck) | `source/project/agent_decks/real_iono.csv` |
| [Dragapult](https://www.kaggle.com/code/kiyotah/a-sample-rule-based-agent-dragapult-ex-deck) | [dragapult-ex-deck](https://www.kaggle.com/datasets/kiyotah/dragapult-ex-deck) | `source/project/agent_decks/dragapult_ex_sample.csv` |
| [Mega Lucario](https://www.kaggle.com/code/kiyotah/a-sample-rule-based-agent-mega-lucario-ex-deck) | [mega-lucario-ex-deck](https://www.kaggle.com/datasets/kiyotah/mega-lucario-ex-deck) | `source/project/agent_decks/official_lucario_original.csv` |
| [Mega Abomasnow](https://www.kaggle.com/code/kiyotah/a-sample-rule-based-agent-mega-abomasnow-ex-deck) | [mega-abomasnow-ex-deck](https://www.kaggle.com/datasets/kiyotah/mega-abomasnow-ex-deck) | `source/project/agent_decks/official_abomasnow_original.csv` |

Their downloaded raw deck files are not mirrored in this public repository. The [restoration manifest](../../catalogs/sources/official-deck-restore.json) records official dataset IDs, archive member, byte hashes and target paths. Obtain them through Kaggle under the applicable rules. Existing local files must not be silently overwritten.

The privacy/publication pass removed two verified official copies from the public snapshot: `real_iono.csv` matched the current official bytes exactly; `dragapult_ex_sample.csv` contained the same 60-card multiset as the official Dragapult file in a different order. Both were compared against fresh official downloads.

## Preserved research configurations / 保留的研究配置

`real_dragapult_ex.csv`, `real_mega_lucario_ex.csv` and `real_mega_abomasnow_ex.csv` differ from their current official starter lists. They remain local numeric-ID research configurations with original rights/provenance notices. The Lucario and Abomasnow originals restore to separate filenames so that the research variants survive. Other community and replay-derived configurations retain their original attribution; publishing a numeric configuration does not license the underlying official card database.

## Pilot lineage and validation / Pilot 来源与重新验证

The community Archaludon delegate is distinct from the four official starter pilots. Its source is [tomatomato / masamikobayashi's public Notebook](https://www.kaggle.com/code/masamikobayashi/a-sample-archaludon-75-wr-vs-my-1300-starmie), which Kaggle labels Apache 2.0. The local delegate's code matched the freshly downloaded Notebook's `main.py` after newline/outer-whitespace normalization. That notebook license does not cover `cg` engine dependencies or official data.

The historical Archaludon entry also contains local guards and route/matchup changes derived from an earlier community reference. The original four sample pilots, community foundation, and enhanced local pilot must have separate names and manifests. When an official pilot is restored, run a new baseline with the restored code and exact deck; do not reuse a historical enhanced-pilot win rate. Record pilot hash, deck hash, engine version, opponent pilot/deck, seeds or uncontrollable randomness, seats, game count and confidence interval.

中文：下载官方 sample 只是恢复最初参考策略，不等于恢复以前加强过的版本。官方列表、社区列表、本地调整列表要分别保留来源与哈希；恢复后重测 baseline，不能直接继承旧增强版成绩。
