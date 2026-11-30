# 可复用提示词与工作流

下面是从本项目实践归纳的**整理版模板**，不是虚构的历史原话。精简版保留实际有价值的约束，移除了个人路径、账户、重复交接和已废弃命令。原始日志的逐字内容仅在对应原件被选入且完成隐私审查时才保留。

## 1. 单杠杆实验

```text
目标：改善 Archaludon 在指定真实对手上的一个明确决策。
先读 agent、评测协议和既往 REJECT 结论。
写明基线 brain×deck、代码指纹、对手 pilot 和假设。
只改一个杠杆，保留可立即回滚的 control。
使用相同配置和配对种子，分多个独立 shard 评测。
报告样本数、触发数、均值、差值标准误、95% CI 和副作用。
未达到显著性判 NULL；退步判 REJECT 并记录回滚。
不得降低门槛，不因高离线指标自动接管 runtime。
```

## 2. 学习型 prior 的数据与泄漏审查

```text
先说明目标是模仿选项、预测路线失败，还是预测胜负。
仅使用 actor 在决策时可见的信息；不得加入对手隐藏手牌、
未来回合、最终结果等标签泄漏特征。
按 episode/source 分组切分；记录来源、hash、采样和权重。
区分“有风险的局面”与“有证据更好的替代动作”。
prior 只提出挖掘候选；exact same-state paired A/B 之后才讨论上线。
```

## 3. 多 agent 分工

```text
director：门槛、统计有效性和发布控制。
arch：主策略和通用决策。
iono / crustle：指定对局的单变量候选。
gputrain：数据 schema、训练器和离线指标。
intel：官方来源、真实对手、回放挖掘和归因。
共享 agent 文件取锁；每 lane 只写自己的记录和产物。
```

原工厂执行框架参考 `workflows/fleet/`（若该可移植工作流被保留）。本模板保留角色与约束，不要求继续使用任何具体 LLM 或自动提交脚本。

## Skill 盘点边界

项目主要把工作流写在 `AGENTS.md`、`RULINGS.md`、`fleet/roles/` 和 `PROMPTS.md` 中。找到的部分 `SKILL.md` 位于下载的第三方只读仓库（例如 video-curation、environment-interpretation），不能归为本项目原创，也不能据文件存在就认定历史上实际调用过。精简发布不复制无关第三方 skill 或用户全局私人 skill。
