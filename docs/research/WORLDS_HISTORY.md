# Worlds Masters history / 历年世界赛大师组

[The factual dataset](../data/worlds-masters-history.json) adds the complete officially published Masters top eight for **2024 and 2025**. It records final table position, public display name, event dates, the top-cut finish tier, and an archetype only when an official source explicitly supports it. Each row has separate ranking and archetype citations. It contains no account identifiers, contact information, other age divisions, full articles or 60-card lists.

| Event | Dates and location | Verified standings | Verified archetypes |
| --- | --- | ---: | ---: |
| 2024 Worlds | 16–18 August; Honolulu, Hawaiʻi | 8/8 | 6/8 |
| 2025 Worlds | 15–17 August; Anaheim, California | 8/8 | 3/8 |

The [2024 official results](https://worlds.2024.pokemon.com/en-us/news/world-championships-winners/) establish the full final order and dates. The [official replica-deck product description](https://www.pokemon.com/uk/pokemon-tcg/product-gallery/2024-pokemon-tcg-world-championships-decks) identifies Fernando Cifuentes's Iron Thorns ex and Jesse Parker's Miraidon ex. The [official event review](https://www.pokemon.com/de/news/drachen-pokemon-die-bei-dein-pokemon-weltmeisterschaften-2024-den-ton-angaben) identifies Seinosuke Shiokawa's Roaring Moon ex and the Regidrago VSTAR decks used by Raz Wolpe, Isaiah Bradner and Michael Davidson. It mentions an additional Regidrago player without naming them in that passage; this dataset does not assign that deck to either remaining row by elimination.

For 2025, the [official Masters standings and final-match report](https://worlds.2025.pokemon.com/en-us/championships/standings/?pillar=tcg) supply all eight final table positions, plus Riley McKay's Gardevoir ex and Justin Newdorf's Dragapult ex. Junya Tanaka's [official Japanese interview](https://www.pokemon-card.com/event/topplayers/playerlist/089.html) explicitly identifies Charizard ex as the deck used at WCS2025. The [official event home](https://worlds.2025.pokemon.com/en-us) establishes the dates and venue. Replica-product release dates are not used as tournament dates.

`placement` preserves the numeric order shown in the official final table. `finish_tier` normalizes a top-cut finish to 1, 2, 3 or 5, and `finish_stage` describes that normalized bracket level. These are separate concepts: Tanaka is fourth in the published 2025 table, while the Japanese profile calls his semifinal finish third place. The dataset keeps both representations and marks the normalization explicitly.

`deck_archetype: null` means this pass did not find a direct statement in the selected official sources. It does not claim the deck was never public. A player's deck from a Regional, International Championship, another year or a general season profile is insufficient evidence for their Worlds list. `has_full_decklist` is false throughout; source links are provided for further verification.

中文：这批资料新增16条真实官方大师组结果，其中9条卡组类型有独立的官方文字依据。未知项保留为空，不补猜；精确名次与并列淘汰赛档位分别记录。不同年份的卡池和赛制环境不同，不能把这些名次直接当成 Kaggle 模拟器的强弱或胜率标签。2023不在本批已核实数据范围内。
