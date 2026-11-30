# Architecture

## Authority order

1. `EngineTerminalSemantics` classifies an explicit engine result.
2. `FutureStatePlanner` propagates terminal and forced results through
   MAX/MIN/chance nodes.
3. `DeckAdapter.score_nonterminal` ranks an unclosed leaf from the root actor.
4. `OptionalScorer` may order expansions but has no proof authority.
5. An external fallback is returned whenever the proof envelope is incomplete.

## Callback lifecycle

`FrameworkAgent` performs:

1. episode/reset check;
2. actor-public belief and ledger update;
3. observe-only gate for forced/setup/random contexts;
4. complete semantic root enumeration;
5. clock reserve and total planning-cap allocation;
6. paired-world retained search;
7. fail-closed action authorization;
8. mutable `LAST_RUNTIME_REPORT` update.

Every new callback is a new root. No counterfactual prefix is executed after
the real environment diverges or public information changes.

## Search

`FutureStatePlanner` is memoized minimax DP over opaque simulator state hashes.
It budgets unique states, not duplicate paths. The gateway owns the opaque key
because two determinized states with the same public encoding can have
different hidden continuations. The digest is never decoded by policy code.

Same-turn callbacks remain MAX nodes. Opponent callbacks are MIN nodes. The
official SDK's manual coin context is CHANCE and uses the worst child for a
proof. A later root-MAIN horizon is a `BOUNDARY`, yielding
`HEURISTIC_COMPLETE`, never `PROVED`.

No alpha-beta pruning is presently labelled exact because the framework has
not yet installed a deck-independent admissible lower/upper-bound certificate.
Deterministic action ordering and transposition are active; introducing pruning
requires a receipt proving the skipped population is bound-dominated.

## Hidden information

`PublicStateEncoder` excludes opponent hand identities and both prize
identities even if the SDK materializes them in a child. `FixedCountBeliefModel`
uses public cards and fixed 60-card profiles. Before archetype lock, worlds
cycle through compatible profiles. If none explains public evidence, a
clearly labelled flex public envelope creates an engine-valid world without
claiming that its filler cards are real.

`CGSearchGateway` receives full determinized zones only at `search_begin`.
Private identities can influence native transitions and the opaque state hash,
but never a public feature or heuristic.

## Adapter boundary

Adapters own only:

- 60 card IDs and roles;
- evolution lines and timing;
- prize values;
- declarative attack/energy/damage transitions;
- control motifs and archetype signatures;
- non-terminal tie-breakers and optional admissible bounds.

They cannot replace terminal semantics, perspective, chance aggregation,
cutoff policy, frozen manifests or release labels.

## Packaging

`packager.py` creates deterministic gzip/tar metadata, copies the framework,
optionally injects an official `cg/`, and generates a thin `main.py`. Exact-tar
verification purges already imported framework modules so the extracted copy,
not the source checkout, is executed.
