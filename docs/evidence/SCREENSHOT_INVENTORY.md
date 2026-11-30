# 截图与过程证据清单

在检查的项目目录、旧项目会话附件和按项目名称筛选的本机 Screenshots 目录中，**没有找到原始历史终端截图**。没有重画或伪造“当时的终端画面”。本次找到的是 38 张 notebook/研究用图；其中已逐张查看 31 张。

按“删除重复、过时和无用材料”的要求，只推荐下面 3 张没有个人路径、email、密钥或账号 handle 的流程图作为可选补充。它们是历史研究图，**不是终端截图，也不是当前排名或策略效果的证明**。本清单没有复制图片；仓库最终保留哪些图，以公开文件清单为准。

## 精选流程图候选

| 图 | 用途 | 原项目相对位置 |
|---|---|---|
| `01_policy_architecture.png` | Policy scoring from observable state and legal actions; historical Alakazam example. | `kaggle_pokemon/notebooks/kaggle_pull/alakazam_2304_audit/output/v8_field_audit_visuals/01_policy_architecture.png` |
| `10_evidence_ladder.png` | Evidence chain: compile, loader probe, SDK game, public run and exact artifact validation. | `kaggle_pokemon/notebooks/kaggle_pull/alakazam_2304_audit/output/v8_field_audit_visuals/10_evidence_ladder.png` |
| `03_contextual_mechanism_map.png` | Historical contextual policy switch and validation structure, without account handles. | `kaggle_pokemon/notebooks/kaggle_pull/meta_router_844/output/observable_contextual_mill_visuals/03_contextual_mechanism_map.png` |

## 未收录的材料

- 两张 identity guard 图直接包含 Kaggle 账号 handle，未推荐发布。
- 其余已经查看的旧分数图、重复 loader 图和卡组分布图未推荐，避免用旧排名占据主要文档。
- 另 7 张 RMY notebook 研究图未继续审核，未推荐发布。
- 第三方游戏资源目录内的特效图和精灵图属于另一个工程，不应混入本项目训练过程证据。
- 原始会话中包含敏感信息，未导出；只提供经过脱敏的 [项目提示词精选](PROJECT_PROMPTS.md)。

## 可用的真实文本证据

原项目确有终端文本和日志，而截图未找到。例如 `kaggle_pokemon/eval/dragapult_baseline_session48_run.txt`、`kaggle_pokemon/eval/lucario_rules_baseline_session46_run.txt`、`fleet/logs/`。终端 stdout/stderr 是文字记录，不应转画为“历史截图”。必要的结果应通过当前公开训练说明、实验目录和去重后的指标数据呈现；原始日志仍需独立脱敏后才能发布。

完整逐文件审核记录和 SHA-256 见 [screenshot-inventory.json](../../catalogs/evidence/screenshot-inventory.json)。路径均为项目相对路径；未暴露私人目录位置。
