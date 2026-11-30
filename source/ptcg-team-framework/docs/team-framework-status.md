# Status audit

Audit date: 2026-08-02. Evidence is limited to this independent directory and
the locally injected official SDK; no parent-repository module is a runtime
dependency.

| Capability | State | Evidence | Remaining risk |
|---|---|---|---|
| PublicStateEncoder | implemented | hidden opponent hand/prize identity invariance test | card-schema additions require fixtures |
| PublicLedger | implemented | prize/deck/board/attack/retreat snapshot and reset | opponent attack licence is conservative unless publicly supplied |
| BeliefModel | implemented | fixed-count bounds, compatible profile worlds, deterministic pairing | built-in priors cover reference decks, not the full ladder meta |
| TerminalSemantics | implemented baseline | explicit engine WIN/LOSS/DRAW/unknown failure | effect-specific future engine result codes need new fixtures |
| SemanticActionEnumerator | implemented | ordered/unordered and exact-twin tests | SDK options without card IDs remain conservatively distinct |
| CG SimulatorGateway | implemented | native retained-search smoke reaches search and fails closed on cutoff | full competitive envelopes are not yet closed on all four decks |
| FutureStatePlanner | implemented core | MAX/MIN/chance, paired worlds, transposition, cutoff tests | no admissible alpha-beta pruning certificate yet |
| Four DeckAdapters | implemented reference | all 60-card validation and executable domain fixtures pass | not a claim of ladder-optimal card rules or policy |
| OptionalScorer boundary | contract implemented | scorer affects ordering only | no model is shipped or authorized |
| ReceiptStore | implemented | content-addressed append-only test | training export schema needs live replay volume |
| ReleaseGate | implemented | distinct Minor and Major tests | project-specific historical manifests must be imported by users |
| Per-account registry | implemented | isolated append-only stream test | credentials remain external by design |
| Packager | implemented | deterministic tar, no-`__file__`, last callable, reset, thin surface | official SDK must be supplied by user |
| Kaggle lifecycle | implemented command boundary | limits, harvest/replay, guarded submit API/CLI | no external submission is made by tests |
| Standalone install | passed | source archive extracted to a fresh directory; Python 3.12 built and installed the wheel, listed all decks, ran 31 tests, initialized a deck/account and built an exact tar | normal PEP 517 install needs its declared build dependency source |
| Four-deck native arena | bridge smoke passed | all four `manual_cg_smoke.py` runs entered retained search with `runtime_error=null` | 0.5s/depth-8 smoke intentionally cut off; competitive envelopes remain unproved |
| Open-source export | passed | deterministic privacy scan, content manifest, non-project rejection and export/extract/re-export identity tests | generated archive receipt remains external because an archive cannot contain its own final hash |

## Current truth

The shared framework is independently installable, runnable and its safety
contracts are test-backed. Platform delivery is structurally complete, but no
adapter should be called ladder-proved until its real account imports frozen
historical evidence and passes Major/Proof Gate. The four native smokes prove
bridge execution and failure closure, not ladder strength.

## Private boundary

Not included:

- official SDK/native libraries or card database;
- Kaggle access token or config;
- private account names, submissions, episodes or replays;
- parent-repository C385 production modules;
- trained neural weights.
