# PTCG Team Framework

An MIT-licensed, deck-adapter-first framework for building Pokémon TCG AI
agents without cloning search, terminal, hidden-information, release or
packaging code for every deck.

The deployable architecture is:

> actor-public ledger + archetype belief + paired-world minimax/DP safety
> lower bound + an optional scorer for ordering and non-proof leaves.

The repository intentionally does **not** include the competition SDK, card
database, Kaggle token, private replay, account identity or trained weights.
Supply the official `cg/` directory only when running or packaging locally.

## Quick start

```bash
python -m venv .venv
.venv/bin/pip install -e .
ptcg-team decks
ptcg-team doctor
ptcg-team init --deck dragapult --dest work/dragapult
```

The built-in reference adapters are:

- `c385` — Crustle / Team Rocket's Articuno control;
- `mega-lopunny` — Mega Lopunny / Dudunsparce;
- `dragapult` — evolution and distributed damage;
- `raging-bolt` — energy acceleration and variable damage.

A fifth deck normally adds only:

1. one `StaticDeckAdapter` (roles, evolution, attacks, priors and motifs);
2. one 60-line `deck.csv`;
3. executable actor-public fixtures;
4. one account manifest when it goes onto a team ladder.

It must not copy `planner.py`, `terminal.py`, `belief.py`, `release.py` or
`packager.py`.

## Run the portable tests

```bash
PYTHONPATH=src:tests python -m unittest discover -s tests -v
```

The suite covers hidden-information invariance, prize-score direction,
ordered selections, paired worlds, MAX/MIN/chance, opaque transpositions,
cutoff failure closure, four deck fixtures, two release gates, account
isolation, append-only receipts and deterministic exact-tar execution.

The native SDK bridge has a separate smoke because the SDK is not redistributable:

```bash
PYTHONPATH=src:/path/to/sample_submission \
  python tests/manual_cg_smoke.py
```

After packaging with the SDK, execute the selected callable from the exact tar:

```bash
python tests/manual_bundle_cg_smoke.py --bundle build/submission.tar.gz
```

## Build an audited bundle

```bash
ptcg-team package \
  --deck c385 \
  --framework-id my-c385-v1 \
  --sdk-cg /path/to/sample_submission/cg \
  --out build/submission.tar.gz
```

The exact tar is executed without `__file__`. The audit requires the public
surface to be exactly `DECK / FRAMEWORK_ID / LAST_RUNTIME_REPORT / agent`, and
the last callable must be `agent`. Omitting `--sdk-cg` intentionally produces
an install/packaging scaffold whose runtime fails closed to the starter
fallback; it is not a ladder-ready search agent.

## Daily team lane

```bash
ptcg-team account-init \
  --root research/team-ladder \
  --account account-a --owner alice --deck c385

ptcg-team limits --root research/team-ladder --account account-a

ptcg-team package-account \
  --root research/team-ladder --account account-a \
  --framework-id account-a-c385-v1 \
  --sdk-cg /path/to/sample_submission/cg \
  --out build/account-a/submission.tar.gz

ptcg-team harvest \
  --root research/team-ladder \
  --account account-a --submission-id 12345678
```

`ptcg-team submit` is deliberately hard to invoke: owner identity, a passed
gate report, exact bundle SHA256, exact-tar audit, available quota and literal
`--confirm SUBMIT` are all required. The library API also refuses a submission
unless `authorized=True`.

See [the runbook](docs/team-framework-runbook.md),
[architecture](docs/architecture.md), and
[status audit](docs/team-framework-status.md) before treating a candidate as
competitive. The requirement-by-requirement handoff evidence is recorded in
[the completion audit](docs/completion-audit.md).

To hand the whole project to a friend without parent-repository state:

```bash
ptcg-team export-source --out dist/ptcg-team-framework-source.tar.gz
```

The export is deterministic, contains a content manifest, excludes build,
venv, replay and bytecode directories, and rejects local absolute paths or
credential-shaped text. A source archive may be extracted and exported again
with the same SHA256; the generated `SOURCE_MANIFEST.json` is never treated as
source input.

## Safety and proof labels

- Actual engine terminal results outrank every heuristic or model.
- The first non-terminal prize field is exactly
  `opponent_remaining_prizes - self_remaining_prizes`.
- Chance is adversarial for proof; expectation is non-proof only.
- Sibling candidates use identical paired world IDs.
- Timeout, depth, unique-state, action, world, response and runtime
  incompleteness all fail closed.
- `PROVED`, `HEURISTIC_COMPLETE`, `PARTIAL`, `OPEN` and `FAILED` are distinct.
- A learned scorer changes order only; it cannot remove actions or upgrade a
  cutoff into proof.

Pokémon and Pokémon TCG are trademarks of their respective owners. This is an
independent engineering project and is not affiliated with or endorsed by
The Pokémon Company, Nintendo, Creatures, Game Freak or Kaggle.
