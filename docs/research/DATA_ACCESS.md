# Official data and agent access / 官方数据与 agent 获取

Verification date: **2026-11-30**.

| Category / 分类 | Primary source / 原始来源 | Use in this project / 用途 |
| --- | --- | --- |
| Simulation competition | [Overview](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle) · [Rules](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle/rules) · [Data](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle/data) | Historical track; download only through the official access controls. |
| Strategy competition | [Overview](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy) · [Rules](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy/rules) · [Data](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy/data) | Research reports, original data terms and submitted methods. |
| Continuation | [Playground](https://www.kaggle.com/competitions/the-pokemon-company-ptcg-ai-battle-challenge-playground) · [Data](https://www.kaggle.com/competitions/the-pokemon-company-ptcg-ai-battle-challenge-playground/data) · [Rules](https://www.kaggle.com/competitions/the-pokemon-company-ptcg-ai-battle-challenge-playground/rules) | Separate best-of-three competition; read its current terms and fetch its own package. Do not assume old assets remain licensed. |
| Battle API / 卡库接口 | [Matsuo Institute CABT documentation](https://matsuoinstitute.github.io/cabt/) | Observation, legal-action, battle and card-query interfaces. `all_card_data()` and `all_attack()` query the installed engine's card and attack metadata. |
| Official replay index | [Kaggle episode index](https://www.kaggle.com/datasets/kaggle/pokemon-tcg-ai-battle-episodes-index) | Resolve daily episode sources through the official index; preserve date and dataset version locally. |
| RL / MCTS starter | [Kiyotah: Reinforcement Learning and MCTS sample code](https://www.kaggle.com/code/kiyotah/reinforcement-learning-and-mcts-sample-code) | Original training example; inspect its license and attached data before reuse. |
| Replay export example | [Kiyotah: local battle JSON and viewing](https://www.kaggle.com/code/kiyotah/how-to-output-local-battle-as-json-and-view) | Original local replay workflow; historical project reference, body not revalidated in this pass. |
| Environment integration | [Kaggle environments](https://github.com/Kaggle/kaggle-environments) | Public integration source. Its repository license does not replace the engine/data license. |
| Physical TCG resources | [Pokémon rules and resources](https://www.pokemon.com/us/pokemon-tcg/rules) | General game rules; simulator differences remain controlled by competition documentation. |

## Redistribution boundary / 发布范围

The current [Strategy rules](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy/rules), §§2.4–2.5 and 3.18, restrict competition-data distribution and exclude sponsor-provided materials from the open-source code release. Participant-created models and code are distinguished from Pokémon assets, while use of models trained on those assets remains restricted. This repository supplies source links and local reproduction instructions instead of mirroring the official engine, card tables, PDFs or episode corpus.

The original downloaded engine also contains `LICENSES/LicenseRef-PTCG-ABC-Competition-Use-Only.txt`. Its notice identifies a competition-only, non-open-source package and prohibits redistribution. Obtain current access from the organizer; retaining an old local download does not establish a continuing license.

中文：官方数据可下载，不等于可以搬到公开 GitHub。请从对应比赛页面接受规则后获取。这里不打包官方引擎源码或二进制、整张卡库、PDF、原始比赛回放；训练衍生文件也应按内容、来源和适用条款分别判断。也不把第三方公开 agent 的代码直接改成自己的统一开源授权。

## Reproduction checklist / 复现所需记录

1. Choose the correct competition slug and read its current rules.
2. Authenticate locally with Kaggle; keep credentials outside Git.
3. Fetch official files to an ignored local data directory. Preserve the bundled notices unchanged.
4. Record dataset/version, engine version, file hashes, replay dates and train/validation episode split.
5. Inspect your installed engine's schema. The historical project listed English/Japanese card CSVs and card-list PDFs; filenames and format may change.
6. Run the documented legal-action checks and measured opponent evaluations before training or packaging.

The CABT documentation describes opponent hands as counts, face-down prizes as hidden, and legal choices as indexed options. Training should preserve these information boundaries; replay access must not become hidden-state leakage at deployment. [API reference](https://matsuoinstitute.github.io/cabt/)
