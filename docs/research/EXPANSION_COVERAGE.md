# 各份研究牌表用了哪些扩展包

11 份公开牌表各含 60 张，共 660 个卡位。我们将牌表中的数字 ID 与本机官方英文卡表关联，再按扩展包统计张数。结果覆盖 16 个有北美发售日期的扩展包和单列的 SVE 基本能量组。[下载 CSV](../data/expansion-coverage.csv) · [下载 JSON](../data/expansion-coverage.json) · [官方北美产品日历](https://press.pokemon.com/en/Items/Schedule/Pokemon-Trading-Card-Game?types=3)

在 CSV 里用 `variant_id` 选一副牌，再按 `card_copies` 降序排列，就能看出它主要依赖哪几个扩展包。用 `code` 筛选同一扩展包，则能比较不同牌表的投入。CSV 每行对应一个实际出现的「版本 × 扩展包」组合。JSON 还给出每组的不同卡牌 ID 数量。

例如在这 11 份配置中，Mega Evolution（MEG）贡献 105 个卡位，涉及 19 个不同 ID。两份多龙巴鲁托变体分别计数。SVE 的 122 个卡位单列，发售日留空。这里统计研究配置的构成，赛事使用率、牌表合法性和胜率需查相应赛事与规则。[参照牌表及版本](../downloads/decks/manifest.json)

### 重建统计

从仓库根目录运行。参数 `--cards` 指向你从官方渠道取得的英文卡表。脚本读取公开产品日历，只将按扩展包汇总后的统计写入输出目录。

```sh
python tools/build_expansion_coverage.py --cards source/project/data/EN_Card_Data.csv --out data/local/expansion-report
```

日期采用北美实体产品的官方发售日。研究牌表逐张采用模拟器为该 ID 登记的扩展包，其他再版的印刷日期和各地赛制资格可能不同。
