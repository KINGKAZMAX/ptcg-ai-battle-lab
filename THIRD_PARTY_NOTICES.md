# Rights and attribution

This is an independent research archive, not an official Pokémon product.
Pokémon names and marks remain with their respective owners.

| Scope | Provenance and rights |
|---|---|
| `source/ptcg-team-framework/` | Original local standalone framework. Its existing MIT LICENSE is preserved and applies to that subtree. |
| `tools/decks.py` and `tests/test_deck_retrieval.py` | The new deck retrieval, verification and local training CLI and its tests are available under the [MIT License](LICENSES/MIT-deck-tools.txt). The CLI delegates model training to the existing research trainer. Deck records identify the source and applicable terms for each variant. |
| Deck cover artwork | The atlas and GitHub READMEs reference images served by official Pokémon hosts. The [per-deck record](docs/data/deck-covers.json) identifies each image, its official source page and its subject. Pokémon and its licensors retain the artwork rights. The deck downloads contain numeric deck lists. |
| `source/project/` and historical evidence | Curated working-tree snapshot of the local research project, based on [TomBombadyl/kaggle_pokemon](https://github.com/TomBombadyl/kaggle_pokemon), local commit `749d419`, with subsequent local changes. The upstream repository exposes no repository-wide license; this archive does not grant a new blanket license for that material. Existing author notices and provenance remain applicable. |
| Archaludon community foundation | `sample_archaludon_75wr_main.py` is tomatomato / masamikobayashi's [community notebook](https://www.kaggle.com/code/masamikobayashi/a-sample-archaludon-75-wr-vs-my-1300-starmie), marked Apache 2.0 on Kaggle. The local delegate's code matches the freshly downloaded notebook main-cell body. See `LICENSES/Apache-2.0.txt`. `archaludon_agent.py` incorporates an older community-v5 foundation and local R7/route modifications; that historical version's exact upstream URL/license chain was not independently recovered. No blanket MIT relicensing is asserted. |
| Official simulator, card data, starter notebooks, replay archives | Not mirrored. Obtain from the official sources after accepting the applicable rules. Generated models and training datasets are also not published here. |
| Top 10 descriptions | Short attributed summaries with links to the authors' own solutions, not copies of the full writeups or their assets. |
| Research diagrams | Existing project analysis graphics selected after visual privacy review; these are not historical terminal screenshots. |

The official [Simulation rules](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle/rules)
and [Strategy rules](https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy/rules)
govern competition data access and use. The right to own an algorithm or its
weights does not itself remove those data-use conditions. Check the terms of
the specific competition before training, deploying or redistributing assets.
