# Codex handoff

This directory is an independent MIT-licensed project. Do not import files,
private replay data, tokens or account state from its parent repository.

## Start here

1. Read `README.md`, `docs/team-framework-status.md`,
   `docs/architecture.md`, and `docs/team-framework-runbook.md`.
2. Run `ptcg-team decks` and ask the user which deck/account they own.
3. Run `ptcg-team doctor` and the complete portable test suite.
4. For a new integration, run `ptcg-team init --deck <slug> --dest <path>`.

## Immutable boundaries

- Actor-public information only. Opponent hand/prize/deck identities may be
  used only inside an opaque determinized simulator world, never by encoding,
  features, heuristic, scorer or receipts.
- Terminal engine results and forced-terminal proof outrank heuristics.
- Chance is worst-case for proof; all sibling actions share world IDs.
- Any incomplete action/world/response population or cutoff fails closed.
- The prize score prefix is opponent remaining minus self remaining.
- A new deck adds adapter, deck, fixtures and account manifest. It does not
  fork shared planner, terminal, belief, release or packager modules.
- Do not add episode IDs, opponent names or historical step exceptions.
- Do not call Kaggle submit without the named account owner's explicit current
  authorization and a passed gate bound to the exact bundle hash.

## Truthful maturity

The portable contracts and SDK bridge exist, but a particular deck is not
competitive merely because `doctor` or unit tests pass. Require actual-engine
fixtures, loss recovery, win anti-regression and exact-tar telemetry. Keep
Minor/Data and Major/Proof gate claims separate.

## Commands

```bash
PYTHONPATH=src:tests python -m unittest discover -s tests -v
ptcg-team doctor
ptcg-team package --deck <slug> --framework-id <id> \
  --sdk-cg /official/sample_submission/cg --out build/submission.tar.gz
```

Long arena, replay or monitoring jobs belong on a remote worker or in `tmux`;
record session name, command and log path.
