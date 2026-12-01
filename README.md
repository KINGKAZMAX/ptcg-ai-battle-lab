# PTCG AI Battle Research Kit

[![Verify](https://github.com/KINGKAZMAX/ptcg-ai-battle-lab/actions/workflows/verify.yml/badge.svg)](https://github.com/KINGKAZMAX/ptcg-ai-battle-lab/actions/workflows/verify.yml)

**可视化资料库 · 2026-12-01**

- [卡组图鉴](https://kingkazmax.github.io/ptcg-ai-battle-lab/#decks)按编号、属性和名称浏览牌表、策略与研究证据。
- [官方数据库目录](docs/official/README.md)按卡牌、牌组、AI 比赛、赛事、规则和素材收录官方入口。在线筛选见[官方数据库](https://kingkazmax.github.io/ptcg-ai-battle-lab/#data)。
- [比赛和世界赛](https://kingkazmax.github.io/ptcg-ai-battle-lab/#matches)展示每日同步的官方赛历，附可核验的赛事和赛季来源。
- [Agent 设置](docs/library/01-agent-setup.md)、[历史 Prompt](docs/library/02-project-prompts.md)、[角色配置](docs/library/03-fleet-and-skills.md)与[可安装研究 Skill](skills/ptcg-battle-research/SKILL.md)。
- [公开图集](https://kingkazmax.github.io/ptcg-ai-battle-lab/#gallery)收录按卡组编号的原有研究图。封面采用 Pokémon 官方频道的公告视频封面，出处列在[素材说明](docs/official/06-media/README.md)。

一个精简的 Pokémon TCG AI 研究与复现仓库：主策略源码、可运行的团队框架、训练数据重建管线、离线训练器、真实迭代记录、提示词，以及官方数据和 Top 10 方案导航。

按“去掉重复、无效和过时累赘”的要求整理于 **2026-11-30**。官方引擎、卡库和回放通过官方渠道在使用者本机恢复；本库不附带凭据、原始私人会话、训练数据或模型权重。详细边界见 [公开整理说明](docs/PUBLICATION.md) 和 [来源与授权](THIRD_PARTY_NOTICES.md)。

**从这里开始：** [在线资料入口](https://kingkazmax.github.io/ptcg-ai-battle-lab/) · [训练复现指南](docs/history/TRAINING_GUIDE.md) · [官方数据](docs/research/DATA_ACCESS.md) · [Top 10](docs/research/TOP10.md)

## 快速使用

先运行不依赖官方 SDK 的框架：

```sh
git clone https://github.com/KINGKAZMAX/ptcg-ai-battle-lab.git
cd ptcg-ai-battle-lab
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux / macOS: source .venv/bin/activate
python -m pip install ./source/ptcg-team-framework
ptcg-team decks
ptcg-team doctor
python -m unittest discover -s tests -v
```

`doctor` 验证内置 adapter 配置；不检查官方 SDK，也不证明胜率。运行框架完整测试：

```powershell
cd source/ptcg-team-framework
$env:PYTHONPATH = 'src;tests'
python -m unittest discover -s tests -v
```

Linux / macOS 对应 `PYTHONPATH=src:tests python -m unittest discover -s tests -v`。

## 官方数据与继续训练

在 Kaggle 阅读并接受适用比赛规则，配置自己的 Kaggle 身份后，在仓库根目录执行：

```sh
python -m pip install -r requirements-official.txt
python tools/official_assets.py engine --rules-accepted
python tools/official_assets.py episode-index --rules-accepted
python tools/official_assets.py starter-notebooks --rules-accepted
python -m pip install -r requirements-training.txt
```

下载器只获取本地资料，并写 SHA256 清单，不提交比赛。episode index 是回放目录，具体对局 ZIP 按官方索引选择下载，避免一次下载整套历史数据。

训练路径：**官方回放 → Top10 可见决策 → curriculum → option prior / route prior → 独立局验证 → pooled A/B**。逐条命令、输入格式和依赖见 [训练指南](docs/history/TRAINING_GUIDE.md)。主对局策略与离线 prior 的使用边界见 [主策略说明](source/project/README.md)。

公开版修复了旧 option-prior 的结果/已选动作特征泄漏，权重只用于 loss，并按 episode 分组验证。历史准确率不继承这些修复，也不证明旧 RL 已胜过规则策略。

## 分类目录

| 目录 | 内容 |
|---|---|
| [`source/ptcg-team-framework/`](source/ptcg-team-framework/) | 独立 MIT 框架、四个参考 adapter、测试和运行文档 |
| [`source/project/`](source/project/) | Archaludon 主策略、依赖、数据构建、离线训练及历史评估工具 |
| [`docs/history/`](docs/history/) | [模型与卡组](docs/history/MODELS_DECKS.md)、[时间线](docs/history/TIMELINE.md)、训练方法和流程 |
| [`docs/research/`](docs/research/) | 官方数据库、SDK、比赛与前十公开方案的可追溯来源 |
| [`docs/evidence/`](docs/evidence/) | 脱敏历史提示词、交流摘录、截图核查和三张既有研究图 |
| [`workflows/`](workflows/) | 项目指令、角色分工和 Windows 多 shard 评估脚本 |
| [`archive/evidence/`](archive/evidence/) | 少量代表性历史成绩与 KEEP / HOLD / REJECT 证据 |
| [`catalogs/`](catalogs/) | 机器可读的模型/卡组、时间线、来源、Top10 与发布文件校验清单 |
| [`tools/`](tools/) | 官方资料恢复、隐私检查和发布完整性验证 |

原始历史终端截图未找到，因此没有伪造替代截图。现存图均标为研究图；详见 [截图核查](docs/evidence/SCREENSHOT_INVENTORY.md)。真实历史技术指令见 [提示词摘录](docs/evidence/PROJECT_PROMPTS.md)。

## 已核验的 Top 10

官方 Simulation 榜单于 **2026-11-30** 下载，共 6,807 支队伍：Luca **1398.2**、palsystem **1297.8**、Unown Gradiant **1280.5**；第十名 **1195.3**。这是原 Simulation 比赛导出的榜单，不能当作 Strategy 评审结果或新 Playground 榜。

[完整前十与方案链接](docs/research/TOP10.md) · [CSV](catalogs/sources/top10_simulation_2026-11-30.csv) · [来源登记册](catalogs/sources/registry.json)

本项目的 **1196.1 μ** 是历史读数。旧真实场/随机对手评测必须区分；prior 的 AUC、局部胜率和训练准确率都不是当前榜单成绩。

## 验证与授权

```sh
python tools/check_public_tree.py
python -m unittest discover -s tests -v
```

训练测试需要安装 PyTorch；未安装时相关测试明确跳过。CI 执行隐私/格式检查、框架命令与 portable contracts；本地另运行训练器的泄漏和一轮 CPU 训练测试。当前验证记录见 [verification.txt](docs/evidence/verification.txt)。

本仓库没有统一授予所有历史/第三方材料 MIT。框架子目录保留 MIT，已核验的社区 delegate 保留 Apache 2.0，其余材料保留原权利边界。请阅读 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

English: a curated, privacy-reviewed research kit with a runnable framework, primary policy, reproducible local data pipeline, audited offline trainers and primary-source Top 10 references. Official competition assets must be obtained separately under the applicable rules.
