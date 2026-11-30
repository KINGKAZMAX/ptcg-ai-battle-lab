# Completion audit

Audit date: 2026-08-02. Scope: the independent MIT-licensed framework and its
handoff archive. This audit does not claim that any included deck is ladder
optimal or that a project-specific historical Major/Proof Gate has passed.

## Goal-to-evidence matrix

| Requirement | Authoritative implementation | Verification | Verdict |
|---|---|---|---|
| independent project, no parent runtime dependency | `pyproject.toml`, `LICENSE`, `AGENTS.md`, `source_export.py` | source archive extracted into a fresh directory, wheel built and installed there | PASS |
| friend/Codex can choose and continue a deck | `registry.py`, `cli.py`, root `AGENTS.md` | installed `ptcg-team decks`, `doctor`, and `init --deck` workflow | PASS |
| C385 plus three non-C385 families share one planner | four files under `adapters/`; one `planner.py` | all adapter fixtures and native SDK smokes | PASS |
| no hidden-information leakage | `encoder.py`, `belief.py`, opaque `cg_gateway.py` boundary | opponent hand/prize invariance and root-perspective tests | PASS |
| public prize/deck/board/attack/retreat ledger | `ledger.py`, `models.py` | ledger energy/status/control-obligation test | PASS |
| fixed-count archetype belief and paired worlds | `belief.py` | private-hand identity stability and planner paired-denominator tests | PASS |
| terminal authority above heuristic/model | `terminal.py`, `planner.py` | engine-reason and proved-terminal selection tests | PASS |
| complete semantic actions without physical permutation explosion | `actions.py` | ordered/unordered, exact-twin, large-twin and explicit population-limit tests | PASS |
| same retained root/worlds for siblings | `planner.py`, `contracts.py`, `cg_gateway.py` | paired-world planner tests and runtime receipts | PASS |
| unique-state DP, alternating MAX/MIN and adversarial chance | `planner.py` | MAX, MIN, chance and opaque-transposition tests | PASS |
| incomplete search fails closed | `planner.py`, `runtime.py` | deadline/depth/action/world/response tests; four native smokes return `OPEN` with fallback | PASS |
| optional NN has no proof authority | `scoring.py`, `planner.py` | scorer ordering test proves no candidate removal | PASS |
| exact, heuristic, partial, open and failed remain distinct | `models.py`, `release.py` | planner cutoff tests and separate Minor/Major gate tests | PASS |
| append-only training receipts | `receipts.py` | content-addressed idempotence and proof-eligibility test | PASS |
| account isolation for 4–5 team accounts | `accounts.py`, `kaggle_client.py` | isolated candidate/submission/episode/replay/quota stream tests | PASS |
| daily Minor gate does not wait for Major proof | `release.py` | same evidence passes Minor and fails incomplete Major | PASS |
| owner-gated submit and quota check | `cli.py`, `kaggle_client.py` | API rejects missing authorization; CLI binds owner, gate and exact SHA | PASS |
| deterministic thin Kaggle entry | `packager.py` | exact-tar execution, no `__file__`, last callable, reset, deck and manifest tests; exact-bundle native callback smoke | PASS |
| portable source handoff | `source_export.py` | privacy scan, deterministic build, manifest validation and export round-trip identity | PASS |

## Adapter fixture coverage

- C385: prize direction, deck-out recycle upper bound and control response.
- Mega Lopunny: evolution, moved-to-active damage and three-prize liability.
- Dragapult: evolution timing, 200 active damage, six distributed counters,
  multi-target prizes, weakness semantics and opponent promotion/response.
- Raging Bolt: energy availability/discard accounting, variable damage,
  two-prize tempo, bench liability and opponent prize-race response.

Fixtures are contract tests, not claims that every printed-card interaction is
fully modelled. A new interaction must add an actor-public fixture before it
may influence a release.

## Reproducible verification

From the project root:

```bash
python -m venv .venv
.venv/bin/pip install .
.venv/bin/ptcg-team decks
.venv/bin/ptcg-team doctor
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/ptcg-team init --deck dragapult --dest work/dragapult
.venv/bin/ptcg-team export-source --out dist/ptcg-team-framework-source.tar.gz
```

With the official, locally supplied SDK:

```bash
PYTHONPATH=src:/path/to/sample_submission \
  .venv/bin/python tests/manual_cg_smoke.py --deck c385
```

Repeat the last command for `mega-lopunny`, `dragapult` and `raging-bolt`.
The smoke deliberately uses a small envelope and therefore must report a
truthful cutoff/fallback rather than pretend to prove a competitive policy.

Then test the callable selected from the exact packaged artifact:

```bash
.venv/bin/python tests/manual_bundle_cg_smoke.py \
  --bundle build/submission.tar.gz
```

## Deliberate non-claims

- No competition SDK, native library, token, account identity, replay, trained
  weight or parent-project production agent is redistributed.
- No Kaggle submission is performed by verification.
- Generic minimax DP and deterministic ordering are active. General
  alpha-beta pruning is not labelled exact until a reproducible bound
  certificate exists; unsafe pruning would violate the Goal rather than
  complete it.
- A deck becomes release-ready only after its account imports real loss/win
  manifests and passes the appropriate Minor/Data or Major/Proof Gate.
