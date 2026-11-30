# RULINGS — what we tried, what happened, and the standing decisions

**Purpose.** This is the single, durable record of every approach we have tried in this
competition, the *measured* outcome, and *why* it worked or failed. It exists so that we can
delete dead code without losing the lesson, and so we never re-run a failed experiment by
accident. It replaces the ~15 scattered handoff/instruction files and the 157 KB append-only
`PROGRESS.md`.

**How to use it.**
- Part 1 is the **honest scoreboard** (measured ladder μ).
- Part 2 records **what we tried**, organized by category, each with a verdict.
- Part 3 is the **standing rulings** — decisions that constrain future work.
- Part 4 is the **grounded game/competition facts** (rules, scoring, information model).
- Part 5 is the **graveyard index** — what was deleted and how to resurrect it.

Every claim here cites its evidence. If a row has no evidence, it is an **assumption** and is
labelled as such. *Do not add unmeasured claims to Parts 1–4.*

Snapshot of the pre-reset repo: branch `graveyard/pre-reset-20260622`, commit `5a17cfe`.

---

## Part 0 — Operating mindset (read this first, every time)

These are not deck notes. They are the **recurring mistakes behind 43 sessions of stalled
progress**, distilled into the mindset that must govern *all* future work — agents, decks, RL,
research, everything. Each one cost us real μ. The specific failures in Parts 1–2 are just symptoms
of these.

1. **Measure; never assume.** Our biggest losses came from unverified beliefs: "we can see the
   opponent's cards" (false — imperfect info), "local pool win-rate predicts μ" (false), "this one
   μ reading is real" (false — it drifted 734→500). *Rule:* every load-bearing fact is verified
   against the real engine / real field / repeated reading before we build on it.
2. **Simplicity wins here — earn every bit of complexity.** Every complex method we built (PPO,
   distill, deck-GA, MCTS, AlphaZero) *lost to plain rules/search* on the ladder. Our best agent was
   an imported rule-based notebook. *Rule:* start from the simplest thing that wins; add complexity
   only when it beats the simple floor on the real-field gate (R3).
3. **Pilot before deck; measure what we have before training something new.** The same deck swung
   474 μ on pilot quality alone (659 vs ~185). *Rule:* when tempted to "train a new deck," first
   find which deck the *proven pilot* wins with — that's an eval question, not a training project.
4. **The real field is the only judge.** Proxy opponents (`pool_*`), random, and mirror-only
   self-play repeatedly misled us into shipping agents that collapsed on the ladder. *Rule:* gate on
   mined real decks + public agents, always (R2).
5. **Ship nothing ungated.** The ~185 agent was uploaded without clearing the gate. *Rule:* L0–L2 on
   the real field, then a ≥2-reading ladder probe, *before* a submission counts (R1, R3).
6. **Finish and verify one thing before starting the next.** The "disjointed, segmented" feeling
   came from spawning new tracks before validating the last. *Rule:* sequential, gated work; one
   source of truth per concern (R10); no parallel half-finished experiments.
7. **Ground decisions in math and the actual game.** It is an imperfect-information POMDP on a
   TrueSkill ladder. Use the right tools for that (belief/determinized search, best-arm
   identification, Wilson/SPRT) — not vibes (R5, R9).
8. **880.9 μ is best so far, not the goal.** Dragapult v3 rules (ref 53989933) set the **interim bar**
   every agent must **beat** before we call it progress. Field top ~1350; mid-pack ~1100+. Never
   frame 880.9 as "done" — we **expect and need** to exceed it.

> If a plan violates one of these, stop and fix the plan. These supersede enthusiasm for any
> particular deck, model, or idea.

---

## Part 1 — The honest scoreboard (measured ladder μ)

Source: `eval/ladder_log.csv`, `report/ladder_history.csv` (updated **2026-06-26**, Session 45).
Field scale: **top ~1350, mid-pack ~1100+**. **Bar to beat: 880.9 μ** (Dragapult v3, ref 53989933).

| Rank | Agent (brain × deck) | Best μ | Verdict |
|------|----------------------|-------:|---------|
| **1** | **Dragapult ex v3 (Crispin rules + bench guard R7)** | **880.9** | **Best so far.** Ref 53989933. Only agent >800 μ. |
| 2 | Dragapult ex v2 (Crispin + wrapper) | 833.0 | Superseded. Ref 53950779. |
| 3 | **SearchScorer × real Mega Lucario ex** | **660.5** | Best **home-grown** brain. Ref 53869254. |
| 4 | Imported rule-based Alakazam ("ryotasueyoshi best5") | 659.0 | External pilot. Ref 53913404. |
| 5 | Lucario RL+MCTS model4 (basic notebook) | 651.3 | **Beats field v5 MCTS** on same deck. Ref 53946742. |
| 6 | HeuristicScorer × Kyogre | 633.0 (peaked 672.7) | Ref 53854707. |
| 7 | SearchScorer × Kyogre +2e probe | 626.0 | Ref 53856711. |
| 8 | SearchScorer × Trevenant | 615.6 | Ref 53916377. |
| 9 | SearchScorer × gen19 GA deck | 600.7 | GA < hand Kyogre. |
| 10 | LearnedScorer Track B | 585.1 | Retired. Ref 53868798. |
| 11 | **Lucario v5 field RL+MCTS** (25 cycles) | **580.6** | Ref 53995982. **Below model4 & Search** — deprioritize. |
| 12 | SearchScorer × Abomasnow | 548.6 | Ref 53856676. |
| 13 | SearchScorer × Alakazam leader | 545.6 | Our Search << imported best5. |
| 14 | LucarioScorer + smart bench | 535.6 | Ref 53886522. |
| 15 | LucarioSearchScorer × Lucario v2 | 500.1 | Ref 53930648. |
| 16–21 | Learned / early MCTS / v2 field | 185–490 | See `eval/ladder_scoreboard_full_20260626.md`. |

**Full table (21 COMPLETE submissions):** [`eval/ladder_scoreboard_full_20260626.md`](../eval/ladder_scoreboard_full_20260626.md).
`eval/ladder_log.csv` is **incomplete** (6 rows) — do not use it alone.

**Note on row 13 (the MCTS Alakazam, recorded 2026-06-22):** A small MCTS/transformer policy
(d_model 128, 2 heads, 1+1 layers, search count 12; `run_meta.json` recoverable from commit
`cc34059`) was trained with the **sample MCTS notebook** on the `top_mined_alakazam` deck. Per that
sample's design it learned against a **fixed Snorlax/`sample_deck` opponent + mirror self-play** —
the exact narrow-opponent flaw RULINGS already flags (2A, AZ row). Submitted to the ladder, it sits
at **~185 μ** (user-reported; not verifiable from the sandbox — no Kaggle egress). 185 ≪ the 600
starting μ ⇒ it loses nearly every ladder game, exactly as an overfit-to-Snorlax policy should. The
Alakazam *deck* is strong (659 μ with a rule-based pilot, row 2); the **~185 is the MCTS brain, not
the deck** — a clean 470-point demonstration of Rulings R3 (rules beat our RL) and R4 (pilot
dominates deck). **Action: retire this submission.**

**The one-sentence summary of 43 sessions:** *every reinforcement-learning, distillation, and
MCTS approach we built underperformed simple hand-tuned rules and search — and the single best
agent on our board was an imported public rule-based notebook.* That is the central fact the
rebuild must reckon with.

---

## Part 2 — What we tried, by category

### 2A. Agents / "brains" (the decision policy)

| Brain | What it is | Result | Verdict |
|-------|-----------|--------|---------|
| HeuristicScorer | Hand-tuned MAIN priority + context handlers (`agent/agent.py`) | 633 μ on Kyogre | **KEEP (baseline).** Simple, stable, our 3rd-best. |
| SearchScorer | Heuristic + shallow `search_*` rerank | **660.5 μ** on Lucario | **KEEP (baseline).** Best home-grown. |
| LucarioScorer | Port of public Lucario sample policy + smart bench | 600 (only 2 episodes) | Inconclusive; deck-specific. |
| **DragapultScorer (official Crispin sample + wrapper)** | `agent/dragapult_agent.py` on `dragapult_ex_sample.csv` | **850.5** | **Best so far (2026-06-22).** Ref 53950779. **Bar to beat** — not the goal. |
| RuleCoreScorer + deck_tech | Generic brain + per-deck "tech" overrides | Public gate 9–15% | **FAILED.** Crustle matchup never cleared ~15%. Over-engineered. |
| LearnedScorer (Track B) | MaskablePPO trained on one deck, distilled to npz | 469–585 μ | **FAILED to beat rules.** Per-deck retrain required; shared distill = bug. |
| LucarioMCTSScorer | RL policy + MCTS at inference | 324.6 μ | **FAILED.** Slow, empty-bench losses, early-iter checkpoint ≠ ladder. |
| AZ (AlphaZero port) | Self-play MCTS + policy/value net (`rl/az_train.py`) | Public L1 gate 9.7% | **FAILED.** Overfit to 1–2 training opponents; never gated. |

**Cross-cutting lesson:** none of the learned/search-heavy brains beat hand-tuned rules on the
ladder. Reasons recur: (a) trained/evaluated against the wrong opponents (random, mirror-only,
or `pool_*` proxies), (b) local win-rate did not predict μ, (c) checkpoints shipped before
gating, (d) latency/stability problems at inference.

### 2B. Decks / archetypes

Real-meta lists (mined from competition episodes) — these are the field, keep them:
`real_mega_lucario_ex`, `real_dragapult_ex`, `real_mega_abomasnow_ex`, `real_iono`,
`top_mined_{alakazam,trevenant,dragapult_ex,iono,mega_abomasnow_ex,mega_lucario_ex}`.

| Deck | Best result | Verdict |
|------|-------------|---------|
| Mega Lucario ex (real) | **660.5 μ** (Search); 651.3 μ (basic MCTS model4); 580.6 μ (field v5 MCTS) | Search > RL on same deck. |
| Dragapult ex (official Crispin sample) | **880.9 μ** | **Best so far.** Matched pilot×deck only. |
| Alakazam (single-prize aggro) | 659 μ (imported pilot) | **Strong when piloted well.** Our own pilots lose the Iono matchup (~13–30%). Pilot, not deck. |
| Kyogre (big-basic Water) | 633 μ | Stable, simple, good heuristic pilot. |
| Trevenant control | 615.6 μ | Mid. |
| Mega Abomasnow ex (Water) | 548.6 μ | Original "deck_concept_v1"; mediocre. |
| `pool_*` proxy decks (Crustle, Bellibolt, Greninja, …) | n/a | **RETIRE as eval opponents.** Memory + docs: worse than the real mined field; gating on them mispredicted μ. |
| deck-RL / GA outputs (gen19, robust_*) | 598.8 μ best | **Did not beat hand-built Kyogre.** Blind GA was collapse-prone. |
| `search_variants/*` energy-grid decks | ≤626 μ | Minor; the +2e Kyogre variant was the useful one. |

### 2C. Optimization loops / RL machinery

| Loop | Files | Verdict |
|------|-------|---------|
| Track A — rules + shallow search | `agent/{agent,evalfn,search_policy}.py`, `scripts/deck_search.py`, `gate_track_a.py` | **KEEP, slim down.** Source of every result ≥615 μ. |
| Track B — per-deck PPO + distill | `rl/{train_rl,train_ppo,cabt_env,league}.py`, `scripts/{distill_policy,train_track_b_deck,gate_track_b}.py` | **RETIRE.** Best output 585 μ < rules; high complexity. Lessons captured; code to graveyard. |
| Track C — deck GA / "robust deck search" | `rl/{deck_genome,deck_balance,train_deck_campaign,robust_search,robust_fitness,winrate_surrogate,meta_solver}.py`, `report/{deck_rl,robust_deck_rl*}` (~180 files) | **RETIRE.** Blind GA collapse-prone; outputs never beat hand decks. Replace with scoped, field-evaluated search (Pillar 4). |
| Lucario RL+MCTS (Kaggle notebook era) | `notebooks/lucario/`, early `lucario_mcts_*` | **RETIRE.** 324.6 μ; empty-bench losses; Snorlax/sample-deck training. |
| Lucario field RL+MCTS (local fresh, 2026-06-22) | `agent/lucario_mcts_{runtime,policy}.py`, `scripts/train_lucario_field_mcts.py`, `rl_mcts_field/` | **EXPERIMENTAL — R3 gated.** Fresh: real `agent_decks/{real_*,top_mined_*}` opponents, opp deck in `search_begin`, LucarioScorer fallback. 5-cycle CPU train in progress. Must beat SearchScorer 668 on real-field gate + ≥2-reading ladder before ship. |
| AZ self-play | `rl/az_train.py`, `report/az/` | **RETIRE.** Failed public gate; revisit only after Pillars 0–3 exist. |

### 2D. Validation / evaluation methods (the trust problem)

| Method | Verdict |
|--------|---------|
| Local win-rate vs `pool_*` proxy decks | **DISTRUST.** Repeatedly failed to predict μ (own docs: "local pool WR does not predict μ"). |
| Local win-rate vs *real mined* field + public agents (`gate_vs_public.py`) | **Closer, still imperfect.** Best local predictor we have; even it underrated Kyogre (13% local → 672 μ). |
| Self-play vs random / mirror-only | **INVALID for ladder.** Caused every RL overfit. Never use as a ladder proxy. |
| Kaggle ladder μ (after COMPLETE + ~40 min) | **GROUND TRUTH** — but slow, noisy early (high σ), and capped at 5 uploads/day. |
| Re-upload same brain×deck to “verify port” | **WASTE (R12).** Session 50: Alakazam best5 re-upload after 53913404 @ 659 μ — zero iteration value. |
| Episode replay mining | **Underused golden ticket.** Scripts exist but ran on empty inputs (Kaggle egress blocked in sandbox). Pillar 0 fixes this. |

---

## Part 3 — Standing rulings (decisions that bind future work)

> These are the durable "rules of the game" for *us*. Change them only with measured evidence,
> and record the change here.

- **R1 — Trust no single μ reading.** A score is N(μ, σ²); early σ is large. The same Lucario
  agent read **734.6 then 500.1**. Require **≥2 readings ≥40 min apart**, and prefer agents whose
  μ is *stable*, not peak. (Evidence: submission_log, memory `never-assume-scores`.)
- **R2 — The real field is the only valid opponent set.** Gate against *mined real decks +
  imported public agents*, never `pool_*` proxies or random/mirror self-play. (Evidence: 2D.)
- **R3 — Rules/search is the proven floor; an ML method must beat it on the ladder to ship.**
  Nothing learned has beaten hand-tuned rules yet. New ML ships only after it clears the
  best rule-based μ on the *real-field gate* AND a ≥2-reading ladder probe. **Concrete cost of
  ignoring this:** the MCTS/transformer Alakazam was trained vs a Snorlax/sample opponent and
  shipped without clearing the gate → **~185 μ** on the ladder (row 13), our worst result ever.
  Every RL/MCTS/distill agent we have shipped has lost to plain rules/search. (Evidence: Part 1, row 13.)
- **R4 — Pilot dominates deck; fix the pilot before chasing decks.** The *same* Alakazam deck
  scored **659 μ** with a rule-based pilot and **~185 μ** with a trained MCTS pilot — a **474-point
  swing from the brain alone** (rows 2 vs 13). So "let's train a different deck" is usually the wrong
  instinct: first find which real deck the *proven pilot* wins with (build `eval/`, gate across our
  decks), then improve the pilot. Exotic decks and fresh RL training come after. (Evidence: 2B, Part 1.)
- **R5 — This is an imperfect-information game.** Opponent hand/deck/prizes are hidden (Part 4).
  Use determinized / information-set search + belief modeling, never naïve perfect-info minimax.
- **R6 — No in-game online learning.** Kaggle calls `agent(obs)` once per decision under a
  10-min/player clock with no training API and no torch in the tarball. "Online learning" means
  **between-submission daily retrain**, not in-match weight updates. (Evidence: Part 4, META_NOTES.)
- **R7 — Never crash; always return a legal selection.** A single exception forfeits the game;
  validation failure = ERROR (no ladder). Bench ≥1 Basic whenever legal (empty-bench → `no_active`
  loss was a real μ sink). Dragapult Phase 2: `agent/dragapult_bench_guard.py` wired in
  `dragapult_agent.py` (mandatory first basic on bench when `bench_count==0`). Kaggle **10:00/player**
  is cumulative **decision think-time forfeit** (not a μ penalty for long games); see
  `data/CABT_API.md`, `data/COMPETITION_SCORING.md`. (Evidence: COMPETITION_SCORING, repo_cleanup_plan.)
- **R8 — Every reported win-rate carries its metadata.** game count, opponent set, seed policy,
  deck path, brain name — or it does not count.
- **R9 — Margin/speed do not change μ.** Per-episode μ moves on W/L/draw only. Optimize win
  probability and stability, not blowout margin. (Evidence: COMPETITION_SCORING.)
- **R10 — One source of truth per concern.** Decisions → this file. Current state/next action →
  `STATE.md`. System design → `ARCHITECTURE.md`. Game/API facts → `data/` canon. No new
  top-level handoff/instruction files. (This ruling exists to prevent the sprawl we just cleaned.)
- **R11 — Rules before mixture.** For each deck: (1) gate global rules on the real field, (2) add
  matchup levers one archetype at a time with measured improvement, (3) only then weight eval/training
  by field distribution. Meta tracker informs phase 3; it does not skip phases 1–2. (Decision: Session 44d.)
- **R12 — Never re-upload a brain×deck we already laddered.** Check
  `eval/AGENT_CATALOG_FULL.md` / `eval/ladder_log.csv` first. If that **same brain × same deck**
  already has a COMPLETE ladder row, **do not upload again** to “verify the port,” “repackage,” or
  “get another reading” — that burns a daily slot with **zero iteration value**. Porting notebook →
  `agent/` ends at **dry-run package + local harness gate**; ladder truth already exists for that row.
  **Allowed uploads:** (a) a **material change** — different brain logic, deck list, levers, or scorer
  that is a **new catalog row** with a stated μ hypothesis; (b) **final lock-in** near competition
  deadline (Sep 2026 Strategy / ~Aug Simulation) when manually selecting **2 Finals** — re-ship the
  best-known tarball only then, not during development. **Evidence:** Session 50 — re-uploaded
  ryotasueyoshi Alakazam best5 after ref **53913404** already showed **659.0 μ** (2026-06-21); wasted
  1/5 daily upload. *The point of uploads is to iterate and improve, not to replay proven rows.*
  **Enforcement:** `python scripts/check_upload_eligible.py` must exit 0 before upload;
  iteration loop in `data/EVAL_PROTOCOL.md` §9.

## Part 4 — Grounded game / competition facts

Cite the source doc; do not paraphrase from memory.

### Competition shape (`data/CABT_API.md`, `README.md`, `data/OFFICIAL_*`)
- Two sibling competitions. **Strategy** (this repo's primary, ends **2026-09-14**) is judged on
  agent stability, deck-design concepts, simulation performance, and a written report. The
  **Simulation** ladder (ends ~2026-08-16/17) is the live TrueSkill Elo that produces μ.
- Organizers: The Pokémon Company × HEROZ × Matsuo Institute. ~2,000-card Standard format.
- **Per-player clock: 10 minutes total per game.** Running out = immediate loss.

### Agent contract (`data/CABT_API.md`)
- `agent(obs_dict) -> list[int]`, called once per decision. Returns 0-based indices into
  `obs["select"]["option"]`, with `minCount ≤ len ≤ maxCount`, distinct, in range.
- **Deck-selection phase:** when `select` and `current` are both `None`, return **60 card IDs**.
- `select.type` (11 kinds: MAIN, CARD, ENERGY, ATTACK, EVOLVE, YES_NO, …) and `select.context`
  (49 purposes: MAIN, SETUP_*, SWITCH, ATTACK, EVOLVE, DISCARD, MULLIGAN, …) drive a
  per-context dispatch — the proven structure for a rule-based pilot.

### Information model — **imperfect information** (`data/CABT_API.md:38-44`)
> **This is the load-bearing correction for the rebuild.**

| Visible to us | Hidden from us |
|---------------|----------------|
| Our full hand | **Opponent hand → count only (`handCount`)** |
| Both actives, both benches | **Both deck orderings (`deckCount` only)** |
| Both discards, attached energy/tools | **Face-down prizes (`None`)** |
| Stadium, status conditions, turn flags | Opponent's hidden choices until revealed |

Implications: opponent's *board* (what they've committed) is public; their *resources* (hand,
draw, prizes) are private. Correct algorithms operate over **information sets / belief states**,
not a single known opponent state. **TODO (Pillar 1): verify this empirically against the local
engine (`cg.dll`/`libcg.so`) before building on it** — the API doc is mostly official but we no
longer take any load-bearing fact on trust.

### Scoring (`data/COMPETITION_SCORING.md`)
- Each submission's skill = Gaussian **N(μ, σ²)**. Per **episode** (one game vs one opponent),
  μ moves on **win/loss/draw only**; magnitude scales with surprise and current σ. **Margin and
  speed do not enter the μ update.** New agents get heavy episode volume (σ shrinks fast).
- μ ≈ 600 at COMPLETE is the *initialized* rating after a self-validation episode, **not** field
  performance. Real movement after ~40 min.
- Operationally tempo still matters: a fast loss is still a loss, and weak agents simply lose
  more episodes — so reduce loss modes (deck-out, `no_active`), don't chase blowouts.

### Submission limits (`data/SUBMISSION_PLAYBOOK.md`, `data/COMPETITION_SCORING.md`)
- **5 uploads / team / day.** **2 Final Submissions** count for final placement — *manually
  select them*; auto-select may pick the latest two, not your best two. "Disabled" ≠ timeout.

### Meta facts (`data/META_NOTES.md`)
- **Deck choice + clean piloting dominate** rule-based quality; simple linear gameplans beat
  fragile combo decks for a heuristic pilot.
- **Meta is rock-paper-scissors and shifts fast** (historic Crustle anti-ex spike → non-ex
  attackers gained). This is *why* we need a daily meta tracker (Pillar 2).
- **Single-prize aggro (Alakazam + Dudunsparce)** is a live, strong archetype.

---

## Part 5 — Graveyard index (deleted code, how to get it back)

Everything below was removed from `main` during the Session-44 reset. Full content is preserved
at branch **`graveyard/pre-reset-20260622`** (commit `5a17cfe`). To inspect or restore:

```bash
git show graveyard/pre-reset-20260622:<path>            # view one file
git checkout graveyard/pre-reset-20260622 -- <path>     # restore one file
git log graveyard/pre-reset-20260622                    # full pre-reset history
```

| Removed | Why (ruling) | Lesson captured in |
|---------|--------------|--------------------|
| Track B PPO/distill (`rl/train_rl.py`, `train_ppo.py`, distill scripts, `agent/learned_policy.py`) | R3 — never beat rules | 2A, 2C |
| Deck GA / robust search (`rl/deck_*`, `robust_*`, `meta_solver`, `winrate_surrogate`; `report/{deck_rl,robust_deck_rl*}`) | R3/R4 — collapse-prone, never beat hand decks | 2C |
| Lucario RL+MCTS (Kaggle notebook era) | `notebooks/lucario/`, Snorlax-era checkpoints | 324.6 μ; retired | 2C |
| `rl_mcts_basic/`, `notebooks/rl_mcts_field_train/` | Superseded by local `train_lucario_field_mcts.py` | removed 2026-06-22 | 2C |
| AZ self-play (`rl/az_train.py`, `report/az`) | failed public gate | 2A |
| `pool_*` proxy decks | R2 — invalid opponents | 2B/2D |
| ~15 top-level handoff/instruction `.md`, scattered `report/*plan*.md` | R10 — sprawl, superseded | this file + STATE.md |

*(The prune commit lists exact paths; this table is the rationale.)*
