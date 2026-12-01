# 按序号与卡组分类的视觉证据

精选10张已经存在于本地项目的历史研究图，覆盖策略结构、卡组构成、对局区间和训练验证。它们不是终端截图；本次没有找到原始历史终端截图，也没有生成替代画面。所有图片保持原始字节，逐张完成可见隐私和PNG元数据检查。

机器可读目录见 [evidence-gallery.json](../data/evidence-gallery.json)。`src` 相对 `docs/`；可按 `order` 排序、按 `deck_slug` 筛选。

## 01. 从本地验证到官方证据的流程

归属：`general` · 类型：`workflow_diagram` · 稳定ID：`evidence-001`

![编译、入口契约、SDK对局、公开运行和精确产物核验的证据链。](images/10_evidence_ladder.png)

通用验证流程；图中绿色/灰色状态属于原历史研究，不能视为本次重跑。

## 02. Alakazam：可见状态与合法动作评分

归属：`alakazam` · 类型：`policy_architecture` · 稳定ID：`evidence-002`

![Alakazam 历史策略由可见状态、布场、伤害计算、干扰与决策评分组成。](images/01_policy_architecture.png)

历史 Alakazam 规则评分示例；不是当前 Archaludon 默认策略。

## 03. Alakazam：卡组构成

归属：`alakazam` · 类型：`deck_composition` · 稳定ID：`evidence-003`

![Alakazam 卡组的宝可梦、训练家和能量占比，以及重复最多的卡牌ID。](images/03-alakazam-deck-composition.png)

历史样例卡组构成；具体60张列表以对应卡组CSV为准。

## 04. Alakazam：对局胜率与不确定性

归属：`alakazam` · 类型：`evaluation_chart` · 稳定ID：`evidence-004`

![历史公开对手审计的胜率森林图，展示 exact V8 与 reliability candidate 的 Wilson 95% 区间。](images/04-alakazam-matchup-intervals.png)

原图包含一个 Grimmsnarl proxy 对手，代理对手胜率不能当作真实竞技强度；不是当前榜单。

## 05. Alakazam：小样本改善的复核

归属：`alakazam` · 类型：`validation_diagnostic` · 稳定ID：`evidence-005`

![两种候选在32局与96局每对手时的胜率差，说明较大样本如何推翻初步改善。](images/05-alakazam-batch-drift.png)

保留这一复核反例以避免只发布成功样本；它不是推荐上线的候选。

## 06. Meta router：按公开局面切换策略

归属：`meta-router` · 类型：`policy_architecture` · 稳定ID：`evidence-006`

![Contextual mill V22 从可见对手类型、Crustle时机、Great Tusk时机进入本地和远端验证。](images/03_contextual_mechanism_map.png)

历史 router 研究机制图；不构成当前推荐提交或最新排名的证明。

## 07. Meta router：对照与置信区间

归属：`meta-router` · 类型：`evaluation_chart` · 稳定ID：`evidence-007`

![原历史本地门控图展示 control 501/960 与 contextual mill 575/960，以及差值区间。](images/07-meta-router-local-gate.png)

原图为 released-SDK 本地结果，未在本次发布中重跑；不能直接换算 Kaggle μ。

## 08. Mega Lopunny：换位到伤害的路线

归属：`rmy` · 类型：`policy_architecture` · 稳定ID：`evidence-008`

![Dunsparce过牌、Buneary布场、Air Balloon换位与Mega Lopunny ex攻击的历史机制图。](images/08-rmy-movement-mechanism.png)

以 RMY 历史 Mega Lopunny 研究为归属，不代表 Archaludon 主线。

## 09. Mega Lopunny：60张卡组功能构成

归属：`rmy` · 类型：`deck_composition` · 稳定ID：`evidence-009`

![Mega Lopunny 历史卡组的攻击线、检索、特殊能量、过牌与支援者功能分配。](images/09-rmy-deck-composition.png)

历史研究卡组构成；没有重新绘制或替换原图中的数字。

## 10. Mega Lopunny：回放一致性与实战门控

归属：`rmy` · 类型：`validation_diagnostic` · 稳定ID：`evidence-010`

![对照 replay semantic agreement 与896局本地对局胜场，展示单看模仿一致性会误选候选。](images/10-rmy-replay-versus-game-gate.png)

原历史方法审计；本地面板不等同于最新比赛真实场。
