# 继续训练与复现

这份指南只保留有用的当前路径。归档日期为 **2026-11-30**；历史成绩并非今天的重新评测。官方 SDK、卡牌数据、比赛回放及其受限衍生训练集，请从官方入口自行获取并遵守各自使用条件。发布源码不等于授予上游数据的再分发许可。

## 1. 先运行不需要官方数据的框架

仓库根目录执行（Python >=3.11）：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ./source/ptcg-team-framework
ptcg-team decks
ptcg-team doctor
```

可移植测试从框架目录运行：

```powershell
cd source/ptcg-team-framework
$env:PYTHONPATH = "src;tests"
python -m unittest discover -s tests -v
```

`doctor` 验证内置卡组适配器，不检查 SDK 是否可用。框架可运行、测试可运行，与可以完整模拟比赛是不同条件。框架内置 `c385`、`mega-lopunny`、`dragapult`、`raging-bolt` 四种适配器。最小新卡组接入为适配器、60 张卡组列表及公开可见状态测试，不需要复制搜索器。

## 2. 安装主项目并接入官方 SDK

先在 Kaggle 阅读并接受适用比赛规则，并在本机配置自己的 Kaggle 身份。从仓库根目录执行：

```powershell
python -m pip install -r requirements-official.txt
python tools/official_assets.py engine --rules-accepted
python tools/official_assets.py starter-notebooks --rules-accepted
python -m pip install -r requirements-training.txt
cd source/project
```

`engine` 恢复 SDK；`starter-notebooks` 还原缺省官方牌表和官方 pilot。两步均完成后，再运行下一节的 `real_iono` 基线。完整历史 suite 仍须自行补齐其余引用的对手配置。离线 prior 训练只需要训练依赖与合法取得的本地数据，不安装旧 SB3/PPO 工具栈。

GPU 用户按本机 CUDA 版本安装相容 PyTorch。历史环境记录为 Python 3.12 / torch 2.6.0+cu124；这属于历史环境说明，并非所有新环境都必须使用相同版本。

官方 `cg/` 目录应位于 `source/project/data/sim/sample_submission/cg/`；确认其中有 `api.py`、`game.py`、`sim.py` 以及相容平台的原生引擎。SDK 不从 PyPI 安装。下载入口与来源分类见 `docs/research/`。凭证只放本机环境变量或官方配置目录。

## 3. 先做规则基线

从 `source/project` 执行：

```powershell
python scripts/gate_archaludon.py --games 20 --opponents real_iono --report
```

`--games` 是**每个对手**的场数。此命令仅验证管线和获得粗略诊断，不构成统计上的 KEEP，也不会上传 Kaggle。完整评测须记录代码指纹、卡组 hash、对手脑类型、随机种子、场数以及置信区间，并使用独立多 shard 汇总。

旧 `meta_fast` / `dual` 含随机 pilot，对手同卡组不等于相同决策强度。训练时优先真实公开 pilot；不要将对随机对手的高胜率写成真实排行榜实力。

## 4. 在本机重建训练资料

保留的是输入管线和 schema。请自行下载官方允许使用的回放，或在官方引擎中生成本机实验；公开仓库不代替用户取得官方授权。

Top10 回放流程：

```text
官方回放 ZIP
  -> extract_focus_episodes_from_zip.py
  -> 提取输出 summary.json
  -> build_top10_focus_imitation_dataset.py
  -> 可见决策 JSONL
  -> convert_top10_focus_to_arch_curriculum.py
  -> Arch option-prior curriculum JSONL
  -> train_arch_replay_curriculum_sample_prior.py
```

具体参数以源码 `--help` 为准。以下三步在 `source/project` 中执行；输入 ZIP 与 leaderboard CSV 由使用者自行从官方取得：

```powershell
python scripts/extract_focus_episodes_from_zip.py --zip data/local_episodes.zip --leaderboard data/local_leaderboard.csv --out-dir recordings/my_focus --top 10
python scripts/build_top10_focus_imitation_dataset.py --summary recordings/my_focus/summary.json --top 10 --out-jsonl recordings/imitation/my_top10.jsonl
python scripts/convert_top10_focus_to_arch_curriculum.py --input recordings/imitation/my_top10.jsonl --out-jsonl recordings/imitation/my_curriculum.jsonl
```

转换脚本中同时带有历史默认输出路径。新实验应额外指定 `--out-json`、`--out-md`、`--report` 到自己的实验目录，防止覆盖归档摘要。

## 5. 训练两个仍有研究价值的 prior

**Option prior** 学习给定可见状态的选项分布，属于加权模仿/离线 curriculum，并非已证实改进的强化学习策略：

```powershell
python scripts/train_arch_replay_curriculum_sample_prior.py --data recordings/imitation/my_curriculum.jsonl --device cpu --epochs 10 --out-dir artifacts/my_option_prior --out-json recordings/my_option_prior.json --out-md recordings/my_option_prior.md --report report/MY_OPTION_PRIOR.md
```

生产实验还需 `--manifest` 指向自己的数据清单；记录来源 hash、各局分组、目标与采样规则。`--device cuda` 可切到 GPU。历史脚本默认 `--folds 5`，但旧 `_row_key` 包含事件序号和行号，实际按决策行分割。旧 Top10 features 还包含 `reward:*`、`retreat_chosen`，且旧 `state_num` 使用依赖结果/选择的 `sample_weight`。这些都是泄漏风险；原历史指标不能当成独立游戏 holdout 的证据。

**本次已在公开副本修正**，特征版本为 `actor-public-option-prior-v2`：只接受明确的可见状态标签；剔除结果、已选动作及离线来源/排名标签；权重只参与 loss。优先按 `episode_id` 分组，连同双方 seat 和重复来源一起进入相同 split；无 episode ID 时按整个 `source` 保守分组。缺失全部标识或不足两个独立组时拒绝训练。若 hash fold 为空，只以完整组补足，绝不逐行挪动。

验证命令（仓库根目录，需安装 torch）：

```powershell
python -m unittest discover -s tests -p test_training_features.py -v
```

本次 7 项测试包括合成数据的一轮 CPU 训练；没有据此重新验证历史官方数据上的性能。v2 输入维度和分组方式已改变，旧 checkpoint/旧准确率不继承这些保证，应重新生成训练产物。

**Route availability prior** 预测开局未能完成攻击路线和最终败局风险，用于筛选需要检查的局面：

```powershell
python scripts/train_arch_route_availability_prior.py --input recordings/imitation/my_route_curriculum.jsonl --device cpu --epochs 320 --out-dir artifacts/my_route_prior --out-json recordings/my_route_prior.json --out-md recordings/my_route_prior.md --report report/MY_ROUTE_PRIOR.md --no-framework-receipts
```

`my_route_curriculum.jsonl` 与上面的 option-prior schema 不同，应由 `build_arch_opening_route_curriculum.py` 或其兼容 schema 的本地生成流程产生，不能互换。需要框架训练回执时删除 `--no-framework-receipts` 并提供 `--framework-root`。

## 6. 从训练指标走向实战验证

1. 保持规则 spine；将 prior 的错误转成**一个**可检查的候选决策条件。
2. 同一套代码、卡组、对手和种子做 control/candidate 对照，检查实际触发次数。
3. 按独立 shard 汇总；只有均值差 >= 2×差值标准误或 95% CI 不重叠，才可判 KEEP。没有触发、没有同状态对照时，胜率差不能解释为候选动作的因果收益。
4. 同时检查 Arch >=83%、Iono >=55%、Crustle min >=89%、dual >=max(90%, rolling baseline)。不得降低门槛。
5. 退步即回滚，并写回归记录。AUC、模仿准确率和对随机对手胜率都不能替代实战验证。

历史项目未证明 RL/MCTS 优于规则 spine。请把新训练结果当作待验证候选，不把历史失败权重当成推荐模型。仓库不配置自动 Kaggle 提交；比赛本身也已进入历史资料整理阶段。

## 已知边界

`core/cards.py`、`core/engine.py`、`core/obs.py` 只曾写在架构计划中，本次盘点没有找到实现。旧文档提及的 `graveyard/pre-reset-20260622` 分支在现有本地仓库中不存在。旧终端截图与真实训练日志的可用情况见发布清单，不补造缺失证据。
