# Simulation Top 10 / Simulation 前十资料

This table comes from the **official public leaderboard CSV downloaded on 2026-11-30**, after the original Simulation competition ended. The export contains 6,807 teams. It is separate from the Strategy judging results and the later Playground ladder.

Source: [official Simulation leaderboard](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle/leaderboard). Reproduction: `kaggle competitions leaderboard -c pokemon-tcg-ai-battle --download -p <local-cache>`. [Machine-readable snapshot and source checksum](../../catalogs/sources/top10_simulation_2026-11-30.json).

| Rank | Public team label | Score | Primary method / source |
| ---: | --- | ---: | --- |
| 1 | Luca | 1398.2 | [Aim to Be a Pokémon Master](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy/writeups/new-writeup-1784257142000); [author repository](https://github.com/yijieyuan/kaggle-pokemon-tcg). Repository currently advertises figures/supplements and says code will follow the second round; full method not extracted here. |
| 2 | palsystem | 1297.8 | [From 3,341 Decks to One Specialist](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy/writeups/new-writeup-1788449799640): 2.4M-policy generalist PPO, then deck selection and Crustle/Mega Kangaskhan specialization; legal-option transition features use bounded engine simulation. |
| 3 | Unown Gradiant | 1280.5 | [All Decks on Hand](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy/writeups/team-unown-gradiant-solution-all-decks-on-hand); [author code](https://github.com/dipamc/kaggle-ptcg-ai-battle): token Transformer, native C/CUDA PPO, 616-deck pool and a separate deck-variant A/B lab. |
| 4 | flg | 1266.1 | [A Simple Learning Loop for a Complex Card Game](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy/writeups/new-writeup-1782463123738). Page identity confirmed; full body not retrieved in this pass. |
| 5 | Petit Canard | 1257.3 | [The Deck Is Half the Game](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy/writeups/new-writeup-1787069823045): Slowking; behavioral cloning, league PPO, deck and matchup specialists, then Gumbel search over sampled hidden worlds. |
| 6 | KawattaTaido | 1229.5 | [Seek Inspiration, Not Imitation](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy/writeups/new-writeup-1787373273295): Slowking and Dragapult/Dusknoir; self-play PPO, Bayesian hidden-card estimates and opponent-archetype policy switching. |
| 7 | LumenLiquidity | 1226.6 | [7th Place Solution](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy/writeups/7th-place-solution-for-the-ptcg-ai-battle-challeng). Page identity confirmed; full body not retrieved in this pass. |
| 8 | やる気元気ミワハルキ | 1214.2 | [Generalist-to-Specialist PPO](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy/writeups/8th-place-solution-yaruki-genki-miwa-haruki): Dragapult, 3.23M policy-value model; BC and 273M self-play games, followed by six matchup specialists and expert replay reviews. |
| 9 | Rmy | 1200.0 | Ranking verified in the official export. No independently verified solution/code URL retrieved; model and final deck remain unspecified. |
| 10 | Azat Akhtyamov | 1195.3 | Ranking verified in the official export. No independently verified solution/code URL retrieved; model and final deck remain unspecified. |

These are brief descriptions of the authors' own reports, **not independently reproduced performance claims**. Do not copy full writeups, figures, model assets or deck files without checking their own terms. For each linked repository, inspect its current release, license and external dependencies.

中文：前十排名已用官方 CSV 重新下载核实；不是把 8 月开发期间的临时榜搬过来。没有抓取到完整正文的方案只提供已确认链接，不补猜网络规模和卡组。第 9、10 名暂未找到可独立核验的公开方案。开源代码和官方引擎/卡库属于不同授权边界。

## Useful comparisons / 可用于后续训练的比较

- **Generalist → specialist**: palsystem, Petit Canard and the eighth-place team report distinct specialization stages. This is a candidate experimental design, not proof that the archived local RL runs already succeeded.
- **Competent opponents**: the eighth-place report explicitly strengthens a weak Slowking opponent before training the learner against it. Check policy quality together with deck identity.
- **Hidden information**: the fifth- and sixth-place reports use sampled worlds or hidden-card beliefs. Avoid evaluating a deployment policy with privileged replay state.
- **Search cost**: palsystem reports retaining greedy actor inference after its simulation features; Petit Canard reports a hidden-information search. The appropriate inference budget is empirical.

## Historical local evidence / 原项目历史资料

The original `kaggle_pokemon/recordings/intel/top10_atlas_live_20260813.json` was generated on 2026-08-13 from replay-mined decks. It is a dated metagame observation, not the final rank table above. Raw deck recipes and episodes are not mirrored here; use official replay access for reconstruction under the applicable rules.
