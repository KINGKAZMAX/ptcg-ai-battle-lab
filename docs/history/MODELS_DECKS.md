# 模型、agent 与卡组

此目录区分三种东西：执行对局的 agent、离线训练的 prior，以及辅助写代码/分析报告的 LLM。归档于 2026-11-30。历史分数是各条记录当时的读数，不能跨时间直接比较，也不是当前榜单。

## 推荐保留的可复用部分

| 类别 | 入口 | 用途 | 证据边界 |
|---|---|---|---|
| 规则 spine | `source/project/agent/archaludon_agent.py` | Archaludon ex / Cinderace；合法动作与空后备保护 | 历史 pin 1196.1 μ 由 R7 版本取得；当前源码已多次迭代，不能宣称与 pin 相同 |
| 规划框架 | `source/ptcg-team-framework/src/ptcg_team_framework/` | Actor-public ledger、belief、paired-world 搜索、失败闭合与卡组适配器 | 可移植测试和官方 SDK 真正对局是两级验证 |
| 离线 option prior | `source/project/scripts/train_arch_replay_curriculum_sample_prior.py` | Hash embedding + MLP 的 legal-option scorer；加权模仿数据 | 只产出 curriculum/mining 候选，不授予 ship 权限 |
| 离线 route prior | `source/project/scripts/train_arch_route_availability_prior.py` | 线性二分类：route_failure / loss，state / state_action 四种组合 | 高 AUC 仍是风险识别能力，不能证明替代动作有效 |
| 评测与门槛 | `source/project/eval/`；`scripts/director_gate.py` | 区分真实 pilot 和随机 pilot；多 shard 与代码指纹审计 | 失效或过期数据应 fail closed |

不打包重复/失败/过期 checkpoint；官方或衍生数据存在使用限制时，保留管线、schema 和来源，由使用者自行取得数据并重训。

## 卡组分类

| 用途 | 代表卡组或适配器 | 说明 |
|---|---|---|
| 本项目主线 | Archaludon ex / Cinderace | Duraludon→Archaludon ex，Cinderace 和 Relicanth 路线；旧 Charmeleon 变体不再作为推荐 |
| 重点真实对手 | Iono / Bellibolt ex、Alakazam | 路线完成时间与 no_active 是主要历史弱点 |
| 其他真实基线 | Dragapult ex、Mega Lucario ex、Mega Abomasnow ex | 官方规则样例及其卡组，用作 native pilot 基线 |
| 控制/消耗对手 | Crustle；Marnie / Grimmsnarl | 检查 deck-out、能量否决与真实 pilot 强度；仅复制牌表时要明确标成 mimic |
| 框架适配器 | c385、mega-lopunny、dragapult、raging-bolt | 便于继续开发；适配器存在不代表该卡组已有排行榜成绩 |

具体每个本地卡组的文件 hash 和 60 张验证结果（如果保留该列表）见 `catalogs/history/curated-decks.json`。卡牌 ID 的含义与规则必须使用相应版本的官方数据库，不自行换用其他赛制的同名卡。

## 历史模型结论（仅保留可避免重蹈覆辙的信息）

- Archaludon R7 的 1196.1 μ 为 2026-06 记录。当前 gate、代码、卡组与这个历史版本不同。
- Dragapult 规则 v3 的 880.9 μ、SearchScorer×Lucario 的 660.5 μ、导入 Alakazam 规则的 659.0 μ，显示当时规则/搜索比多条复杂训练路线稳定。
- Lucario field RL+MCTS v5 的 580.6 μ 低于 basic model4 的 651.3 μ；PPO 蒸馏、AZ self-play、deck GA 等没有建立优于规则的证据，精简发布不收这些旧权重。
- 2026-08 的 CUDA route prior、Top10 curriculum、ranker 研究，反复得到 mining-only / NO_EXACT_AB。离线预测提升没有转化成通过 gate 的替换策略。旧 option-prior 的逐行 holdout、结果/已选动作标签和权重作为输入还有泄漏问题；历史准确率不能作为已通过独立游戏泛化验证的指标。本次公开副本已修正为 `actor-public-option-prior-v2`，以 7 项合成数据测试验证输入不受结果/选择/权重标签影响，并保持 episode/source 分组；没有重新验证历史官方数据表现。

原始历史数字的权威上下文来自原项目 `eval/AGENT_CATALOG_FULL.md`、`report/LADDER_BEST_SO_FAR.md`、`RULINGS.md` 和 `DAILY_LOG.md`；若精简版只留摘要，不表示缺失权重或截图已经恢复。

## 辅助开发模型记录

| 模型/工具标识 | 项目内证据 | 实际角色 |
|---|---|---|
| `grok-4.5` | 原 `PROMPTS.md` 的启动命令 | 终端工厂与辅助迭代 |
| `deepseek-v4-flash` / `deepseek-v4-pro` | 2026-08-12/14 的研究报告与 fanout 记录 | 并行分析和研究综合；不是对局策略网络 |
| Codex / Claude / Cursor | 项目指令、报告及交接记录 | 编辑、审计、编排；未找到精确模型标识的记录不补猜版本 |

以上是归档文件中的标识，没有把它们写成当前服务可用性或能力声明。项目中出现过某个模型名称，也不代表每轮实验都调用过它。
