# 04 · Agent 工作流数据 schema

本次数据文件为 [docs/data/agent-workflows.json](../data/agent-workflows.json)，`schema_version = 1`，日期 2026-12-01。它同时供静态网页按序号、卡组、类型与来源状态展示。

| 字段 | 约定 |
|---|---|
| `items[].id` | 稳定编号 WF-01 至 WF-10 |
| `number` | 数字排序序号 |
| `title / summary / tags` | 人类可读的内容与检索词 |
| `kind` | setup / workflow / prompt / skill-audit |
| `status` | current_template / historical_source / verified_audit |
| `deck_ids` | 阅读分类 slug 数组，不等同于框架 --deck 参数 |
| `doc_path` | 仓库根目录相对 Markdown 路径，可转 GitHub blob 链接 |
| `source_paths` | 当前公开仓库内可核对的来源路径 |
| `steps` | 按顺序的操作或阅读步骤 |
| `commands` | 每条含 label、cwd、language、code；cwd 为仓库相对工作目录 |
| `prompt_text` | 可复制提示文本；空字符串表示该项只有审计记录 |
| `roles` | 六种角色的范围、卡组分类和历史来源 |
| `skill_audit` | 实际盘点结果、排除范围、历史原件到公开摘录的映射 |

`historical_source` 只说明原件/摘录确实存在，不证明当年每项指令都成功执行，也不构成今天的执行授权。`current_template` 是本次整理的新模板，不能标成历史原话。`verified_audit` 是可读取范围内的盘点结论。

界面按 `number` 排序，通过 `deck_ids` 过滤，并明确显示状态。命令只能作为文本展示/复制，网页加载不执行它们；官方资产恢复也不能绕过官方规则或账号验证。

无 API key、账号私密状态、隐藏服务配置或个人绝对路径字段。不要给数据添加一键自动提交的隐式行为。
