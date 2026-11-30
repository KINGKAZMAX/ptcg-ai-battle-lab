# Team framework runbook

## Two lanes

### Daily ladder/data lane

Each account has its own manifest and append-only streams under
`research/team-ladder/accounts/<account>/`. Candidate, bundle hash, quota,
submission, episode and replay records never share mutable state with another
account.

Use Minor/Data Gate for a daily candidate only when:

- its deck is legal;
- at least one newly relevant loss checkpoint changes and improves;
- representative wins have no observed regression;
- entry, reset and exact-tar smoke pass;
- runtime errors are zero;
- the account owner explicitly authorizes the exact hash.

Minor/Data success does not mean historical losses are recovered or the policy
is proved. It authorizes data collection only.

### Platform/proof lane

Major/Proof Gate adds the full frozen loss universe, terminal continuations,
paired-world completeness, complete win/draw/holdout guards and exact proof
labels. It may run for days and must not block a separately safe daily Minor
candidate.

## New deck

```bash
ptcg-team init --deck dragapult --dest work/dragapult
```

For a deck not yet registered:

1. copy one existing adapter file, not planner code;
2. enter the 60-card tuple, roles, prize classes, evolution lines and attacks;
3. add fixture JSON for energy legality, damage, prize transfer, weakness,
   retreat/promotion and opponent best response;
4. register the adapter in `registry.py`;
5. run all tests, including every other deck.

A request that genuinely needs core modification must be demonstrated by two
or more deck families before changing shared semantics.

## Build and verify

```bash
ptcg-team doctor --deck c385
ptcg-team package --deck c385 --framework-id candidate-v1 \
  --sdk-cg /official/sample_submission/cg \
  --out build/submission.tar.gz
```

Record the receipt's SHA256. Do not substitute a rebuilt tar after gate review.

## Account and quota

```bash
ptcg-team account-init --root research/team-ladder \
  --account account-a --owner alice --deck c385
ptcg-team limits --root research/team-ladder --account account-a
ptcg-team package-account --root research/team-ladder --account account-a \
  --framework-id account-a-c385-v1 \
  --sdk-cg /official/sample_submission/cg \
  --out build/account-a/submission.tar.gz
```

## Monitor and harvest

One-shot harvest is idempotent by episode ID:

```bash
ptcg-team harvest --root research/team-ladder \
  --account account-a --submission-id 12345678
```

For continued polling, run the one-shot command from a remote scheduler or a
named `tmux` loop. Do not make a laptop session a production dependency. Keep
the session name, exact command and log path in the account's operations note.

## Submit

The following command performs an external mutation and requires current owner
authorization:

```bash
ptcg-team submit \
  --root research/team-ladder --account account-a --owner alice \
  --bundle build/submission.tar.gz --expected-sha256 <sha256> \
  --gate-report build/minor-gate.json --message '<hypothesis>' \
  --confirm SUBMIT
```

The command rechecks owner, gate, SHA256, exact tar and quota before invoking
Kaggle. It does not infer authorization from an old submission or another
account.

## Failure handling

- `runtime_error`: preserve fallback and download both agent logs.
- any cutoff: label OPEN/PARTIAL; never exact.
- changed candidate population between paired worlds: reject the denominator.
- replay already present: do not rewrite; append a new manifest version if the
  frozen universe grows.
- score drop: diagnose earliest actor-public reversible pivot; do not add an
  episode or step exception.
