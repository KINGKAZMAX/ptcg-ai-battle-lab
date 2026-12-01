---
name: ptcg-battle-research
description: Run reproducible Pokémon TCG AI deck, pilot and curriculum experiments using the PTCG Battle Lab repository. Use for paired matchup gates, actor-visible feature audits, local SDK setup, and measured keep or reject decisions.
---

# PTCG Battle Research

This portable skill was assembled from the repository's historical project rules in December 2026. Use it with a checkout of PTCG Battle Lab.

1. Name the deck, pilot, opponent registry, seed policy, game count and one proposed change. Read `docs/library/01-agent-setup.md` for setup and `docs/history/TRAINING_GUIDE.md` for the matching commands.
2. Restore the required official engine and opponent through `tools/official_assets.py`. Confirm that the opponent pilot is available locally before treating the result as a real matchup. Random pilot rows describe that instrument only.
3. Use identical deck and opponent inputs across paired A/B arms. Pool independent shards and report the delta with uncertainty and override coverage. A change that never fires provides no causal evidence. Mark noisy or undersupported changes as HOLD.
4. For learning work, restrict input features to the actor's available information. Split by episode and keep final outcomes, chosen actions and sample weights outside state features. Use the weights in the loss. Check candidate actions against the engine's legal options.
5. Preserve the gate floors stated in `source/project/scripts/director_gate.py`. Keep experiment logs and unlicensed official files local. Publish a concise decision, its denominator and reproducible paths. Kaggle submission requires separate authorization from the account owner.

Use `docs/library/02-project-prompts.md` for the historical Prompt selection and `docs/library/03-fleet-and-skills.md` for role configuration and provenance.
