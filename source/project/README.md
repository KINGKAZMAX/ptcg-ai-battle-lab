# Primary policy and offline training source

This is a curated research snapshot, not the original full working directory.
The main policy is `agent/archaludon_agent.py`. It loads the locally supplied
official `cg` API and `agent_decks/archaludon_ex_cinderace.csv`.

From the repository root:

```sh
python -m pip install -r requirements-official.txt
python tools/official_assets.py engine --rules-accepted
```

Read and accept the official rules on Kaggle before using that command.
The helper places the official SDK in `data/sim/sample_submission/cg` and
card CSVs in the corresponding local locations, outside Git.

Offline training needs PyTorch and locally obtained permitted inputs; see
`../../docs/history/TRAINING_GUIDE.md`. The public option-prior trainer has
episode-grouped validation and audited actor-public features. It is a research
model, not a demonstrated upgrade to the rule-based policy.

`eval/` and `scripts/director_gate.py` preserve the historical evaluation
instrument. Restoring the engine alone is insufficient for the full historical
suite: supply every referenced deck and official/public opponent pilot locally.
Official pilot source is deliberately not mirrored. Newly downloaded pilot
versions and portability changes require a fresh evaluation baseline; historical
gate numbers cannot simply be transferred. No weights are needed for the primary
rule policy. Retired Lucario-MCTS deployment paths are not supported here.

The original ship thresholds remain 83 / 55 / 89 / max(90, baseline).
They do not constitute current evidence that this snapshot passes those gates.
