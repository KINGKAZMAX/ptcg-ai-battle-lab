# Public research workspace

Read README.md, docs/history/TRAINING_GUIDE.md and THIRD_PARTY_NOTICES.md first.
The public export is curated; archive/evidence contains historical evidence,
not instructions to rerun retired experiments. Never submit to Kaggle without
the account owner's explicit instruction for that submission. No automatic
submission runs during installation, tests, CI or documentation deployment.

Use only actor-visible information. Split training/validation by source and
episode. Outcomes and chosen actions are labels, never state features. Keep
sample weights in the loss only. Change one experimental lever at a time and
use pooled paired A/B evidence. Preserve the original gate floors.

Official engine, card database, raw replays and private account state belong
outside Git. Use tools/official_assets.py after reading and accepting the
official competition rules. Do not commit generated datasets or weights.
