# 01 · 设置开发协作者与对局 agent

整理日期：2026-12-01。对应编号 **WF-01、WF-02、WF-05**。[提示词](02-project-prompts.md) · [Skill 与 fleet](03-fleet-and-skills.md) · [完整训练指南](../history/TRAINING_GUIDE.md)

## 先区分两种 agent

- **对局 agent**：接收模拟器的 `obs`，返回合法选项索引；在选牌阶段按比赛接口返回 60 张卡。主策略入口为 [archaludon_agent.py](../../source/project/agent/archaludon_agent.py)。
- **开发协作者**：阅读项目、分析回放、改代码或训练 prior 的终端/聊天助手。arch、iono、gputrain 等是工作分工，不是额外的对局策略网络。

本库不需要复制作者的个人账号设置。给协作者提供 [项目 AGENTS](../../AGENTS.md)、一个明确的角色任务，以及本轮可读/可写范围即可。本页不依赖某一种 LLM 客户端的专用配置。

## WF-01 · 可运行的最小设置

仓库根目录执行，Python >=3.11：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install ./source/ptcg-team-framework
ptcg-team decks
ptcg-team doctor
```

Linux/macOS 用 `source .venv/bin/activate` 激活环境。`doctor` 仅验证 adapter，不检查 SDK，也不证明比赛强度。

接真实模拟器前，先在 Kaggle 阅读并接受适用规则，配置自己的官方访问身份，然后从仓库根目录执行：

```powershell
python -m pip install -r requirements-official.txt
python tools/official_assets.py engine --rules-accepted
python tools/official_assets.py starter-notebooks --rules-accepted
```

官方 SDK、完整卡库、官方 pilot 与原始回放只恢复在本机，不能因可下载而推断可公开镜像。离线 prior 训练另装 `requirements-training.txt`。

## WF-02 · 绑定 Archaludon 主策略

| 设置 | 当前公开入口 |
|---|---|
| hero brain | `source/project/agent/archaludon_agent.py` |
| hero 60 张牌表 | `source/project/agent_decks/archaludon_ex_cinderace.csv` |
| gate | `source/project/scripts/gate_archaludon.py` |
| 对手与 pilot 对应 | `source/project/field/registry.json`、`agent/official_registry.py` |
| 默认门槛 | Arch 83 / Iono 55 / Crustle min 89 / dual max(90, baseline) |

完成官方恢复后，从 `source/project` 执行：

```powershell
python scripts/gate_archaludon.py --games 20 --opponents real_iono --report
```

`--games` 为每个对手的场数。这个命令检查管线，不构成 KEEP。Iono 是本轮**对手**，hero 仍为 Archaludon。历史 1196.1 μ 来自明确旧版本，不是公开快照的当前保证。

## WF-05 · 按卡组设置框架

实际内置 adapter 只有以下四个。它们是继续开发的骨架，并非四套都已验证的排行榜冠军：

| 阅读分类 | `--deck` 参数 | 创建目录 |
|---|---|---|
| Crustle / Articuno 控制 | `c385` | `work/c385` |
| Mega Lopunny / Dudunsparce | `mega-lopunny` | `work/mega-lopunny` |
| Dragapult | `dragapult` | `work/dragapult` |
| Raging Bolt | `raging-bolt` | `work/raging-bolt` |

例如从仓库根目录执行：

```powershell
ptcg-team doctor --deck dragapult
ptcg-team init --deck dragapult --dest work/dragapult
```

`init` 在新目录写入 `deck.csv`、`adapter.json`、`AGENTS.md` 与 fixture 说明。已有同名文件时拒绝覆盖；新实验使用新目录。复用 planner、terminal、belief、release、packager，只新增卡组角色、先验与 actor-public fixtures。

Alakazam、Iono、Lucario、Grimmsnarl、Starmie、Abomasnow 在本库中有历史策略或对手资料；不要把它们的阅读分类 slug 直接当成上述框架已支持的 `--deck`。

## 给每个开发协作者的实际输入

1. 当前公开项目规则和本页。
2. [通用研究提示词](02-project-prompts.md#wf-01--通用研究提示词)。
3. [对应角色](03-fleet-and-skills.md#六个项目角色) 的单一任务。
4. 本轮真实输入、可写文件、实验名称、baseline 和一个判断标准。

协作者不需要取得所有角色的写权限。多个协作者修改同一主策略时，采用已有协作锁或串行写入；不要同时启动两份写同一输出目录的训练。
