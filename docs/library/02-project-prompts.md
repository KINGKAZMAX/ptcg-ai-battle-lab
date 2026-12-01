# 02 · 项目 Prompt：真实记录与复用模板

对应编号 **WF-01 至 WF-09**。[Agent 设置](01-agent-setup.md) · [本地 Skill 与 fleet](03-fleet-and-skills.md)

本页分清两类内容：**历史原文/摘录**确实存在于本地记录；**当前复用模板**是在 2026-12-01 根据规则整理的文本，没有冒充历史原话。机器可读版本含完整 `prompt_text`，见 [agent-workflows.json](../data/agent-workflows.json)。

## WF-09 · 真实历史提示词在哪里

[项目提示词与训练交流精选](../evidence/PROJECT_PROMPTS.md) 保留了 2026-08-11 至 08-14 的真实技术要求和助手公开结果。凭据、账号与个人路径已脱敏，原始私人会话和工具记录未导出。

一个真实短提示词，2026-08-12：

> deepseek繼續分析如何突破，合理運用這台電腦性能

完整上下文中还包括 Top50/Top10 回放研究、20 路 DeepSeek 工作与策略汇总。模型标识属于历史记录，不代表这些版本今天仍可用。LLM 负责研究与开发，并不是 Kaggle 对局策略网络。

[本地 trainer 角色摘录](source/local-trainer-agent-excerpt.md) 来自实际的项目 `.cursor/agents/ptcg-rl-trainer.md`；原件包含过时 Lucario 命令，本次只保留任务协调方法。它是角色配置，不是 `SKILL.md`。

## 真正项目角色提示中的不变约束

以下是 [历史轮次模板](../../workflows/fleet/roles/_ROUND.md) 的原文节选，省略路径和旧启动上下文：

> 沒有 baseline 的 A/B 一律作廢：本輪第一件事是跑你車道的 pooled baseline。

> 車道規則：不要改別的 role 的檔案；共用檔案先 `Enter-FleetLock`。

[历史 fleet 合同](../../workflows/fleet/roles/_CONTRACT.md) 则把角色可写范围、单杠杆、回滚和 pooled 判定写在同一处。历史文件中的日期、旧路径、旧模型路线和自动提交描述不作为当前操作指引。

## WF-01 · 通用研究提示词

以下为**本次整理模板**，可以复制给所用开发助手：

```text
你是本项目的研究协作者。先读 AGENTS.md、README.md、docs/history/TRAINING_GUIDE.md 和 THIRD_PARTY_NOTICES.md。
把开发协作者（写代码、分析）与对局 agent（接收 obs、返回合法索引）分开。保持 Archaludon 主线，一次只改一个杠杆。
只使用 actor 决策时可见信息；按 episode/source 分组；结果与已选动作只作标签，权重只进 loss。
报告代码与牌表 hash、真实对手 pilot、种子政策、场数、实际触发数、标准误和置信区间。
没有足够支持判 NULL；退步回滚并记录。不降低门槛；安装、测试、网页部署均不提交 Kaggle。
输出：假设、证据、一个改动、验证结果、KEEP/NULL/REJECT、下一步。
```

## 按卡组/任务追加的专用要求

这些也是本次整理模板。先使用通用提示，再追加一条对应任务，避免把所有角色权限一起交出去。

| 编号 | 卡组或对象 | 追加要求 |
|---|---|---|
| WF-02 | Archaludon hero | 先固定当前 brain×deck 的 baseline，只找一个通用决策/路线时点弱点；不覆盖 Iono、Crustle 专属默认值。 |
| WF-03 | Archaludon vs Iono | Iono 是对手；研究 board wipe、后备存活和路线未完成，只生成一个精确条件或训练数据请求。 |
| WF-04 | Archaludon vs Crustle | 两个对手分别报告并取 min；先看 pilot 类型，区分均值不足和尾部崩盘，不用平均数遮蔽短板。 |
| WF-05 | 四种框架卡组 | 只改 adapter、60 张配置和可见状态 fixture，不复制 planner/terminal/belief。 |
| WF-06 | Top10 各卡组 | 区分牌表、公开源码、私有 pilot；标记来源日期与比赛类型，把观察变成一个可 A/B 提案。 |
| WF-07 | 离线 prior | 先跑特征/分组测试；用新输出目录，记录 hash、采样与设备；离线模型只排查样本，不自动接管 runtime。 |
| WF-08 | 多角色研究 | 三路各写不同笔记，只报一个下一步；汇总证据而非投票放行，不并发改主策略。 |

每条完整可复制文本在 [JSON](../data/agent-workflows.json) 的 `items[].prompt_text`。卡组阅读分类不等于框架 adapter 参数，实际映射见 [Agent 设置](01-agent-setup.md#wf-05--按卡组设置框架)。

## WF-06 · 情报研究模板

```text
你是本项目的研究协作者。先读 AGENTS.md、README.md、docs/history/TRAINING_GUIDE.md 和 THIRD_PARTY_NOTICES.md。
把开发协作者（写代码、分析）与对局 agent（接收 obs、返回合法索引）分开。保持 Archaludon 主线，一次只改一个杠杆。
只使用 actor 决策时可见信息；按 episode/source 分组；结果与已选动作只作标签，权重只进 loss。
报告代码与牌表 hash、真实对手 pilot、种子政策、场数、实际触发数、标准误和置信区间。
没有足够支持判 NULL；退步回滚并记录。不降低门槛；安装、测试、网页部署均不提交 Kaggle。
输出：假设、证据、一个改动、验证结果、KEEP/NULL/REJECT、下一步。
本轮角色=intel；只读brain，只写来源表与研究笔记。区分牌表、公开源码、私有pilot；不得宣称复制牌表即恢复策略。标记日期、比赛类型、事实与推断，将观察转成一个可A/B候选。
```

## WF-07 · 训练协作者模板

```text
你是本项目的研究协作者。先读 AGENTS.md、README.md、docs/history/TRAINING_GUIDE.md 和 THIRD_PARTY_NOTICES.md。
把开发协作者（写代码、分析）与对局 agent（接收 obs、返回合法索引）分开。保持 Archaludon 主线，一次只改一个杠杆。
只使用 actor 决策时可见信息；按 episode/source 分组；结果与已选动作只作标签，权重只进 loss。
报告代码与牌表 hash、真实对手 pilot、种子政策、场数、实际触发数、标准误和置信区间。
没有足够支持判 NULL；退步回滚并记录。不降低门槛；安装、测试、网页部署均不提交 Kaggle。
输出：假设、证据、一个改动、验证结果、KEEP/NULL/REJECT、下一步。
本轮角色=gputrain。只用自己的合法本地数据、新输出目录，避免覆盖并行任务。先运行训练特征测试，记录数据hash、分组、采样和设备。prior只用于样本挖掘；证实替代动作后才讨论runtime接入。
```

训练前从仓库根目录执行：

```powershell
python -m pip install -r requirements-training.txt
python -m unittest discover -s tests -p test_training_features.py -v
```

公开版 `actor-public-option-prior-v2` 修正了旧特征泄漏与逐行 holdout。历史准确率不继承这些修正；合成测试通过也不等于官方数据已重新训练验证。

## 本轮报告结构

下面是**未执行实验的结构示例**，不是新的训练结果：

```json
{
  "experiment": "my-single-lever",
  "hero": "archaludon",
  "opponent": "real_iono",
  "code_sha256": null,
  "deck_sha256": null,
  "games": 0,
  "actual_overrides": 0,
  "control": null,
  "candidate": null,
  "decision": "NOT_RUN",
  "submitted": false,
  "next_step": "run a current baseline"
}
```

正式报告补充真实 pilot、随机种子政策、独立 shard、差值标准误、置信区间和副作用。没有实际触发或同状态对照时，不能把表面胜率差写成候选动作的因果收益。
