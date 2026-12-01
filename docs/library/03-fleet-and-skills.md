# 03 · 本地 Skill 盘点与多 Agent 设置

对应编号 **WF-03、WF-04、WF-08、WF-10**。[Agent 入门](01-agent-setup.md) · [Prompt](02-project-prompts.md) · [机器可读目录](../data/agent-workflows.json)

## WF-10 · 本地 Skill 实际找到了什么

在本次可读取的项目、含隐藏目录的项目文件与个人 skill 目录中，**没有找到本工程原创的 `SKILL.md`**。不把角色文件改名后宣称是旧 skill，也不把文件存在等同于历史上真正调用过。

本工程实际采用以下结构：

| 类型 | 真正本地资料 | 当前公开方式 |
|---|---|---|
| 项目统一约束 | 原 `AGENTS.md` / `CLAUDE.md` | [脱敏历史规则](../../workflows/prompts/AGENTS.md)，重复部分只读一份 |
| 多 agent 合同 | `fleet/roles/_CONTRACT.md` | [原角色合同](../../workflows/fleet/roles/_CONTRACT.md) |
| 单轮运行 prompt | `fleet/roles/_ROUND.md` | [原轮次模板](../../workflows/fleet/roles/_ROUND.md) |
| 每角色任务 | arch / iono / crustle / gputrain / intel / director | [六个角色](#六个项目角色) |
| 专用三路 workflow | `.grok/workflows/hold-followup-3lane.rhai` | [脱敏真实原件](source/hold-followup-3lane.rhai) |
| 本地 trainer 角色 | `.cursor/agents/ptcg-rl-trainer.md` | [有用协调规则摘录](source/local-trainer-agent-excerpt.md)，省略旧路径和已退休训练流程 |

也发现下载的第三方 checkout 中有 `scout-top`、`meta-watch`、`extract-deck`、`build-submit`、环境解读等技能。它们属于其他作者/项目；本次没有复制整个技能包，也不把它们当作本工程原创或已实际运行的证据。通用私人 skill 与隐藏服务配置不属于项目公开范围。

当前使用时，直接把 [公开项目规则](../../AGENTS.md)、[通用提示词](02-project-prompts.md#wf-01--通用研究提示词) 与一个角色任务交给开发助手。这是一套可复用工作方式，不要求安装一个并不存在的历史 skill。

## 六个项目角色

| role | 当前复用范围 | 历史来源 |
|---|---|---|
| director | 汇总证据、门槛、回归与下一步；当前说明不启动提交 | [director.md](../../workflows/fleet/roles/director.md) |
| arch | Archaludon 通用策略与主牌表 | [arch.md](../../workflows/fleet/roles/arch.md) |
| iono | Archaludon 对 Iono 的专项候选/数据请求 | [iono.md](../../workflows/fleet/roles/iono.md) |
| crustle | 两个 Crustle 对手的最小值、尾部风险 | [crustle.md](../../workflows/fleet/roles/crustle.md) |
| gputrain | schema、采样、训练、按局验证及产物 | [gputrain.md](../../workflows/fleet/roles/gputrain.md) |
| intel | 官方来源、Top10、回放与提案；只读 brain | [intel.md](../../workflows/fleet/roles/intel.md) |

这些历史来源记录了当时分工，也包含旧状态。当前推荐操作使用本库训练指南与本页模板。特别是 director 原文中的旧自动上传/复交建议、gputrain 原文中的旧 Lucario 活跃路线、旧硬件满载策略，不自动沿用。

## WF-08 · 真实三路 HOLD workflow

[原件](source/hold-followup-3lane.rhai) 来自 2026-08-13。它把同一 HOLD 约束交给三路：

1. `arch-weakcell`：检查 Archaludon 弱局面，只写研究笔记。
2. `iono-realiono`：检查真实 Iono，只提出 curriculum/mining 下一步。
3. `intel-top10`：从 Top10 卡组与来源提出单杠杆候选。

每路都用 JSON 输出 `lane`、`summary`、`next_step`、`submitted:false` 和 `report_path`；最后合并可用结果。原文件的 CAP、日期、牌表路径是历史快照，绝不是今天的运行状态。

原件依赖当时的 Grok/Rhai `phase/parallel/complete` 运行时。本库没有伪装成通用 Python 启动器。换用任何开发助手时，可以复用同样的任务分离与输出结构；完整整理模板见 JSON 的 WF-08。

## 复用 Windows 多 shard 评估器

[Shard-Gate.ps1](../../workflows/fleet/Shard-Gate.ps1) 与 [Fleet-Common.ps1](../../workflows/fleet/Fleet-Common.ps1) 已使用当前公开目录的相对定位。完成官方恢复后，在仓库根目录的 PowerShell 中：

```powershell
$env:PTCG_PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
& .\workflows\fleet\Shard-Gate.ps1 -Role iono -Shards 2 -Script scripts\gate_archaludon.py -Games 50 -Extra @('--opponents','real_iono') -Label local_iono_baseline -ClearLeverEnv
```

显式 `-Shards 2` 是温和起点；历史硬件默认 lane 数量不代表新机器也适合。脚本在 `source/project` 运行 gate，把状态和日志写入被忽略的 `source/fleet/state`、`source/fleet/logs`。

`-ClearLeverEnv` 用于默认配置的 baseline。运行对照实验前要确认双方使用同一代码/牌表/对手、明确的种子政策与真正配对；**两次独立 pooled 调用并不会自动变成同种子配对 A/B**。全部历史 suite 还需要补齐所引用的对手，不只恢复 SDK。

## WF-03 / WF-04 · 按对手分工而不混淆 hero

- **Iono**：hero 仍是 Archaludon；先恢复 `real_iono` 官方 pilot，再看 setup/board-wipe/route-not-ready。
- **Crustle**：flg、majkel 分别报告后取 min。若 registry 使用 random pilot，明确注明，不写成恢复了榜上玩家私有程序。
- **Alakazam / Lucario / Dragapult 等**：作为对手阅读分类或框架适配器，不自动切换本工程主策略。

共享主策略文件的写入要取锁或串行。任何角色不得降低原门槛或以 prior AUC、模仿准确率、零触发的回放差值替代真实行为验证。

# 可安装 Skill

本次新增 [PTCG Battle Research](../../skills/ptcg-battle-research/SKILL.md)，依据本地 Fleet 分工、单杠杆规则和研究流程编写。可将 `skills/ptcg-battle-research` 放到 Codex 技能目录，再在此仓库内使用 `$ptcg-battle-research`。
