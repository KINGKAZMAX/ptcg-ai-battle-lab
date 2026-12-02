# 关键卡印刷版本与模拟器 ID 对照

核验日期：**2026-12-02**。提供 [JSON](../data/deck-card-index.json) 和 [CSV](../data/deck-card-index.csv)，覆盖项目 11 个卡组类别的 38 张关键卡。只整理名称、模拟器 ID、系列及收藏编号等事实；不包含卡图、招式正文、整份官方 CSV 或新的完整官方卡库。

## 如何建立对应关系

1. 在本机官方 `EN_Card_Data.csv` 读取选定卡的 ID、名称、Expansion、Collection No.，并使用已安装官方 `cg` API 交叉核对 ID/名称。
2. 读取 Pokémon Asia 英文站公开 deckbuilder 的**卡片元数据**，精确匹配系列代码、收藏编号与名称。保留它给出的对应印刷版卡页链接，不从搜索结果中随意选择同名图。
3. 每行分别提供 `official_url`（该版卡页）与 `print_evidence_url`（明文显示印刷号的官方元数据页）。卡页访问和标题核对结果另记在 `detail_page_check`，不把网络失败伪装成成功。

Asia 的 `SV06` 对应本地的 `TWM`，`ME01` 对应 `MEG` 等；两套代码分别保留，避免把模拟器数字 ID、商品系列码和收藏编号混成一个命名空间。官方站托管的用户 deckbuilder 页面在这里仅作为卡片印刷元数据证据，**不是赛事成绩或推荐整套卡组的证据**。

## 覆盖的主要印刷版

| 卡组 | 本地关键 ID | 已核验系列与收藏编号  官方印刷字段 |
|---|---|---|---|
| Archaludon | 190、666、57 | Archaludon ex SSP 130/191；Cinderace MEG 028/132；Relicanth TEF 084/162  [卡页](https://asia.pokemon-card.com/sg/card-search/detail/16695/) · [印刷号](https://asia.pokemon-card.com/sg/deck-build/recipe/HHWgDq-cBGgQK-eVRifw/) |
| Dragapult | 121、120 | Dragapult ex TWM 130/167；Drakloak TWM 129/167  [卡页](https://asia.pokemon-card.com/sg/card-search/detail/12613/) · [印刷号](https://asia.pokemon-card.com/sg/deck-build/recipe/OMxYOO-zndZvJ-whMEGR/) |
| Alakazam | 743、742 | Alakazam MEG 056/132；Kadabra MEG 055/132  [卡页](https://asia.pokemon-card.com/sg/card-search/detail/21648/) · [印刷号](https://asia.pokemon-card.com/sg/deck-build/recipe/RXfoHd-QVlGqY-FoUwvW/) |
| Iono | 269、265 | Iono’s Bellibolt ex JTG 053/159；Iono’s Voltorb JTG 047/159  [卡页](https://asia.pokemon-card.com/sg/card-search/detail/17900/) · [印刷号](https://asia.pokemon-card.com/sg/deck-build/recipe/Ippxoy-fhbDeJ-PlNySV/) |
| Lucario | 678、677 | Mega Lucario ex MEG 077/132；Riolu MEG 076/132  [卡页](https://asia.pokemon-card.com/sg/card-search/detail/21669/) · [印刷号](https://asia.pokemon-card.com/sg/deck-build/recipe/ZHZCGs-lTwvAe-AFiSny/) |
| Crustle / Articuno | 345、414 | Crustle DRI 012/182；Team Rocket’s Articuno DRI 051/182  [卡页](https://asia.pokemon-card.com/sg/card-search/detail/19561/) · [印刷号](https://asia.pokemon-card.com/sg/deck-build/recipe/zepMwO-NbIChj-wKupqx/) |
| Grimmsnarl | 648、112 | Marnie’s Grimmsnarl ex DRI 136/182；Munkidori TWM 095/167  [卡页](https://asia.pokemon-card.com/sg/card-search/detail/18072/) · [印刷号](https://asia.pokemon-card.com/sg/deck-build/recipe/UZfWXe-UkCBLt-WjHPpq/) |
| Starmie / Froslass | 1031、861 | Mega Starmie ex POR 021/088；Mega Froslass ex ASC 047/217  [卡页](https://asia.pokemon-card.com/sg/card-search/detail/24991/) · [印刷号](https://asia.pokemon-card.com/sg/deck-build/recipe/ebMFzP-tAgXsb-FMItej/) |
| Abomasnow | 723、721 | Mega Abomasnow ex MEG 036/132；Kyogre MEG 034/132  [卡页](https://asia.pokemon-card.com/sg/card-search/detail/21628/) · [印刷号](https://asia.pokemon-card.com/sg/deck-build/recipe/RiMjwu-Hsflur-kJsGeC/) |
| Mega Lopunny | 849、66 | Mega Lopunny ex PFL 084/094；Dudunsparce TEF 129/162  [卡页](https://asia.pokemon-card.com/sg/card-search/detail/22194/) · [印刷号](https://asia.pokemon-card.com/sg/deck-build/recipe/IkeJtv-sMrjpk-NIzhmK/) |
| Raging Bolt | 63、96、99、171 | Raging Bolt ex TEF 123/162；Teal Mask Ogerpon ex TWM 025/167；Hearthflame Mask Ogerpon ex TWM 040/167；非 ex Raging Bolt SCR 111/142  [卡页](https://asia.pokemon-card.com/sg/card-search/detail/12213/) · [印刷号](https://asia.pokemon-card.com/sg/deck-build/recipe/MgIWJC-KwCKmz-aOLNKT/) |

逐项直接来源放在 JSON/CSV 行中，便于网页按卡组筛选。`public_variant_ids` 还列出该卡在当前可下载本地配置中的实际成员关系；`primary_deck_id` 是本次阅读分类，不能据此推断战术贡献。

## 状态的含义

- `exact_print_verified`：本地官方系列/编号与官方公开印刷元数据完整相符；不是只比较名字。
- `same_card_print_reference`：另一印刷版本的参考，不能标成精确同版。
- `name_match_only`：仅确认名字，未建立印刷/玩法身份。
- `unresolved`：来源不足，不能推定映射。

本次保留的 38 行都有精确印刷元数据支持。搜索时遇到的同名其他印刷并未混入：例如 Black Bolt 的同名 Crustle，不能因为名字和 HP 相同就当作本地 DRI 012 的 anti-ex 版本；Mega Lucario ex 的其他稀有度页，也不能冒充本地 MEG 077 的印刷号。

收藏编号有时以三位数显示，按数值和系列共同比较；不要只凭 `130` 等裸编号建立跨系列映射。也不要把这个选定事实索引作为完整卡牌规则实现、赛制合法性判定或所有重印版可互换的保证。完整运行仍须自行取得相应版本官方引擎及其适用授权。
