# 05 · 下载完整牌表，再连接本地模拟与训练

本页提供**整副 60 张牌**的下载与使用流程，整理于 2026-12-01。[Agent 设置](01-agent-setup.md) · [训练方法](../history/TRAINING_GUIDE.md)

## 可以直接下载什么

- [整批公开牌表 JSON](../downloads/decks/all-public-decks.json)：11 个精确变体，每个含顺序保留的 60 个 ID、原始 CSV 文本和 SHA256。
- [下载清单](../downloads/decks/manifest.json)：文件来源、访问类别、牌张数、顺序/多重集校验和与每副牌的下载路径。
- [网页索引](../data/deck-downloads.json)：按图鉴的 `deck_id` 关联变体、下载链接及 CLI。

这些文件只包含已公开的项目配置或 MIT 框架中的牌表；不是完整卡牌数据库，不含图片、官方引擎、对局回放、模型权重或私有 pilot。卡牌 ID 要和自己取得的官方引擎版本对应。

| 图鉴卡组 | 默认完整配置 | 访问方式 |
|---|---|---|
| Archaludon | 本项目主策略配置 | [archaludon.csv](../downloads/decks/archaludon.csv) |
| Dragapult | 本地研究变体 | [dragapult.csv](../downloads/decks/dragapult.csv) |
| Dragapult 另一变体 | MIT 框架 adapter；与上行不是同一 60 张 | [dragapult-framework.csv](../downloads/decks/dragapult-framework.csv) |
| Alakazam | 历史 best5 研究配置 | [alakazam.csv](../downloads/decks/alakazam.csv) |
| Iono | 官方原版 | 本机 `restore --deck iono`，不在公开整批文件中 |
| Mega Lucario | 本地研究变体 | [lucario.csv](../downloads/decks/lucario.csv) |
| Crustle / Articuno | MIT 框架 c385 | [crustle.csv](../downloads/decks/crustle.csv) |
| Marnie's Grimmsnarl | 原本地 `top_lb_01_flg.csv` 的实际牌组 | [grimmsnarl.csv](../downloads/decks/grimmsnarl.csv) |
| Mega Starmie / Mega Froslass | 本地研究配置 | [starmie.csv](../downloads/decks/starmie.csv) |
| Mega Abomasnow | 本地研究变体 | [abomasnow.csv](../downloads/decks/abomasnow.csv) |
| Mega Lopunny / Dudunsparce | MIT 框架 adapter | [mega-lopunny.csv](../downloads/decks/mega-lopunny.csv) |
| Raging Bolt / Ogerpon | MIT 框架 adapter | [raging-bolt.csv](../downloads/decks/raging-bolt.csv) |

本次用已安装的官方引擎核对了 ID：Crustle 线为 344/345，Articuno 为 414；646/647/648 是 Marnie 的 Grimmsnarl 线。因此旧文件名 `top_lb_01_flg.csv` 不能再当作 Crustle。Raging Bolt adapter 包含 63 Raging Bolt ex、96 Teal Mask Ogerpon ex，并有 99 Hearthflame Mask Ogerpon ex；这与物理卡牌比赛的其他名单没有做 ID 等价替换。

## 1. 单副与整批获取

下列命令都从仓库根目录执行。工具自身只需 Python 标准库：

```powershell
python tools/decks.py list
python tools/decks.py export --deck archaludon --out data/local/decks
python tools/decks.py export --deck all --out data/local/decks
python tools/decks.py verify --manifest data/local/decks/manifest.json
```

`export` 从 checkout 中复制精确文件，不联网。`all` 只导出公开配置，**不会偷偷下载或包含官方限制文件**。

从已部署的资料站获取同一批数据：

```powershell
python tools/decks.py fetch --deck archaludon --out data/local/fetched
python tools/decks.py fetch --deck all --out data/local/fetched
python tools/decks.py verify --manifest data/local/fetched/manifest.json
```

`fetch` 默认读取本项目 Pages 的 manifest，再逐一验证 CSV SHA256 和 60 张完整性；可用 `--base-url` 指向自己的同结构镜像。没有正确 hash 或牌张数时拒绝采用，不猜测替换数据。

如果只通过网页保存了整批 JSON，可以离线展开：

```powershell
python tools/decks.py unpack --bundle all-public-decks.json --out data/local/decks
python tools/decks.py verify --manifest data/local/decks/manifest.json
```

每个输出目录都保留 `manifest.json`。多次导出、下载或官方恢复到同一目录时，记录按 ID 合并，每项保留自己的 `origin`。已有不同内容、校验失败或并发目录锁会拒绝写入；清单以原子替换方式更新。不要删除仍有活跃任务持有的 `.deck-retrieval.lock`。

## 2. 官方原版只在自己电脑恢复

先在 Kaggle 阅读并接受适用规则，配置自己的访问身份。安装官方工具依赖后：

```powershell
python -m pip install -r requirements-official.txt
python tools/decks.py restore --deck iono --out data/local/decks --rules-accepted
python tools/decks.py restore --deck all --out data/local/official-decks --rules-accepted
```

`restore --deck all` 指的是四份官方原版：`iono`、`dragapult-official`、`lucario-official`、`abomasnow-official`。它们和本地研究变体的 ID、文件名分开。工具调用 Kaggle 下载指定公开数据集，在临时目录解包，必须匹配 [已核验官方配方](../../catalogs/sources/official-deck-restore.json) 的 SHA256；上游变动时停止，不拿任意 `deck.csv` 冒充原版。

这一步只恢复牌表。引擎与官方对手仍需要另行在本机恢复：

```powershell
python tools/official_assets.py engine --rules-accepted
python tools/official_assets.py starter-notebooks --rules-accepted
```

官方内容留在忽略目录，不进 Git 或公开整批包。接受规则标志不代替 Kaggle 自己的验证与授权。

## 3. 完整牌表到真实引擎 smoke

已恢复引擎时，可以检查任意下载牌表是否被当前引擎接受、策略返回值是否符合合法选择契约：

```powershell
python tools/decks.py smoke --deck-file data/local/decks/archaludon.csv --sdk source/project/data/sim/sample_submission --pilot archaludon --steps 30 --out data/local/smoke/archaludon.json
```

`--sdk` 接受自己电脑中的 `cg/` 或包含 `cg/` 的目录，不需要公开引擎。上面的 Archaludon 命令执行实际主策略；没有自动换牌表，也没有提交比赛。

其他卡组先检查数据与引擎管线：

```powershell
python tools/decks.py smoke --deck-file data/local/decks/raging-bolt.csv --sdk source/project/data/sim/sample_submission --pilot legal-random --steps 20
```

`legal-random` 只是合法随机选项的 plumbing 检查，不是对应强 pilot，也不是有效竞技基线。框架 adapter 文件存在，不代表已经恢复某位玩家的私有策略。

## 4. 真正运行一次本地收集与离线训练

从 Archaludon 主策略在自己安装的引擎中收集可见决策，再训练当前 option prior：

```powershell
python tools/decks.py collect --deck-file data/local/decks/archaludon.csv --sdk source/project/data/sim/sample_submission --pilot archaludon --games 4 --steps 200 --out data/local/curriculum/archaludon.jsonl
python -m pip install -r requirements-training.txt
python tools/decks.py train --data data/local/curriculum/archaludon.jsonl --out data/local/models/archaludon --device cpu --epochs 3
```

`collect` 使用两个独立的主策略实例进行同牌表本地模拟，记录选择前的公开 Active/Bench/自己手牌张数、合法选项和已选动作。对手隐藏手牌、盖住的奖赏卡 ID、搜索私有状态与终局信息不进入输入。只保留适配单选 prior 的行，并以整个 episode 分组。记录包括真实数据 SHA256、牌表 hash、pilot、局数和合法选择数。

`train` 核对旁边的 `.manifest.json` 数据 hash；如输入没有 receipt，则为本轮创建真实输入清单。结果与模型仅写在自己的 `data/local/`。`--device cuda` 可选，先按本机 CUDA 版本安装相容 PyTorch。

这条短管线验证下载、SDK、收集、按局划分和训练能够真正接起来。四场 mirror/截断轨迹、模仿学习准确率，均不能证明强化学习策略变强。其他卡组若使用 `legal-random` 收集，训练的只是随机选择示范，不应当作高质量训练数据。正式研究请按 [训练指南](../history/TRAINING_GUIDE.md) 使用真实公开 pilot/合法回放与独立真实场评测，再走单杠杆 pooled A/B。

Python 的 `--seed` 只控制本工具的随机策略；原生引擎 RNG 不由这个参数控制，因此此收集器不声称提供同种子配对因果实验。

## 本次实际验证

- 11 副公开配置全部经本地官方原生引擎成功起局，各执行 10 次合法选择。
- 主策略另执行 30 步合法选择检查；新 collector 用 Archaludon 跑四局，得到 309 行、4 个 episode，346 次合法选择。
- 这 309 行完成一轮 CPU 训练，按 3 个训练 episode / 1 个验证 episode 划分；模型和数据没有公开上传。
- Iono 在全新目录通过官方 Kaggle 下载恢复，60 张与登记 hash 一致。
- 使用与 Pages 完全相同的公开静态文件，经本地 HTTP 服务器下载到全新临时目录，逐副 hash 均匹配；整批 JSON 可离线展开。
- 自动测试覆盖完整性、分类、拒绝冲突、目录锁、逐次导出再恢复的 receipt 合并、隐私边界和新目录批量下载。

[机器可读验证记录](../../catalogs/retrieval/deck-engine-audit.json)。这些是管线验证，**不是胜率或排行榜成绩**。

```powershell
python -m unittest discover -s tests -p test_deck_retrieval.py -v
python -m unittest discover -s tests -p test_training_features.py -v
```

`tools/decks.py` 与新测试为本次新增的 MIT 工具代码；该许可不重新授权历史牌表、官方资料或第三方策略。
