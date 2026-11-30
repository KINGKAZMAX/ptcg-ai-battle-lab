#!/usr/bin/env python3
"""Submission & Evaluation Director — single source of ship gates.

Policy (user lock 2026-07-31):
  - Iono ≥ 55%
  - Arch overall ≥ 83%
  - Crustle (min flg/majkel) ≥ 89%
  - dual overall strictly above rolling baseline (no regression ship)
  - hard CAP 5/UTC-day; never auto-ship Dra/Alak
  - local strengthen only when CAP full

Import this from aggressive_loop / auto_submit / quota_reset_ship_monitor /
continuous_focus_gates so thresholds never drift.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import statistics
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
METRICS = ROOT / "recordings" / "metrics"
DIST = ROOT / "dist"
BOARD_MD = ROOT.parent / "STATUS_BOARD.md"
BOARD_JSON = METRICS / "director_board.json"
BASELINE_PATH = METRICS / "ship_baseline.json"
REGRESS_LOG = METRICS / "regression_log.jsonl"
DECISION_LOG = METRICS / "director_decisions.jsonl"

# ─── Canonical ship floors (do not lower without director + user sign-off) ───
SHIP_ARCH_OVERALL = 83.0
SHIP_IONO = 55.0
SHIP_CRUSTLE_MIN = 89.0  # min(flg, majkel)
SHIP_DUAL_FLOOR = 90.0  # absolute floor; also must beat rolling baseline
SCOUT_MIN = 60.0  # iteration signal only, never ship
BLOCKED_SUBMIT_IDS = frozenset({"dragapult_ex_sample", "alakazam", "dragapult"})
PRIMARY_ID = "archaludon"
MAX_SUBMITS_UTC_DAY = 5
ACTIVE_ON_BOARD = 2
# Ship uses pooled/EWMA over last N focus cycles (single n=40 cycle is noise).
FOCUS_POOL_N = 8
# Instant-cycle collapse vs pool median → log only (not auto code-kill).
IONO_COLLAPSE_PP = 12.0
CRUSTLE_COLLAPSE_PP = 10.0
DUAL_COLLAPSE_PP = 8.0

# ─── Arch ship authority: pooled mean, never the best_gate.json max-latch ───
# dist/best_gate.json is written by aggressive_loop / archaludon_meta_train under
# `if wr >= prev` — it is a running MAXIMUM over noisy n=40-48 gates, so it is an
# upward-biased estimator and must never carry ship authority. Measured
# 2026-07-31: latch said 85.4 (PASS) while pooled meta n=250 said 76.66 ± 0.50
# (FAIL) — an 8.7pp false PASS on the only floor that was green.
POOLED_HISTORY = ROOT.parent / "fleet" / "state" / "pooled_history.jsonl"
ARCH_POOLED_SUITE = "meta"  # meta_fast is a different, much easier suite
ARCH_POOLED_MIN_GAMES = 200
ARCH_POOLED_MAX_AGE_H = 24.0
# ─── Second false-PASS pathway: the newest pooled row can be an EXPERIMENT ARM ───
# "newest qualifying pooled meta run" fixed the max-latch bias but left a hole: the
# fleet's A/B arms land in the same pooled_history.jsonl, so a lane's env-gated B arm
# silently becomes the arch ship number. Measured 2026-07-31T03:42Z: authority was
# `arch_r4_meta_B_grimtomato` (ARCH_*_GRIMTOMATO on, explicitly NOT promoted to
# default) — benign that time (78.6 vs base 78.48) but the mechanism is unbounded: a
# B arm that clears 83 would report PASS for a lever the packaged build does not
# contain. Ship authority now requires provable default config: Shard-Gate.ps1 records
# env_effective (every ARCH_*/PTCG_* the shards actually inherited, which also catches
# levers leaked from the shell rather than passed via -Env) and is_default_config.
# Rows without that provenance are rejected -> arch floor fails closed.
# Produce a compliant row with:  Shard-Gate.ps1 -ClearLeverEnv -Suite meta ...
ARCH_POOLED_REQUIRE_DEFAULT_CONFIG = True

# ─── Third false-PASS pathway: the newest single fleet is a LOTTERY, not a value ───
# FIFTH instance of the family, and the first that gets MORE dangerous as we succeed.
# "newest qualifying default-config pooled meta row" closed the max-latch and the
# experiment-arm holes but still compares a floor to ONE fleet's point estimate.
#
# Measured 2026-07-31, the 8 provably-default-config pooled `meta` fleets in
# pooled_history.jsonl (79.06 / 79.72 / 79.44 / 79.53 / 79.16 / 81.18 / 77.12 / 78.98):
#     pool mean                          79.274
#     BETWEEN-fleet sd (same build!)      1.1155
#     mean WITHIN-fleet reported stderr   0.7538   <- what the gate trusted
#     ratio                               1.48x
#     observed range                     77.12 .. 81.18 = 4.06pp on an UNCHANGED build
# Four of those fleets landed inside 31 minutes on the same default build and the
# authority walked 79.16 -> 81.18 -> 77.12 -> 78.98 purely on shard seeds.
#
# Formal proof that the reported stderr does not cover the real dispersion:
# dir_r7_archmeta_base 78.85 ± 0.23 (8 shards, n=400) and arch_r6_postedit_meta
# 81.18 ± 0.86 (5 shards, n=250) measured the SAME default build and are ci95
# DISJOINT ([78.40,79.30] vs [79.50,82.87]); diff 2.33pp vs 2*se_diff 1.78 would even
# have scored a phantom KEEP under the fleet's own A/B rule. A stderr built from
# within-fleet shard scatter is therefore an underestimate of authority uncertainty.
#
# Why this one bites later, not now. With between-fleet sd 1.1155 and ~8 meta fleets
# landing per day, P(some fleet reads >= the 83.0 floor) by true arch value:
#     true 79.3 -> 0.4%/day     true 81.0 -> 25.7%/day
#     true 80.5 -> 9.6%/day     true 81.5 -> 52.7%/day     true 82.0 -> 80.5%/day
# i.e. the closer the fleet gets to actually earning the floor, the more likely it is
# to be handed the floor by noise instead. Under the LCB below the same rows give
# 2.2%/day at true 81.5 and 7.7%/day at 82.0 — a ~24x reduction where it matters.
#
# Fix mirrors load_pooled_iono() exactly: require enough shards for the se to have
# real dof, and compare the one-sided 95% Student-t LOWER bound to the floor instead
# of the point estimate. SHIP_ARCH_OVERALL is UNCHANGED at 83.0; this is strictly a
# TIGHTENING (78.85 -> lcb 78.41 today, still FAIL, decision unchanged).
#
# RESIDUAL, and it was RE-MEASURED and is narrower than first written: the 1.48x
# understatement above came from 5-shard fleets. A pre-registered replication (two
# 8-shard fleets, same build, 15 min apart) gave 78.85 ± 0.23 vs 78.40 ± 0.38 — a
# 0.45pp gap against 2*se_diff 0.888, i.e. CONSISTENT. So at 8 shards the single-fleet
# stderr does cover reproducibility; the dispersion is shard-count driven, not
# irreducible. The remaining single-fleet optimism is handled by the cross-fleet
# fingerprint pool below, which puts between-fleet scatter into the sd by construction.
ARCH_POOLED_MIN_SHARDS = 4
ARCH_POOLED_USE_LCB = True  # compare mean - t95(df)*se to the floor, not mean

# ─── cross-fleet pooling by build fingerprint (closes the residual above) ───
# Shard-Gate.ps1 now stamps every pooled row with
#     build_fp  = sha256 of kaggle_pokemon\agent\**  (.py/.csv/.json/.npz)  = the brain
#     instr_fp  = sha256 of eval\*.py + the gate script itself              = the ruler
#     build_stable = the two fingerprints taken before and after the fleet agree
# so fleets that provably measured the SAME brain with the SAME instrument can be
# pooled at the SHARD level. That is the estimator round 7 said it wanted and could
# not have: the sd of the pooled shard values contains between-fleet scatter by
# construction, so the LCB stops being built from one fleet's own optimism.
#
# Two safeguards stop this from becoming precision laundering:
#  1. build_fp, instr_fp, fp_scope_v must match exactly, build_stable must be True,
#     and games_per_shard must be equal. Any row missing a fingerprint (i.e. every
#     row written before 2026-07-31T13:45Z) is unpoolable and the function behaves
#     exactly as it did before — fail-safe, never fail-open.
#  2. HETEROGENEITY CHECK. Pooling shard values assumes there is no fleet-level
#     random effect. That is a testable claim, so test it: one-way ANOVA across the
#     contributing fleets. If F exceeds the alpha=0.05 critical value (the df2=inf
#     column, i.e. the SENSITIVE end of the table) the fleets disagree by more than
#     their own shards do, the no-fleet-effect assumption is false, and we fall back
#     to the newest single fleet. Heterogeneity therefore COSTS precision and can
#     never buy it, which is the only direction that is safe with an armed
#     auto-submitter downstream.
ARCH_POOL_ACROSS_FLEETS = True
FP_SCOPE_V = 3  # bump in lockstep with FLEET_FP_SCOPE_V in fleet\Fleet-Common.ps1

# ─── SIXTH gate-estimator defect: the authority could describe a build that is
#     no longer on disk (round 10, 2026-07-31T18:4xZ) ───────────────────────────
# The five earlier defects were all "this statistic cannot support this claim".
# This one is different and worse: the statistic was fine, it just wasn't about the
# artifact we would package. `build_fp` was recorded on every row and used to decide
# which rows may be POOLED WITH EACH OTHER — but nothing ever compared it to the
# brain currently in kaggle_pokemon\agent\. The only staleness control was
# ARCH_POOLED_MAX_AGE_H = 24h, and lanes edit the brain many times an hour.
#
# Caught live, not hypothetically: at 18:23Z the arch ship authority was
# `dir_r9_archmeta_B+dir_r9_archmeta_C` on build ddc5ccb8a87eb24d, while the brain on
# disk was ccdba9ca4c662b8a — archaludon_agent.py had been edited at 13:57Z, twelve
# minutes AFTER that fleet finished. The gate was quoting a floor for a brain that
# does not exist any more, and would have gone on quoting it for another ~19h.
#
# Why this is the dangerous direction: an edit that REGRESSES arch leaves the
# pre-edit (higher) number standing as authority until someone happens to re-run a
# meta fleet, and confirmed_ship_monitor polls the gate every 180s with a live submit
# path. A CAP slot spent on an unmeasured brain also evicts a matured ref and restarts
# it at 600. The reverse error (an improving edit reads as the old lower number) only
# costs us a delay, which is why the fix is a hard filter and not a warning.
#
# Fix: recompute the live build fingerprint here, in Python, byte-identically to
# Get-FleetFileSetHash in fleet\Fleet-Common.ps1, and reject any row whose build_fp
# is not that value. Rows with no build_fp at all (everything written before
# 2026-07-31T13:45Z) cannot prove what they measured and are rejected too.
# SHIP_ARCH_OVERALL is UNCHANGED at 83.0 — this only changes WHICH rows may speak.
#
# Fail-SAFE, not fail-open: if the live fingerprint cannot be computed (missing
# agent dir, unreadable file) the filter is skipped and behaviour is exactly what it
# was before this block existed, with `arch_fp_live` = None visible on the board.
# The Python and PowerShell implementations must agree exactly; verify any time with
#     python scripts\director_gate.py --print-build-fp
#     powershell -c ". fleet\Fleet-Common.ps1; Get-FleetBuildFingerprint"
# (verified equal = ccdba9ca4c662b8a at 2026-07-31T18:40Z). A silent divergence
# fails CLOSED — every row would mismatch and the arch floor would go to None —
# so it can only cost a ship, never buy one.
ARCH_POOLED_REQUIRE_CURRENT_BUILD = True

# r13: the NINTH defect's fix (see the POOLED_GATE_SCRIPT block) reached iono, crustle
# and dual in r12 but deliberately skipped this chain so the attribution stayed clean.
# Closing it now makes all four filter chains identical. Two predicates:
#   * the row must have measured the WHOLE `meta` suite -- `-Suite meta -Extra
#     @('--opponents','meta_kangaskhan_james')` records suite='meta' but its OVERALL is
#     one matchup, and arch's floor is the suite OVERALL. `_row_extra_lever_tokens`
#     deliberately ignores `--opponents` (it is the selector, not a lever), so only
#     `_row_targets_full_suite` can catch this one -- exactly the hole dual already
#     had closed. A narrowed meta row scores whatever that matchup scores; pick a good
#     matchup and you buy an arch green with no brain change at all.
#   * the row must come from the canonical gate script and carry no other CLI flag.
# Flip to False to reproduce pre-r13 behaviour on identical data (used by the selftest
# to prove this is a FILTER, not an outage). No threshold moves: SHIP_ARCH_OVERALL 83.0.
ARCH_POOLED_REQUIRE_CANONICAL_INSTRUMENT = True

AGENT_DIR = ROOT / "agent"
ARCH_DECK_PATH = ROOT / "agent_decks" / "archaludon_ex_cinderace.csv"
TOMATO_AGENT_PATH = ROOT / "extracted_agents" / "sample_archaludon_75wr" / "main.py"
IONO_RERANK_PATH = ROOT / "artifacts" / "iono_rerank_v1.npz"
FIELD_REGISTRY_PATH = ROOT / "field" / "registry.json"
FLOOR_INSTRUMENT_SUITES = frozenset(
    # Ship-authority suites only. Scouting suites such as top6 refresh as intel
    # tracks the live leaderboard; they must not invalidate unrelated floor rows.
    {"meta", "dual"}
)
_FP_EXTENSIONS = (".py", ".csv", ".json", ".npz", ".yaml", ".yml")


def build_fingerprint(paths: tuple[Path, ...], extensions: tuple[str, ...]) -> str | None:
    """sha256 over "<relpath> <SHA256-UPPER>\\n" lines, first 16 hex chars.

    Mirrors Get-FleetFileSetHash: recurse, drop __pycache__, keep the extension
    whitelist, sort by full path, paths relative to kaggle_pokemon with forward
    slashes, LF joins, UTF-8 without BOM. Returns None on any error so the caller
    can degrade to the pre-fingerprint behaviour instead of crashing a ship gate.
    """
    try:
        files: list[Path] = []
        for root in paths:
            if root.is_dir():
                files.extend(p for p in root.rglob("*") if p.is_file())
            elif root.is_file():
                files.append(root)
        files = [
            p
            for p in files
            if "__pycache__" not in str(p) and p.suffix.lower() in extensions
        ]
        # PowerShell's `Sort-Object -Property FullName` is culture-aware while this
        # is ordinal; they agree for the current file set (fingerprints match) and a
        # future disagreement fails closed, which is the safe direction.
        files = sorted(set(files), key=lambda p: str(p))
        if not files:
            return "nofiles"
        blob = "".join(
            "%s %s\n"
            % (
                str(p)[len(str(ROOT)) :].lstrip("\\/").replace("\\", "/"),
                hashlib.sha256(p.read_bytes()).hexdigest().upper(),
            )
            for p in files
        )
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]
    except OSError:
        return None


def live_build_fp() -> str | None:
    """Fingerprint of the brain currently on disk, or None when uncomputable."""
    fp = build_fingerprint(
        (AGENT_DIR, ARCH_DECK_PATH, TOMATO_AGENT_PATH, IONO_RERANK_PATH),
        _FP_EXTENSIONS,
    )
    return None if fp in (None, "nofiles", "error") else fp


# ─── pooled feed reader (round 16, defect 13: the PHANTOM FLOOR BLACKOUT) ────
# Shard-Gate.ps1:171 appends every pooled row with `Add-Content`, which on Windows
# holds an exclusive share on the file. director_gate read that file with a bare
# `Path.read_text()` in THREE independent places, each swallowing OSError into
# `return None` — so a fleet landing its row while the gate read made a floor go
# dark and report "no pooled run within 24h": the gate said the evidence did not
# exist when it merely could not open the file.
#
# Measured, not inferred. Under 6 concurrent Add-Content writers on a 358-row copy
# of the feed, 2873/3000 reads (95.77%) raise PermissionError errno=13
# (`fleet\tmp\dir_r16_feed_io_repro.ps1`). Observed live at 2026-08-01T14:42:02Z:
# ALL FOUR floors None with EMPTY `rejected` lists while six fleets were landing
# rows — then all four alive at 14:46:20Z with no new arch/crustle/dual evidence
# whatsoever. It fails closed for shipping, so it never cost a bad submit; it costs
# GAMES, because a lane that reads a dark floor re-runs fleets to re-light it.
#
# Two properties, both required:
#   1. retry — a sharing violation is transient by construction, so back off and
#      re-open rather than publishing a floor outage.
#   2. one read per snapshot — the four floors must describe the SAME bytes. Three
#      separate reads are three separate chances to fail and to disagree.
# Cache key is (path, mtime_ns, size), NOT a wall-clock TTL: a selftest that swaps
# POOLED_HISTORY for a temp file must never be served another file's bytes.
#
# Still fails closed, but LOUDLY: a read that never succeeds sets _LAST_FEED_ERROR,
# which load_ship_snapshot stamps into every *_source string, so an IO fault can no
# longer be mistaken for stale evidence.
FEED_READ_ATTEMPTS = 40  # x backoff => ~2s budget; retry alone measured NOT sufficient
FEED_READ_BACKOFF_S = 0.05
# Retrying is necessary but not sufficient: a writer that re-takes the handle faster
# than we can re-open starves us for as long as it runs (selftest [3] fails with retry
# alone). So keep the last text we DID read and serve it rather than black out. This is
# safe because it can only ever return bytes that genuinely existed, and every filter
# that matters is re-evaluated against LIVE state anyway — `live_build_fp()` is
# recomputed on each call, so a stale copy cannot keep a floor lit across a brain edit,
# and the age filter still applies. The cost is at worst missing the newest row, which
# is strictly more conservative than inventing a blackout.
FEED_LAST_GOOD_MAX_AGE_S = 300.0

_LAST_FEED_ERROR: str | None = None
_FEED_CACHE: dict[str, Any] = {"key": None, "text": None}
_FEED_LAST_GOOD: dict[str, Any] = {"text": None, "at": None, "path": None}


def feed_error() -> str | None:
    """Why the last pooled-feed read failed or degraded, or None when it was clean."""
    return _LAST_FEED_ERROR


def reset_feed_cache(*, drop_last_good: bool = False) -> None:
    """Drop the cached feed read (selftests, and the top of every snapshot)."""
    _FEED_CACHE["key"] = None
    _FEED_CACHE["text"] = None
    if drop_last_good:
        _FEED_LAST_GOOD["text"] = None
        _FEED_LAST_GOOD["at"] = None
        _FEED_LAST_GOOD["path"] = None


def read_pooled_feed(*, attempts: int | None = None) -> str | None:
    """The pooled feed's text, retrying past Add-Content sharing violations.

    Returns None only when the file is absent, or unreadable with no usable last-good
    copy; `feed_error()` then says which. Never raises.
    """
    global _LAST_FEED_ERROR
    # resolved at CALL time, not bound as a default, so the constant is tunable
    attempts = FEED_READ_ATTEMPTS if attempts is None else attempts
    try:
        st = POOLED_HISTORY.stat()  # stat does not open the file -> cannot collide
        key = (str(POOLED_HISTORY), st.st_mtime_ns, st.st_size)
    except OSError:
        reset_feed_cache()
        _LAST_FEED_ERROR = "pooled_history.jsonl is not present (%s)" % POOLED_HISTORY
        return None
    if _FEED_CACHE["key"] == key and _FEED_CACHE["text"] is not None:
        _LAST_FEED_ERROR = None
        return str(_FEED_CACHE["text"])
    last: OSError | None = None
    for _ in range(max(1, int(attempts))):
        try:
            text = POOLED_HISTORY.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            last = exc
            # jittered so N concurrent readers do not re-collide in lockstep
            time.sleep(FEED_READ_BACKOFF_S * (0.5 + random.random()))
            continue
        _FEED_CACHE["key"] = key
        _FEED_CACHE["text"] = text
        _FEED_LAST_GOOD["text"] = text
        _FEED_LAST_GOOD["at"] = time.monotonic()
        _FEED_LAST_GOOD["path"] = str(POOLED_HISTORY)
        _LAST_FEED_ERROR = None
        return text
    reset_feed_cache()
    why = "unreadable after %d attempts: %s: %s" % (
        attempts,
        type(last).__name__ if last is not None else "OSError",
        last,
    )
    good_at = _FEED_LAST_GOOD.get("at")
    if (
        _FEED_LAST_GOOD.get("text") is not None
        and _FEED_LAST_GOOD.get("path") == str(POOLED_HISTORY)
        and isinstance(good_at, float)
        and (time.monotonic() - good_at) <= FEED_LAST_GOOD_MAX_AGE_S
    ):
        age = time.monotonic() - good_at
        _LAST_FEED_ERROR = (
            "pooled feed %s — DEGRADED: served a %.1fs-old copy (floors are real "
            "evidence, possibly missing the newest row)" % (why, age)
        )
        return str(_FEED_LAST_GOOD["text"])
    _LAST_FEED_ERROR = "pooled feed %s" % why
    return None


# F(k-1, inf) at alpha=0.05, keyed by numerator dof; df2=inf is the smallest
# critical value in each row, so using it detects heterogeneity most readily.
_F95_DF2_INF = {1: 3.84, 2: 3.00, 3: 2.60, 4: 2.37, 5: 2.21, 6: 2.10, 7: 2.01}


def f95_df2_inf(dof_num: int) -> float:
    if dof_num < 1:
        return _F95_DF2_INF[1]
    return _F95_DF2_INF.get(dof_num, 1.94)  # dof_num>=8 -> ~1.94 and falling


def _fleet_fp_key(row: dict[str, Any]) -> tuple[str, str, int] | None:
    """Poolability identity of a row, or None when the row cannot be pooled at all."""
    fp = row.get("build_fp")
    instr = row.get("instr_fp")
    for v in (fp, instr):
        if not isinstance(v, str) or v in ("", "error", "nofiles"):
            return None
    if row.get("build_stable") is not True:
        return None
    try:
        if int(row.get("fp_scope_v") or 0) != FP_SCOPE_V:
            return None
        gps = int(row.get("games_per_shard") or 0)
    except (TypeError, ValueError):
        return None
    if gps <= 0:
        return None
    return (str(fp), str(instr), gps)


def _row_shard_values(row: dict[str, Any]) -> list[float] | None:
    """The row's per-shard win rates, only when they provably match its own header."""
    vals = row.get("values")
    if not isinstance(vals, list) or len(vals) < 2:
        return None
    out = [float(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if len(out) != len(vals):
        return None
    if len(out) != int(row.get("parsed") or row.get("shards") or 0):
        return None
    return out


def anova_f(groups: list[list[float]]) -> float | None:
    """One-way ANOVA F statistic over per-fleet shard values (None when undefined)."""
    k = len(groups)
    n = sum(len(g) for g in groups)
    if k < 2 or n - k < 1:
        return None
    means = [sum(g) / len(g) for g in groups]
    grand = sum(sum(g) for g in groups) / n
    ss_b = sum(len(g) * (m - grand) ** 2 for g, m in zip(groups, means))
    ss_w = sum((x - m) ** 2 for g, m in zip(groups, means) for x in g)
    if ss_w <= 0:
        return None
    return (ss_b / (k - 1)) / (ss_w / (n - k))


def _fp_pool_stats(
    qualifying: list[tuple[datetime, dict[str, Any]]],
    anchor: dict[str, Any],
    *,
    use_lcb: bool,
) -> dict[str, Any] | None:
    """Shard-level pool over every qualifying fleet with the anchor's poolability key.

    Extracted verbatim from load_pooled_arch_overall (round 10) in round 14 so
    crustle_min and dual share ONE implementation with arch rather than acquiring a
    second copy that drifts. Three outcomes, and only one of them is a number:

      * None -- the anchor cannot be pooled (missing/unstable fingerprints, no shard
        array, or fewer than POOLED_FLOOR_MIN_FLEETS fleets at its games/shard). The
        caller keeps its single-fleet behaviour, i.e. FAIL-SAFE: pooling can never
        black out a floor.
      * {"heterogeneous": True, ...} -- enough fleets but the one-way ANOVA rejects the
        no-fleet-effect assumption that shard-level pooling rests on. The caller must
        fall back to the newest single fleet, so disagreement between fleets always
        COSTS precision and can never launder it.
      * the pooled stats -- mean/se over the flattened shard values, whose sd contains
        between-fleet scatter by construction, plus the t95 lower bound at the pooled
        dof and full provenance (which fleets, which brain, which ruler, F vs Fcrit).
        Round 15: the reported bound is the MINIMUM of that flat-pool bound and the
        cluster (between-fleet) bound -- see POOLED_FLOOR_CLUSTER_LCB below.
    """
    key = _fleet_fp_key(anchor)
    if key is None or _row_shard_values(anchor) is None:
        return None
    groups: list[list[float]] = []
    labels: list[str] = []
    n_games = 0
    for _ts, r in qualifying:
        if _fleet_fp_key(r) != key:
            continue
        vals = _row_shard_values(r)
        if vals is None:
            continue
        groups.append(vals)
        labels.append(str(r.get("label")))
        n_games += int(r.get("total_games_approx") or 0)
    if len(groups) < POOLED_FLOOR_MIN_FLEETS:
        return None
    fstat = anova_f(groups)
    fcrit = f95_df2_inf(len(groups) - 1)
    if fstat is not None and fstat > fcrit:
        return {
            "heterogeneous": True,
            "pool_fleets": len(groups),
            "pool_labels": labels,
            "anova_f": round(fstat, 3),
            "anova_f_raw": fstat,
            "anova_f_crit": fcrit,
        }
    flat = [x for g in groups for x in g]
    n = len(flat)
    mean = sum(flat) / n
    var = sum((x - mean) ** 2 for x in flat) / (n - 1)
    se = (var / n) ** 0.5
    tcrit = t95_one_sided(n - 1)
    lcb_flat = round(mean - tcrit * se, 4)

    # Round 15, defect 12: the flat pool's se is only the se of the grand mean when
    # sigma^2_between is exactly 0. The ANOVA above is a TEST, not a BOUND -- "F did
    # not exceed Fcrit" fails to reject, it does not establish equality, and at small
    # k it has very little power to. So also compute the bound that is valid whether
    # or not a fleet effect exists (analyse at the level the fleets vary: each fleet
    # mean is one observation, t at k-1 dof) and report whichever is LOWER.
    k = len(groups)
    fleet_means = [sum(g) / len(g) for g in groups]
    gmean = sum(fleet_means) / k
    var_b = sum((m - gmean) ** 2 for m in fleet_means) / (k - 1)
    se_b = (var_b / k) ** 0.5
    t_b = t95_one_sided(k - 1)
    lcb_cluster = round(gmean - t_b * se_b, 4)
    lcb = min(lcb_flat, lcb_cluster) if POOLED_FLOOR_CLUSTER_LCB else lcb_flat
    binding = "cluster" if (POOLED_FLOOR_CLUSTER_LCB and lcb_cluster < lcb_flat) else "flat"

    return {
        "mean": round(mean, 4),
        "stderr": round(se, 4),
        "shards": n,
        "t95": tcrit,
        "lcb95": lcb,
        "lcb95_flat": lcb_flat,
        "lcb95_cluster": lcb_cluster,
        "lcb95_binding": binding,
        "cluster_mean": round(gmean, 4),
        "cluster_stderr": round(se_b, 4),
        "cluster_t95": t_b,
        "floor_value": lcb if use_lcb else round(mean, 4),
        "estimator": "fppool_lcb95_t" if use_lcb else "fppool_mean",
        "n": n_games,
        "label": "+".join(labels),
        "role": anchor.get("role"),
        "ts": anchor.get("ts"),
        "config": "default",
        "build_fp": key[0],
        "instr_fp": key[1],
        "games_per_shard": key[2],
        "pool_fleets": len(groups),
        "pool_labels": labels,
        "anova_f": None if fstat is None else round(fstat, 3),
        "anova_f_crit": fcrit,
        "pool_note": " [fp-pool %d fleets, F=%s<=%.2f, lcb=%s (flat %.3f / cluster %.3f)]"
        % (
            len(groups),
            "n/a" if fstat is None else "%.2f" % fstat,
            fcrit,
            binding,
            lcb_flat,
            lcb_cluster,
        ),
    }

# ─── Iono ship authority: pooled multi-shard LCB, not the n=320 focus pool ───
# FOURTH instance of "a floor reads a statistic it cannot support" (after best_gate
# running-max, crustle Jensen, ship_baseline running-max) and the first one that
# *opens* the gate instead of closing it.
#
# The iono floor used to read load_focus_pooled(): mean of the last 8 focus cycles,
# each `gate_archaludon.py --games 40 --opponents real_iono`, i.e. ONE n=320 sample
# with se ≈ 2.8pp. Measured over focus_history.jsonl, cycles ts>=2026-07-31T04:00Z
# (n=730 cycles / 723 rolling pool-of-8 means):
#     per-cycle mean 51.11  sd 7.96
#     pool-of-8 mean 51.13  sd 2.71   min 40.31  max 60.31
#     fraction of pool-of-8 means reaching the 55.0 floor: 55/723 = 7.61%
# So a build whose true iono is ~51pp reads PASS on 7.6% of ticks, and
# confirmed_ship_monitor polls every 180s. Round 4 read 54.6875 (+1.31 sd) and
# concluded "iono is only 0.31pp from the floor"; the very next reading was 48.75
# (-0.88 sd). Both are noise around ~51. Independent pooled evidence on the default
# build agrees: dir_r5_iono_pooled_A 51.77 ± 1.25 (n=1800, -ClearLeverEnv,
# ci95 upper 54.22 < 55) and the iono lane's own control 50.24 ± 0.40 (n=9600).
#
# Fix mirrors the arch fix exactly: newest qualifying pooled row (never the max),
# provable default config, fail closed when absent. Additionally the comparison uses
# the 95% LOWER bound mean-1.96*se, so the gate requires evidence that the true value
# clears 55 rather than a point estimate that merely landed above it. SHIP_IONO is
# unchanged at 55.0; this is strictly a TIGHTENING (removes a 7.6%/tick false green).
#
# One more trap, found while verifying the fix above: Shard-Gate's `stderr` is
# sd(shard means)/sqrt(shards), so with 2 shards it has ONE degree of freedom and a
# lucky pair of close shards yields a tiny se — i.e. a LOOSER lower bound than an
# honest 6-shard run. Observed immediately: gputrain_r5_base_default (2 shards, n=1800)
# reported se 0.40 -> lcb 50.82, while dir_r5_iono_authority (6 shards, n=3000) reported
# se 1.42 -> lcb 47.49 on the same build. A "conservative" bound that rewards measuring
# less is not conservative. So: require >= IONO_POOLED_MIN_SHARDS shards, and use the
# one-sided 95% Student-t critical value for (shards-1) dof instead of a flat 1.96.
IONO_POOLED_OPPONENT = "real_iono"
IONO_POOLED_SUITE = "iono"  # accepted alternative provenance if such a suite is added
IONO_POOLED_MIN_GAMES = 1200
IONO_POOLED_MIN_SHARDS = 4
IONO_POOLED_MAX_AGE_H = 24.0
IONO_POOLED_USE_LCB = True  # compare mean - t95(df)*se to the floor, not mean
# Seventh estimator defect, and it is the round-10 arch defect surviving in the other
# red door: age was the ONLY staleness control here, so an iono row measured before an
# `agent\**` edit kept gating a brain that no longer existed for up to 24h. The arch fix
# made this MORE likely, not less: an arch `meta` fleet is 8x50=400 games (~7 min) while
# the iono authority is 8x1500=12,000, so the cheap way to un-blackout the ship path is
# to re-run arch only -- which leaves arch current and iono quoting the old brain.
# Same remedy, same direction of failure (floor -> None -> fail closed).  director r11
IONO_POOLED_REQUIRE_CURRENT_BUILD = True

# ─── Crustle_min / dual authority: the last two unlocked estimators ──────────
# EIGHTH estimator defect, and the two GREEN doors were the ones carrying it. Until
# now `crustle_min` and `dual_overall` were whatever `load_focus_pooled()` last saw:
# the rolling pool of FOCUS_POOL_N=8 cycles written by continuous_focus_gates.py.
# That source fails provenance four separate ways at once, which is why both doors
# are being closed in one scheduled re-pin event rather than one at a time:
#
#   (1) NON-DEFAULT CONFIG. continuous_focus_gates.py:60 sets
#       env["ARCH_IONO_LEVER"] = "tomato" on EVERY gate call it makes -- the crustle
#       and dual cycles included. Every other floor in this file refuses a row it
#       cannot prove ran default (_is_default_config_row); these two accepted a row
#       that provably did not.
#   (2) NO BUILD STAMP. Focus rows carry no `build_fp` at all, so the round-10/11
#       current-build check could not even be applied. Post-fix the amended standing
#       rule (a floor must name the fingerprint of the artifact it measured) holds
#       for all four floors, not two.
#   (3) POINT ESTIMATE, NOT A BOUND. 8 cycles x 40 games = n=320 per door compared
#       raw to the floor, while arch and iono compare a one-sided 95% Student-t
#       lower bound. Same asymmetry as everywhere else: a false green spends a CAP
#       slot AND evicts a matured ref back to 600.
#   (4) MIN-OF-MEANS. `crustle_min` was min(mean_flg, mean_majkel). The snapshot
#       carries both readings and they disagree materially -- 96.25 vs
#       mean-of-cycle-mins 94.99 at 23:37Z -- and the gate used the higher one.
#
# Estimator, stated explicitly as the standing rule requires: crustle_min is
# min over opponents of that opponent's own one-sided 95% t lower bound. By union
# bound that is a >=90% simultaneous lower bound on min(mu_flg, mu_majkel) -- MORE
# conservative than 95%, i.e. it errs toward HOLD, which is the direction we want.
# BOTH opponents must have a qualifying row or the floor is None: a min taken over
# a subset of the opponents overstates the min over all of them.
# dual is the ordinary pooled LCB of the whole 5-opponent `dual` suite OVERALL.
#
# SHIP_CRUSTLE_MIN (89.0) and SHIP_DUAL_FLOOR (90.0) are UNCHANGED. This only
# changes which rows may speak for them. Both fail CLOSED (floor -> None ->
# evaluate_ship counts it as a reason) exactly like arch and iono, so the standing
# rule now applies to all four doors: after any edit under `agent\**` every floor
# reads None until a fleet runs on the new build.  director r12
CRUSTLE_POOLED_OPPONENTS = ("meta_crustle_flg", "meta_crustle_majkel")
CRUSTLE_POOLED_MIN_GAMES = 800
CRUSTLE_POOLED_MIN_SHARDS = 4
CRUSTLE_POOLED_MAX_AGE_H = 24.0
CRUSTLE_POOLED_USE_LCB = True
CRUSTLE_POOLED_REQUIRE_CURRENT_BUILD = True

DUAL_POOLED_SUITE = "dual"
# NB Shard-Gate writes total_games_approx = games-per-OPPONENT x shards, not real
# total games, so on a 5-opponent suite 400 here means >=2000 games actually played
# (and the crustle bars below, being single-opponent, are literal). Same convention
# as ARCH_POOLED_MIN_GAMES=200 on the 10-opponent `meta` suite. Caught by measuring:
# an 8x60 dual fleet is 2400 real games but records 480.
DUAL_POOLED_MIN_GAMES = 400
DUAL_POOLED_MIN_SHARDS = 4
DUAL_POOLED_MAX_AGE_H = 24.0
DUAL_POOLED_USE_LCB = True
DUAL_POOLED_REQUIRE_CURRENT_BUILD = True

# ─── ELEVENTH defect: crustle_min and dual authorised from ONE fleet's own se, and
#     on their suite shape that se is measurably too small (round 14, 2026-08-01) ───
# Round 7 established "8 shards is enough for the reported stderr to cover
# reproducibility" — and it did, on `-Suite meta` at 50 games/shard. Round 13
# falsified the extrapolation on the shape these two doors actually use. Two
# IDENTICAL-config 8-shard fleets, same build 40ffa7833fae48b9, same window, same
# instrument, `-Suite dual --opponents meta_crustle_majkel` at 300 games/shard:
#
#     dir_r13_kcost_B1_off  95.59 +- 0.28      dir_r13_kcost_B2_off  96.59 +- 0.33
#     diff 1.00  vs  2 x se_diff 0.866   ->   ci95 DISJOINT
#
# Two runs of the same thing would have scored a phantom KEEP under the fleet's own
# rule, and the A arm scattered the same way (96.29 vs 95.81). So on this suite shape
# a single fleet's `sd(shard means)/sqrt(shards)` is an under-estimate of the sd of
# the quantity the floor is asking about, and `mean - t95*se` from one fleet is an
# over-estimate of the lower bound. That is defect 5 (the arch per-fleet lottery)
# and defect 8, in the last two doors still carrying it.
#
# Fix: the same estimator arch has had since round 10 — pool at the SHARD level over
# every qualifying fleet that provably measured the same brain with the same
# instrument at the same games/shard, and gate the pool on a one-way ANOVA across
# fleets so a fleet-level random effect can only COST precision, never buy it.
# `_fp_pool_stats` is now one shared implementation for all three doors instead of
# arch's copy plus a second copy that drifts.
#
# SHIP_CRUSTLE_MIN (89.0) and SHIP_DUAL_FLOOR (90.0) are UNCHANGED. Direction of the
# change is a TIGHTENING wherever it engages: pooled sd contains between-fleet
# scatter by construction, so the LCB falls toward the truth (the larger dof only
# partly offsets it). Fail-SAFE in every other case — an anchor with no shard array,
# unstable fingerprints, a lone fleet at its games/shard, or heterogeneous fleets all
# fall back to exactly the pre-r14 single-fleet number. Flip to False to reproduce
# pre-r14 behaviour on identical data (the selftest uses that to prove this is a
# filter, not an outage).
POOLED_FLOOR_ACROSS_FLEETS = True

# ─── Round 15, TWELFTH defect: the ANOVA is a TEST, and we used it as a BOUND ───
#
# r14 shipped the cross-fleet pool gated on a one-way ANOVA. That stops the worst case
# (fleets that visibly disagree can no longer launder their disagreement into a tighter
# bound). It does NOT make the resulting number a valid lower bound, and the difference
# is the whole of this defect:
#
#   * The flat pool reports se = sd(all shards)/sqrt(N). That is the se of the grand
#     mean ONLY when sigma^2_between = 0. When a fleet effect exists, the se of the
#     grand mean is ~sqrt(sigma^2_between/k), while sd_total/sqrt(k*m) understates it
#     by up to sqrt(m) -- 2.8x at m=8 shards.
#   * "F <= Fcrit" is a failure to reject, not a proof of equality. At k=2 the test has
#     a 5% false-positive rate and almost no power, which is exactly how round 13 read
#     one alpha event (F=5.41) as a property of a suite -- see the round-14 retraction.
#     Passing a low-power test is not evidence that the assumption holds.
#
# Two changes, both strictly one-directional:
#
#  1. POOLED_FLOOR_MIN_FLEETS = 3. Below 3 clusters you cannot estimate between-fleet
#     variance at all (k=2 gives it 1 dof, and two fleets that happen to agree closely
#     produce a near-zero sd and therefore a bound TIGHTER than either fleet alone --
#     an anti-conservative landmine with no way to detect it). So k<3 falls back to the
#     newest single fleet's own within-fleet bound: the well-understood pre-r14
#     estimator, chosen by recency, never by size.
#     This also closes the r14 anchor wart for free: a lone replication at a different
#     games/shard no longer moves the anchor into a 2-fleet cell.
#
#  2. POOLED_FLOOR_CLUSTER_LCB = True. At k>=3, also compute the bound that is valid
#     whether or not a fleet effect exists -- treat each fleet mean as one observation,
#     t at k-1 dof -- and report min(flat, cluster).
#
# Why min() is safe here and running-max never was: these are two lower bounds on the
# same quantity, and taking the smaller can only LOWER a floor value, never raise it.
# The three estimator defects this fleet has already paid for (best_gate, crustle
# Jensen, ship_baseline) were all running-MAX over a noisy statistic, i.e. selection in
# the direction that opens the gate. A running-min on a one-sided lower bound is
# selection in the direction that closes it, so it cannot manufacture a green.
# The min() also caps case 2's own failure mode: three fleets agreeing closely by luck
# give a near-zero cluster se, and the flat bound then binds instead.
#
# SHIP_ARCH_OVERALL / SHIP_IONO / SHIP_CRUSTLE_MIN / SHIP_DUAL_FLOOR are UNCHANGED at
# 83.0 / 55.0 / 89.0 / 90.0. Set either flag back to its pre-r15 value
# (MIN_FLEETS=2, CLUSTER_LCB=False) to reproduce r14 behaviour on identical data;
# director_r15_cluster_lcb_selftest.py uses exactly that to prove direction.
POOLED_FLOOR_MIN_FLEETS = 3
POOLED_FLOOR_CLUSTER_LCB = True

# one-sided 95% t critical values by dof; dof>=30 -> normal 1.96 is close enough
_T95_ONE_SIDED = {
    1: 6.314, 2: 2.920, 3: 2.353, 4: 2.132, 5: 2.015, 6: 1.943, 7: 1.895,
    8: 1.860, 9: 1.833, 10: 1.812, 12: 1.782, 15: 1.753, 20: 1.725, 30: 1.697,
}


def t95_one_sided(dof: int) -> float:
    if dof < 1:
        return _T95_ONE_SIDED[1]
    for k in sorted(_T95_ONE_SIDED):
        if dof <= k:
            return _T95_ONE_SIDED[k]
    return 1.645


@dataclass
class GateSnapshot:
    ts_utc: str
    arch_overall: float | None = None
    iono: float | None = None
    crustle_flg: float | None = None
    crustle_majkel: float | None = None
    crustle_min: float | None = None
    dual_overall: float | None = None
    source: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    def crustle_floor_value(self) -> float | None:
        if self.crustle_min is not None:
            return self.crustle_min
        vals = [v for v in (self.crustle_flg, self.crustle_majkel) if v is not None]
        return min(vals) if vals else None


@dataclass
class ShipVerdict:
    ship: bool
    reasons: list[str]
    thresholds: dict[str, float]
    snapshot: dict[str, Any]
    dual_baseline: float | None
    decision: str  # SHIP | HOLD | REGRESS | CAP_FULL | BLOCKED


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_day() -> str:
    return utc_now().date().isoformat()


def seconds_to_utc_dayroll() -> float:
    now = utc_now()
    nxt = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    # if already past midnight calc next
    if nxt <= now:
        nxt = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    return max(0.0, (nxt - now).total_seconds())


def dayroll_eta_str() -> str:
    sec = seconds_to_utc_dayroll()
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    return f"{h}h{m:02d}m (UTC midnight)"


# ─── Rolling dual anti-regression ratchet ───────────────────────────────────
# The ratchet exists to stop us shipping something worse than an already
# validated build. Two defects turned it into a permanent deadlock instead:
#
#   (a) AUTHORIZATION. maybe_raise_baseline() gated on snap.arch_overall >= 83.
#       Long-lived daemons (continuous_focus_gates.py, up since 01:25Z) held the
#       PRE-FIX director_gate in memory, where arch_overall came from
#       dist/best_gate.json — the max-latch documented above. At 04:50:19Z that
#       phantom 85.4 authorized a ratchet write; the stored row still carries
#       "arch_overall": 85.4 as its own evidence.
#   (b) ESTIMATOR. It stored the raw pool-of-8 point estimate whenever
#       dual > prev — a running MAX over a noisy statistic. Measured over 1386
#       focus cycles (1379 rolling pool-of-8 means): distribution mean 95.55,
#       sd 1.95, max 98.550, while the latched baseline 98.2375 is reached by
#       only 15/1379 = 1.09% of samples and sits at 99.68% of the all-time
#       maximum. Independent pooled dual on the default build is 96.24 +- 0.59
#       (n=250, dir_r4_dual_postgrim). The gate was unpassable by construction —
#       the same pathology as best_gate.json and the Jensen crustle_min bug.
#
# Fix: ratchet on a conservative LOWER bound (mean - 1.96*se of the pool series)
# rather than the point estimate, and only when arch authority is provably the
# pooled default-config number. Rows lacking that provenance are void and fall
# back to SHIP_DUAL_FLOOR. SHIP_DUAL_FLOOR itself is UNCHANGED at 90.
# director 2026-07-31
BASELINE_ESTIMATOR = "pool_lcb95"


def _series_lcb95(vals: Any, mean_val: float) -> float | None:
    """Lower 95% bound on the mean of a pooled series (None if unbounded)."""
    clean = [float(v) for v in (vals or []) if isinstance(v, (int, float))]
    if len(clean) < 2:
        return None
    se = statistics.stdev(clean) / math.sqrt(len(clean))
    return mean_val - 1.96 * se


def baseline_provenance() -> dict[str, Any]:
    """Validate the stored ratchet row; void it unless it proves its own validity.

    Absence of provenance is not proof of validity — same doctrine as
    _is_default_config_row. A void row degrades to the canonical floor, which
    never drops below SHIP_DUAL_FLOOR.
    """
    floor = SHIP_DUAL_FLOOR
    if not BASELINE_PATH.exists():
        return {"value": floor, "status": "none", "note": "no stored ratchet -> canonical floor"}
    try:
        data = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"value": floor, "status": "unreadable", "note": f"unreadable ({exc}) -> canonical floor"}
    val = data.get("dual_overall")
    if not isinstance(val, (int, float)):
        return {"value": floor, "status": "malformed", "note": "no numeric dual_overall -> canonical floor"}
    est = data.get("estimator")
    src = str(data.get("arch_source") or "")
    common = {"stored": float(val), "raised_at": data.get("raised_at"), "arch_at_raise": data.get("arch_overall")}
    if est != BASELINE_ESTIMATOR:
        return {
            **common,
            "value": floor,
            "status": "void_estimator",
            "note": (
                f"stored {val} by biased estimator {est!r} (running max over noisy pool means; "
                f"only 1.09% of 1379 pool-of-8 means reach it) -> VOID, canonical floor {floor}"
            ),
        }
    if not src.startswith("pooled:"):
        return {
            **common,
            "value": floor,
            "status": "void_authorization",
            "note": (
                f"stored {val} authorized by arch source {src!r}, not a pooled default-config "
                f"number -> VOID, canonical floor {floor}"
            ),
        }
    return {**common, "value": max(float(val), floor), "status": "valid", "note": f"ratchet {val} ({est}, {src})"}


def load_dual_baseline() -> float:
    """Rolling dual overall baseline — ship must beat this (no μ/local regression)."""
    return float(baseline_provenance()["value"])


def maybe_raise_baseline(snap: GateSnapshot) -> None:
    """Ratchet the dual anti-regression baseline (never lowers).

    Guarded two ways against the 04:50Z poisoning: only a pooled default-config
    arch authority may authorize a raise, and the value stored is the
    conservative lower bound of the dual series, not the noisy point estimate.
    """
    dual = snap.dual_overall
    if dual is None:
        return
    arch_src = str(snap.raw.get("arch_source") or "")
    if not arch_src.startswith("pooled:"):
        return  # phantom or absent arch authority may not authorize a ratchet
    crust = snap.crustle_floor_value()
    if not (
        snap.iono is not None
        and snap.iono >= SHIP_IONO
        and crust is not None
        and crust >= SHIP_CRUSTLE_MIN
        and snap.arch_overall is not None
        and snap.arch_overall >= SHIP_ARCH_OVERALL
        and dual >= SHIP_DUAL_FLOOR
    ):
        return
    lcb = _series_lcb95(snap.raw.get("dual_series"), dual)
    if lcb is None:
        return  # cannot bound the noise -> refuse to ratchet
    new_val = round(max(lcb, SHIP_DUAL_FLOOR), 4)
    prev = load_dual_baseline()
    if new_val <= prev:
        return
    METRICS.mkdir(parents=True, exist_ok=True)
    BASELINE_PATH.write_text(
        json.dumps(
            {
                "dual_overall": new_val,
                "estimator": BASELINE_ESTIMATOR,
                "dual_point": dual,
                "dual_series_n": len([v for v in (snap.raw.get("dual_series") or []) if isinstance(v, (int, float))]),
                "arch_source": arch_src,
                "arch_overall": snap.arch_overall,
                "iono": snap.iono,
                "crustle_min": crust,
                "raised_at": utc_now().isoformat(timespec="seconds"),
                "source": snap.source,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def parse_gate_text(text: str) -> dict[str, float]:
    matchups: dict[str, float] = {}
    for line in text.splitlines():
        mm = re.search(
            r"^\s*(\S+)\s+\([^)]*\)\s+([0-9]+(?:\.[0-9]+)?)\s*%",
            line,
        )
        if mm:
            matchups[mm.group(1)] = float(mm.group(2))
    m = re.search(r"OVERALL[^\n]*?([0-9]+(?:\.[0-9]+)?)\s*%", text, re.I)
    if m:
        matchups["OVERALL"] = float(m.group(1))
    return matchups


def snapshot_from_matchups(
    matchups: dict[str, float],
    *,
    source: str = "",
    dual_overall: float | None = None,
    arch_overall: float | None = None,
) -> GateSnapshot:
    iono = None
    for k, v in matchups.items():
        if "iono" in k.lower():
            iono = v
            break
    flg = matchups.get("meta_crustle_flg")
    maj = matchups.get("meta_crustle_majkel")
    crust_vals = [v for k, v in matchups.items() if "crustle" in k.lower()]
    crust_min = min(crust_vals) if crust_vals else None
    overall = arch_overall if arch_overall is not None else matchups.get("OVERALL")
    dual = dual_overall if dual_overall is not None else matchups.get("OVERALL")
    return GateSnapshot(
        ts_utc=utc_now().isoformat(timespec="seconds"),
        arch_overall=overall,
        iono=iono,
        crustle_flg=flg,
        crustle_majkel=maj,
        crustle_min=crust_min,
        dual_overall=dual,
        source=source,
        raw=dict(matchups),
    )


def snapshot_from_focus_row(row: dict[str, Any]) -> GateSnapshot:
    flg = row.get("flg_wr")
    maj = row.get("majkel_wr")
    vals = [v for v in (flg, maj) if isinstance(v, (int, float))]
    # dual_overall is the dual-panel score; Arch ship overall prefers loop best_gate
    # (filled by dashboard) — do not treat dual as Arch overall.
    return GateSnapshot(
        ts_utc=str(row.get("ts") or utc_now().isoformat(timespec="seconds")),
        arch_overall=None,
        iono=row.get("iono_wr"),
        crustle_flg=flg if isinstance(flg, (int, float)) else None,
        crustle_majkel=maj if isinstance(maj, (int, float)) else None,
        crustle_min=min(vals) if vals else None,
        dual_overall=row.get("dual_overall"),
        source="continuous_focus_gates",
        raw=dict(row),
    )


# ─── Snapshot floor seal (defect 16, director r20) ───────────────────────────
# Defect 15 was `director_dashboard.py` doing `snap.arch_overall = load_best_gate_wr()`
# between load_ship_snapshot() and evaluate_ship(): the SSOT computed a pooled t-LCB of
# 79.02, the caller replaced it with the 85.4 running-max latch, and the resulting verdict
# went into log_decision() and STATUS_BOARD.md under the SSOT's name. Every check inside
# this module passed, because by the time evaluate_ship saw the snapshot the number it
# was handed WAS 85.4. A guard that lives only in the estimator cannot see this class.
#
# So the snapshot now carries a seal over its own floor fields, stamped by
# load_ship_snapshot() as the last thing it does, and evaluate_ship refuses any snapshot
# whose floors no longer match their seal. A snapshot with NO seal was not built by
# load_ship_snapshot (synthetic snapshots in the selftests are the only legitimate case)
# and is allowed here but reported; the CAP-spending path passes require_sealed=True so
# that "absent" is not permissive where it matters (r18 doctrine).
FLOOR_SEAL_KEY = "_floor_seal"
SEALED_FLOOR_FIELDS = (
    "arch_overall",
    "iono",
    "crustle_flg",
    "crustle_majkel",
    "crustle_min",
    "dual_overall",
)


def _floor_values(snap: GateSnapshot) -> dict[str, Any]:
    return {k: getattr(snap, k, None) for k in SEALED_FLOOR_FIELDS}


def _floor_digest(values: dict[str, Any]) -> str:
    payload = json.dumps(values, sort_keys=True, separators=(",", ":"), default=repr)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def seal_floor_fields(snap: GateSnapshot) -> GateSnapshot:
    """Stamp the snapshot's floor fields so later mutation is detectable.

    Only load_ship_snapshot() calls this on the real ship path. It is exported so a
    selftest can build a synthetic snapshot that is meant to be treated as authority —
    which makes fabricating a floor a single greppable token instead of an invisible
    attribute assignment.
    """
    values = _floor_values(snap)
    snap.raw[FLOOR_SEAL_KEY] = {
        "digest": _floor_digest(values),
        "values": values,
        "sealed_at": utc_now().isoformat(timespec="seconds"),
    }
    return snap


def snapshot_seal_reasons(snap: GateSnapshot, *, require_sealed: bool = False) -> list[str]:
    """Ship-blocking reasons from floor fields that moved after they were sealed."""
    seal = (snap.raw or {}).get(FLOOR_SEAL_KEY)
    if not isinstance(seal, dict) or "digest" not in seal:
        if require_sealed:
            return [
                "snapshot not sealed by load_ship_snapshot (source=%r) — refusing to treat "
                "a hand-built snapshot as ship authority" % (snap.source or "",)
            ]
        return []
    now = _floor_values(snap)
    if _floor_digest(now) == seal.get("digest"):
        return []
    was = seal.get("values") or {}
    moved = [
        "%s %r→%r" % (k, was.get(k), now.get(k))
        for k in SEALED_FLOOR_FIELDS
        if was.get(k) != now.get(k)
    ]
    # Name the fields and both values: defect 15 was diagnosed only because the two
    # numbers could be put side by side. A bare "tampered" tells the next reader nothing.
    return [
        "snapshot floor fields mutated after load_ship_snapshot: "
        + ("; ".join(moved) if moved else "digest mismatch with no field diff")
    ]


def evaluate_ship(
    snap: GateSnapshot,
    *,
    candidate_id: str = PRIMARY_ID,
    submits_today: int = 0,
    enforce_dual_baseline: bool = True,
    # Round 17 / defect 12. Default ON so every caller (auto_submit,
    # confirmed_ship_monitor, aggressive_loop) inherits it. The selftests turn it
    # off only to reproduce the pre-fix number and prove this is a filter, not an
    # outage; nothing on the ship path may pass False.
    check_matchup_steps: bool = True,
    # Round 18 / defect 11. Same contract as check_matchup_steps: default ON so
    # every ship caller inherits it, and only the selftest may pass False (to prove
    # this is a filter and not an outage). Nothing on the ship path may pass False.
    check_instrument_pin: bool = True,
    # Round 20 / defect 16. Same contract as the two flags above: default ON so every
    # ship caller inherits it, and only the selftest may pass False (to prove this is a
    # filter and not an outage). `require_sealed` additionally rejects an UNSEALED
    # snapshot; auto_submit.py — the single final enforcement point for every real API
    # call — passes it, so "no seal" is not permissive on the path that spends CAP.
    check_snapshot_seal: bool = True,
    require_sealed: bool = False,
) -> ShipVerdict:
    thresholds = {
        "arch_overall": SHIP_ARCH_OVERALL,
        "iono": SHIP_IONO,
        "crustle_min": SHIP_CRUSTLE_MIN,
        "dual_floor": SHIP_DUAL_FLOOR,
    }
    reasons: list[str] = []
    dual_base = load_dual_baseline()

    if candidate_id in BLOCKED_SUBMIT_IDS:
        return ShipVerdict(
            ship=False,
            reasons=[f"blocked_id={candidate_id}"],
            thresholds=thresholds,
            snapshot=asdict(snap),
            dual_baseline=dual_base,
            decision="BLOCKED",
        )

    arch = snap.arch_overall
    iono = snap.iono
    crust = snap.crustle_floor_value()
    dual = snap.dual_overall

    if arch is None or arch < SHIP_ARCH_OVERALL:
        reasons.append(f"arch {arch} < {SHIP_ARCH_OVERALL}")
    if iono is None or iono < SHIP_IONO:
        reasons.append(f"iono {iono} < {SHIP_IONO}")
    if crust is None or crust < SHIP_CRUSTLE_MIN:
        reasons.append(f"crustle_min {crust} < {SHIP_CRUSTLE_MIN}")
    if dual is None or dual < SHIP_DUAL_FLOOR:
        reasons.append(f"dual {dual} < floor {SHIP_DUAL_FLOOR}")
    if enforce_dual_baseline and dual is not None and dual < dual_base:
        reasons.append(f"dual {dual} < baseline {dual_base} (no regression)")
        log_regression(
            {
                "kind": "dual_below_baseline",
                "dual": dual,
                "baseline": dual_base,
                "snap": asdict(snap),
            }
        )

    step_reasons = matchup_step_reasons() if check_matchup_steps else []
    reasons.extend(step_reasons)

    # Stated explicitly as well as via the row filter. Drift already dark-fills every
    # floor through `_instrument_reject_reason`, but "arch None < 83" four times over
    # is indistinguishable from "nobody has measured yet", and those need opposite
    # responses: one says run a fleet, this one says a fleet would measure the wrong
    # opponent.
    pin_reasons = instrument_pin_reasons() if check_instrument_pin else []
    reasons.extend(pin_reasons)

    seal_reasons = (
        snapshot_seal_reasons(snap, require_sealed=require_sealed)
        if check_snapshot_seal
        else []
    )
    reasons.extend(seal_reasons)

    floors_ok = len(reasons) == 0

    if submits_today >= MAX_SUBMITS_UTC_DAY:
        cap_reasons = [f"CAP full {submits_today}/{MAX_SUBMITS_UTC_DAY}"] + reasons
        return ShipVerdict(
            ship=False,
            reasons=cap_reasons,
            thresholds=thresholds,
            snapshot=asdict(snap),
            dual_baseline=dual_base,
            decision="CAP_FULL",
        )

    ship = floors_ok
    decision = "SHIP" if ship else "HOLD"
    if any("baseline" in r or "REGRESS" in r for r in reasons):
        decision = "REGRESS"
    # Named distinctly from HOLD: a dark floor means "we do not know yet", an alarm
    # means "we measured something that does not add up". Those need different
    # responses and the board must not blur them.
    if step_reasons:
        decision = "MATCHUP_STEP_ALARM"
    # Last, so it wins: if the opponent set is not the authorised one, every other
    # reading on the board is a reading of something else.
    if pin_reasons:
        decision = "INSTRUMENT_DRIFT"
    # Later still: a mutated snapshot means the numbers in front of us are not the ones
    # this module computed, so no other reason on the board can be trusted to be about
    # the artifact we would ship.
    if seal_reasons:
        decision = "SNAPSHOT_TAMPERED"
    return ShipVerdict(
        ship=ship,
        reasons=reasons,
        thresholds=thresholds,
        snapshot=asdict(snap),
        dual_baseline=dual_base,
        decision=decision,
    )


def log_regression(payload: dict[str, Any]) -> None:
    METRICS.mkdir(parents=True, exist_ok=True)
    row = {"ts": utc_now().isoformat(timespec="seconds"), **payload}
    with REGRESS_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def log_decision(verdict: ShipVerdict, **extra: Any) -> None:
    METRICS.mkdir(parents=True, exist_ok=True)
    row = {
        "ts": utc_now().isoformat(timespec="seconds"),
        "decision": verdict.decision,
        "ship": verdict.ship,
        "reasons": verdict.reasons,
        "thresholds": verdict.thresholds,
        "dual_baseline": verdict.dual_baseline,
        "snapshot": verdict.snapshot,
        **extra,
    }
    with DECISION_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_focus_latest() -> GateSnapshot | None:
    path = METRICS / "focus_latest.json"
    if not path.exists():
        return None
    try:
        row = json.loads(path.read_text(encoding="utf-8"))
        return snapshot_from_focus_row(row)
    except Exception:
        return None


def _read_focus_history(n: int = FOCUS_POOL_N) -> list[dict[str, Any]]:
    path = METRICS / "focus_history.jsonl"
    if not path.exists():
        return []
    try:
        lines = path.read_text(encoding="utf-8").strip().splitlines()
    except Exception:
        return []
    rows: list[dict[str, Any]] = []
    for ln in lines[-max(n * 3, n) :]:
        try:
            r = json.loads(ln)
        except Exception:
            continue
        # require at least iono + one crustle + dual for ship pool quality
        if r.get("iono_wr") is None:
            continue
        rows.append(r)
    return rows[-n:]


def _mean(vals: list[float]) -> float | None:
    return sum(vals) / len(vals) if vals else None


def load_focus_pooled(n: int = FOCUS_POOL_N) -> GateSnapshot | None:
    """Pooled gate snapshot for ship decisions (reduces n=40 noise).

    Uses mean of last N complete-ish focus cycles. Instant latest alone is
    display-only / variance signal — never sole ship authority.
    """
    rows = _read_focus_history(n)
    if not rows:
        return load_focus_latest()

    ionos = [float(r["iono_wr"]) for r in rows if isinstance(r.get("iono_wr"), (int, float))]
    flgs = [float(r["flg_wr"]) for r in rows if isinstance(r.get("flg_wr"), (int, float))]
    majs = [float(r["majkel_wr"]) for r in rows if isinstance(r.get("majkel_wr"), (int, float))]
    duals = [float(r["dual_overall"]) for r in rows if isinstance(r.get("dual_overall"), (int, float))]
    crust_mins: list[float] = []
    for r in rows:
        vals = [v for v in (r.get("flg_wr"), r.get("majkel_wr")) if isinstance(v, (int, float))]
        if vals:
            crust_mins.append(float(min(vals)))

    iono_m = _mean(ionos)
    flg_m = _mean(flgs)
    maj_m = _mean(majs)
    dual_m = _mean(duals)

    # The floor is min(true_flg_wr, true_majkel_wr) >= 89. The unbiased estimator of
    # that is min(mean_flg, mean_majkel). mean(min per cycle) is NOT: by Jensen it is
    # biased *down* by ~E|flg-majkel|/2 (measured 0.8-2.4pp on live windows). With the
    # observed per-cycle sd 3.53 at pool_n=8, a Crustle sitting exactly ON the 89.0
    # floor would be reported ~87.0 and pass only 2.7% of the time — i.e. the old
    # estimator made this gate unpassable by construction and would have blocked a
    # legitimately green ship forever. Floor constant is unchanged at 89.0.
    crust_m = min(flg_m, maj_m) if (flg_m is not None and maj_m is not None) else None
    if crust_m is None:
        crust_m = _mean(crust_mins)
    crust_cycle_min_m = _mean(crust_mins)  # kept as a variance diagnostic only

    # Detect instant collapse vs pool (log only)
    latest = rows[-1]
    try:
        if iono_m is not None and isinstance(latest.get("iono_wr"), (int, float)):
            if float(latest["iono_wr"]) < iono_m - IONO_COLLAPSE_PP:
                log_regression(
                    {
                        "kind": "iono_instant_noise",
                        "instant": float(latest["iono_wr"]),
                        "pool_mean": iono_m,
                        "pool_n": len(ionos),
                        "action": "HOLD ship; do NOT rollback r14n on single cycle",
                    }
                )
        if crust_m is not None and crust_mins:
            inst_c = None
            vals = [v for v in (latest.get("flg_wr"), latest.get("majkel_wr")) if isinstance(v, (int, float))]
            if vals:
                inst_c = float(min(vals))
            if inst_c is not None and inst_c < crust_m - CRUSTLE_COLLAPSE_PP:
                log_regression(
                    {
                        "kind": "crustle_instant_noise",
                        "instant": inst_c,
                        "pool_mean": crust_m,
                        "action": "HOLD; reconfirm next cycles",
                    }
                )
        if dual_m is not None and isinstance(latest.get("dual_overall"), (int, float)):
            if float(latest["dual_overall"]) < dual_m - DUAL_COLLAPSE_PP:
                log_regression(
                    {
                        "kind": "dual_instant_noise",
                        "instant": float(latest["dual_overall"]),
                        "pool_mean": dual_m,
                        "action": "HOLD ship; dual baseline ratchet still stands",
                    }
                )
    except Exception:
        pass

    return GateSnapshot(
        ts_utc=utc_now().isoformat(timespec="seconds"),
        arch_overall=None,  # filled by loop best_gate at evaluate time
        iono=iono_m,
        crustle_flg=flg_m,
        crustle_majkel=maj_m,
        crustle_min=crust_m,
        dual_overall=dual_m,
        source=f"focus_pool_n{len(rows)}",
        raw={
            "pool_n": len(rows),
            "iono_mean": iono_m,
            "iono_n": len(ionos),
            "flg_mean": flg_m,
            "majkel_mean": maj_m,
            "crustle_min_mean": crust_m,
            "crustle_min_estimator": "min(mean_flg, mean_majkel)",
            "crustle_mean_of_cycle_mins": crust_cycle_min_m,  # diagnostic, Jensen-biased low
            "dual_mean": dual_m,
            "instant": latest,
            "iono_series": ionos[-FOCUS_POOL_N:],
            "crustle_min_series": crust_mins[-FOCUS_POOL_N:],
            "dual_series": duals[-FOCUS_POOL_N:],
        },
    )


def load_pooled_arch_overall() -> dict[str, Any] | None:
    """Most recent qualifying pooled Arch `meta` run from the fleet shard-gate feed.

    Deliberately the MOST RECENT qualifying run, never the max — taking a max here
    would reintroduce exactly the best_gate.json bias this function exists to remove.
    Returns None when there is no fresh pooled evidence, which makes the arch floor
    fail closed in evaluate_ship (arch_overall None → no ship).

    `floor_value` is the number compared to SHIP_ARCH_OVERALL: the one-sided 95%
    Student-t lower bound when ARCH_POOLED_USE_LCB, else the mean. A single fleet's
    point estimate is a lottery over shard seeds (4.06pp observed range on one
    unchanged build) — see the ARCH_POOLED_MIN_SHARDS block above.
    """
    rejected: list[dict[str, Any]] = []
    qualifying: list[tuple[datetime, dict[str, Any]]] = []
    now = utc_now()
    # The brain we would actually package. None => cannot check, filter disabled.
    fp_live = live_build_fp() if ARCH_POOLED_REQUIRE_CURRENT_BUILD else None
    text = read_pooled_feed()  # retries past Add-Content; see defect 13
    if text is None:
        return None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if ARCH_POOLED_REQUIRE_CANONICAL_INSTRUMENT:
            # suite == meta AND not narrowed by --opponents (see the flag's block)
            if not _row_targets_full_suite(r, ARCH_POOLED_SUITE):
                continue
        elif r.get("suite") != ARCH_POOLED_SUITE:
            continue
        if r.get("role") not in ("arch", "director"):
            continue
        if not isinstance(r.get("mean"), (int, float)):
            continue
        if float(r.get("total_games_approx") or 0) < ARCH_POOLED_MIN_GAMES:
            continue
        ts = _parse_ts(r.get("ts"))
        if ts is None or (now - ts).total_seconds() / 3600.0 > ARCH_POOLED_MAX_AGE_H:
            continue
        shards = int(r.get("parsed") or r.get("shards") or 0)
        why = None
        if fp_live is not None and r.get("build_fp") != fp_live:
            # A row about a brain that is not the one on disk cannot gate a ship of
            # the brain on disk, however recent or precise it is.
            got = r.get("build_fp")
            why = (
                "measured build %s != on-disk build %s (brain edited after this fleet)"
                % ("<unstamped>" if not isinstance(got, str) or not got else got, fp_live)
            )
        elif r.get("build_stable") is False:
            why = (
                "build changed during this fleet (%s -> %s); mixed-brain row rejected"
                % (r.get("build_fp_start") or "<unstamped>", r.get("build_fp") or "<unstamped>")
            )
        elif ARCH_POOLED_REQUIRE_DEFAULT_CONFIG and not _is_default_config_row(r):
            why = _nondefault_reason(r)
        elif (
            ARCH_POOLED_REQUIRE_CANONICAL_INSTRUMENT
            and _instrument_reject_reason(r) is not None
        ):
            why = _instrument_reject_reason(r)
        elif ARCH_POOLED_USE_LCB and not isinstance(r.get("stderr"), (int, float)):
            why = "no stderr (cannot form a lower bound)"
        elif _incomplete_fleet_reason(r) is not None:
            why = _incomplete_fleet_reason(r)
        elif ARCH_POOLED_USE_LCB and shards < ARCH_POOLED_MIN_SHARDS:
            why = f"only {shards} shard(s); se has {max(0, shards - 1)} dof, bound not conservative"
        if why is not None:
            rejected.append(
                {
                    "label": r.get("label"),
                    "mean": float(r["mean"]),
                    "ts": r.get("ts"),
                    "why": why,
                }
            )
            continue
        qualifying.append((ts, r))

    if not qualifying:
        if rejected:
            return {"floor_value": None, "mean": None, "rejected_nondefault": rejected[-4:]}
        return None

    qualifying.sort(key=lambda kv: kv[0])
    anchor_ts, anchor = qualifying[-1]  # MOST RECENT, never the max (best_gate bias)

    def _single(ts: datetime, r: dict[str, Any], note: str) -> dict[str, Any]:
        mean = float(r["mean"])
        se = r.get("stderr")
        shards = int(r.get("parsed") or r.get("shards") or 0)
        tcrit = t95_one_sided(shards - 1)
        lcb = round(mean - tcrit * float(se), 4) if isinstance(se, (int, float)) else None
        return {
            "mean": mean,
            "stderr": se,
            "shards": shards,
            "t95": tcrit,
            "lcb95": lcb,
            "floor_value": lcb if (ARCH_POOLED_USE_LCB and lcb is not None) else mean,
            "estimator": "pool_lcb95_t" if ARCH_POOLED_USE_LCB else "pool_mean",
            "n": r.get("total_games_approx"),
            "label": r.get("label"),
            "role": r.get("role"),
            "ts": r.get("ts"),
            "config": "default",
            "build_fp": r.get("build_fp"),
            "pool_fleets": 1,
            "pool_note": note,
        }

    # Round 14: this used to be an inline copy of the shard-level cross-fleet pool.
    # crustle_min and dual adopted the same estimator, so the copy became the shared
    # `_fp_pool_stats` and arch now calls it like everyone else. Verified bit-identical
    # on the live feed before and after (director_crustle_dual_fppool_selftest.py [8]).
    best: dict[str, Any] | None = None
    key = _fleet_fp_key(anchor) if ARCH_POOL_ACROSS_FLEETS else None
    if key is not None:
        pooled = _fp_pool_stats(qualifying, anchor, use_lcb=ARCH_POOLED_USE_LCB)
        if pooled is not None and pooled.get("heterogeneous"):
            best = _single(
                anchor_ts,
                anchor,
                " [fp-pool REFUSED: %d fleets heterogeneous, F=%.2f>%.2f -> newest fleet only]"
                % (pooled["pool_fleets"], pooled["anova_f_raw"], pooled["anova_f_crit"]),
            )
        elif pooled is not None:
            best = pooled
    if best is None:
        note = "" if key is not None else " [unstamped row: no cross-fleet pool]"
        best = _single(anchor_ts, anchor, note)
    # Provenance of the ship claim: which brain the number is about, and whether that
    # is the brain on disk. With the filter on, build_current can only be True or
    # unknown; it is recorded anyway so the board shows WHY a floor went to None.
    best["build_fp_live"] = fp_live
    best["build_current"] = None if fp_live is None else (best.get("build_fp") == fp_live)
    if fp_live is None:
        best["pool_note"] = (best.get("pool_note") or "") + " [live build_fp unavailable: staleness UNCHECKED]"
    if rejected:
        best["rejected_nondefault"] = rejected[-4:]
    return best


def _row_targets_iono(row: dict[str, Any]) -> bool:
    """True only when the row PROVES it measured the real_iono matchup.

    Two accepted proofs: an explicit `iono` suite, or `-Extra @('--opponents','real_iono')`
    recorded by Shard-Gate.ps1 with real_iono as the ONLY opponent (a multi-opponent run
    reports a blended OVERALL, which is not the iono floor). Rows written before
    Shard-Gate started recording `extra` have no proof and are rejected on purpose.
    """
    if row.get("suite") == IONO_POOLED_SUITE:
        return True
    extra = row.get("extra")
    if isinstance(extra, str):
        extra = [extra]
    if not isinstance(extra, list):
        return False
    toks = [str(t).strip() for t in extra]
    try:
        i = toks.index("--opponents")
    except ValueError:
        return False
    opps = []
    for t in toks[i + 1 :]:
        if t.startswith("--"):
            break
        opps.extend(x for x in t.split(",") if x)
    return opps == [IONO_POOLED_OPPONENT]


def load_pooled_iono() -> dict[str, Any] | None:
    """Most recent qualifying pooled real_iono run from the fleet shard-gate feed.

    Newest qualifying row, never the max (see load_pooled_arch_overall). Returns None
    when there is no fresh, provably-default, provably-iono pooled evidence, which makes
    the iono floor fail closed in evaluate_ship. `floor_value` is the number compared to
    SHIP_IONO: the 95% lower bound when IONO_POOLED_USE_LCB, else the mean.
    """
    best: dict[str, Any] | None = None
    rejected: list[dict[str, Any]] = []
    now = utc_now()
    # None when uncomputable -> filter off, i.e. fall back to pre-fix behaviour rather
    # than blacking out a floor because a hash could not be taken (same fail-safe as arch).
    fp_live = live_build_fp() if IONO_POOLED_REQUIRE_CURRENT_BUILD else None
    text = read_pooled_feed()  # retries past Add-Content; see defect 13
    if text is None:
        return None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r.get("mean"), (int, float)):
            continue
        if not _row_targets_iono(r):
            continue
        if float(r.get("total_games_approx") or 0) < IONO_POOLED_MIN_GAMES:
            continue
        ts = _parse_ts(r.get("ts"))
        if ts is None or (now - ts).total_seconds() / 3600.0 > IONO_POOLED_MAX_AGE_H:
            continue
        shards = int(r.get("parsed") or r.get("shards") or 0)
        why = None
        if fp_live is not None and r.get("build_fp") != fp_live:
            # A row about a brain that is not the one on disk cannot gate a ship of
            # the brain on disk, however recent or precise it is.
            got = r.get("build_fp")
            why = (
                "measured build %s != on-disk build %s (brain edited after this fleet)"
                % ("<unstamped>" if not isinstance(got, str) or not got else got, fp_live)
            )
        elif r.get("build_stable") is False:
            why = (
                "build changed during this fleet (%s -> %s); mixed-brain row rejected"
                % (r.get("build_fp_start") or "<unstamped>", r.get("build_fp") or "<unstamped>")
            )
        elif not _is_default_config_row(r):
            why = _nondefault_reason(r)
        elif _instrument_reject_reason(r) is not None:
            why = _instrument_reject_reason(r)
        elif not isinstance(r.get("stderr"), (int, float)):
            why = "no stderr (cannot form a lower bound)"
        elif _incomplete_fleet_reason(r) is not None:
            why = _incomplete_fleet_reason(r)
        elif shards < IONO_POOLED_MIN_SHARDS:
            why = f"only {shards} shard(s); se has {max(0, shards - 1)} dof, bound not conservative"
        if why is not None:
            rejected.append(
                {"label": r.get("label"), "mean": float(r["mean"]), "ts": r.get("ts"), "why": why}
            )
            continue
        if best is None or ts >= best["_ts"]:
            mean = float(r["mean"])
            se = float(r["stderr"])
            tcrit = t95_one_sided(shards - 1)
            lcb = round(mean - tcrit * se, 4)
            best = {
                "mean": mean,
                "stderr": se,
                "shards": shards,
                "t95": tcrit,
                "lcb95": lcb,
                "floor_value": lcb if IONO_POOLED_USE_LCB else mean,
                "estimator": "pool_lcb95_t" if IONO_POOLED_USE_LCB else "pool_mean",
                "n": r.get("total_games_approx"),
                "label": r.get("label"),
                "role": r.get("role"),
                "ts": r.get("ts"),
                "config": "default",
                "build_fp": r.get("build_fp"),
                "_ts": ts,
            }
    if best is not None:
        best.pop("_ts", None)
        # Which brain the number is about, and whether that is the brain on disk. With
        # the filter on this can only be True or unknown; recorded anyway so the board
        # can show WHY the floor went to None.
        best["build_fp_live"] = fp_live
        best["build_current"] = (
            None if fp_live is None else (best.get("build_fp") == fp_live)
        )
        if fp_live is None:
            best["pool_note"] = (
                best.get("pool_note") or ""
            ) + " [live build_fp unavailable: staleness UNCHECKED]"
        if rejected:
            best["rejected"] = rejected[-4:]
    elif rejected:
        return {"floor_value": None, "mean": None, "rejected": rejected[-4:]}
    return best


# ─── NINTH estimator defect: config provenance was env-only and instrument-blind ──
# Caught live at 23:44Z r12, holding the iono floor: `iono_r10_B1_spread`
# (extra = --opponents real_iono --spread on, script = scripts\iono_spread_ab.py)
# was the iono ship authority. Two independent holes let a TREATMENT ARM gate a ship:
#
#   (a) _is_default_config_row only inspects env_effective, i.e. ARCH_*/PTCG_* env
#       vars. The iono lane moved its lever to a CLI flag, so env_effective was {}
#       and the row read is_default_config=true while running the lever ON.
#   (b) nothing checked WHICH SCRIPT produced the row. iono_spread_ab.py is a
#       different instrument from gate_archaludon.py; its OVERALL is not required to
#       mean the same thing, and no floor should be quoted from an unvetted harness.
#
# Direction of the live error was conservative (the B arm read 51.59 vs default
# 53.16, so the floor was too LOW) -- but the identical hole accepts a treatment arm
# that reads BETTER than default, which buys a false green and spends a CAP slot.
# Fix both: `extra` may contain nothing but the --opponents selector, and the row
# must come from the canonical gate script.  director r12
POOLED_GATE_SCRIPT = "gate_archaludon.py"


def _script_path(script: str) -> Path:
    p = Path(script)
    if p.is_absolute():
        return p
    if len(p.parts) == 1:
        return ROOT / "scripts" / script
    return ROOT / p


def floor_opponent_paths() -> tuple[Path, ...]:
    """The DATA half of the floor instrument: registry + floor-suite deck files.

    Split out of `floor_instrument_paths` in r18 so the pin (below) and the
    fingerprint cannot drift apart — there is exactly one definition of "which
    files decide who a floor plays against".
    """
    paths: list[Path] = [FIELD_REGISTRY_PATH]
    try:
        registry = json.loads(FIELD_REGISTRY_PATH.read_text(encoding="utf-8"))
        opponents = registry.get("opponents")
        suites = registry.get("suites")
        protected: set[str] = set()
        if isinstance(suites, dict):
            for suite in FLOOR_INSTRUMENT_SUITES:
                members = suites.get(suite)
                if isinstance(members, list):
                    protected.update(str(m) for m in members)
        if isinstance(opponents, dict):
            for name, entry in opponents.items():
                if not isinstance(entry, dict):
                    continue
                entry_suites = entry.get("suites")
                in_floor_suite = name in protected or (
                    isinstance(entry_suites, list)
                    and any(str(s) in FLOOR_INSTRUMENT_SUITES for s in entry_suites)
                )
                deck_path = entry.get("deck_path")
                if in_floor_suite and isinstance(deck_path, str) and deck_path:
                    paths.append(ROOT / deck_path)
    except Exception:
        # registry.json itself remains in the hash; parse failures still move the
        # live instr_fp and prevent stale rows from matching.
        pass
    return tuple(paths)


def floor_instrument_paths(script: str = POOLED_GATE_SCRIPT) -> tuple[Path, ...]:
    """Files that define what a floor measurement means.

    v3 adds the registry-selected floor opponent decks. r16 showed why: a mutated
    `real_iono.csv` can make the same brain look 35-40pp stronger while build_fp is
    unchanged. Top10 mimic scratch decks are deliberately excluded unless they are
    attached to a ship-floor suite, so research refreshes do not blackout authority.
    """
    return (ROOT / "eval", _script_path(script)) + floor_opponent_paths()


@lru_cache(maxsize=1)
def live_instrument_fp() -> str | None:
    """Fingerprint of the gate harness plus floor decks currently on disk."""
    fp = build_fingerprint(floor_instrument_paths(POOLED_GATE_SCRIPT), _FP_EXTENSIONS)
    return None if fp in (None, "nofiles", "error") else fp


# ─── ELEVENTH gate defect: a rewrite of the floor's OPPONENT SET does not fail,
#     it silently REDEFINES the floor (round 18, pre-registered in r17 §7) ───────
# r17 caught the miner rewriting `agent_decks/mined_top/top05_Majkel1337.csv` —
# which IS the deck behind `meta_crustle_majkel`, a ship floor — *while that exact
# opponent was being measured*. instr_fp (v3) already notices: the hash rotates and
# older rows stop pooling. What it does NOT do is object. Once the new bytes sit
# still, the next fleet measures against them, stamps the new hash, and becomes the
# authority. The measuring stick moved and the gate recorded the new reading as
# progress. That is the round-4 registry ruling ("re-pin is a deliberate director
# event, one entry at a time") being violated by a background process every few
# hours.
#
# Guard-at-writer is the obvious alternative and it is wrong: r17 enumerated four
# writers (`mine_episode_decks.py`, `pull_high_value_episodes.py`,
# `archaludon_meta_train.py`, `episode_rl_pipeline.py`) and could not show the list
# was complete. Any script added tomorrow reopens the hole silently. So the check
# lives at the *reader*: the gate holds its own snapshot of the floor decks and
# refuses to quote a floor while the live bytes disagree with it.
#
# Scope is deliberately the DATA half only (registry + floor-suite decks), not
# `eval/**` or the gate script. Harness code is edited by a lane, on purpose, under
# review; deck files are rewritten by unattended miners. Pinning code as well would
# black out the fleet on every honest harness edit for no additional safety.
#
# HONEST STATEMENT OF WHAT THIS BUYS — correcting my own r17 wording, which said
# "the miner moves a live deck and the floor does not move". That is not achievable
# and should not be: the harness reads the LIVE deck, so if it moved, the reading
# really is against a different opponent and quoting it would be a lie. What the pin
# buys is that such a reading can never become the *definition* by default. Drift
# fails closed, by name, until a director re-pins. Availability on drift goes DOWN,
# deliberately; one command restores it.
PINNED_INSTRUMENT_PATH = ROOT / "field" / "pinned" / "floor_instrument.json"
PINNED_INSTRUMENT_SCOPE_V = 1
INSTRUMENT_PIN_ENFORCE = True
# Absent pin file ⇒ behaviour is byte-identical to r17. That is the transition
# guarantee, and it is why the code and the first pin could land in the same round
# without blacking out the board.
#
# It is also a bypass: while absent is permissive, `del floor_instrument.json`
# silently disables the guard, which is the one thing a snapshot check must not
# allow. So the flag below is flipped to True in the SAME round as the first real
# pin (r18, 2026-08-02). From then on "no pin" fails closed like "corrupt pin", and
# the only way to disable the check is to edit this file — a git-tracked, reviewed
# act, the same trust level as every other floor constant. Selftests set it False to
# exercise the bootstrap path.
INSTRUMENT_PIN_REQUIRED = True


def _instrument_relpath(path: Path) -> str:
    return str(path)[len(str(ROOT)) :].lstrip("\\/").replace("\\", "/")


def _instrument_file_digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest().upper()
    except OSError:
        return None


def live_floor_deck_hashes() -> dict[str, str]:
    """relpath -> SHA256-UPPER for every floor-opponent data file on disk now.

    Same expansion rules as `build_fingerprint` (recurse dirs, skip __pycache__,
    extension whitelist) so a pin and a fingerprint always see the same file set.
    Unreadable files are omitted, which surfaces as `missing` drift rather than as
    a silent pass.
    """
    out: dict[str, str] = {}
    for root in floor_opponent_paths():
        candidates: list[Path]
        if root.is_dir():
            candidates = [p for p in root.rglob("*") if p.is_file()]
        else:
            candidates = [root]
        for p in candidates:
            if "__pycache__" in str(p) or p.suffix.lower() not in _FP_EXTENSIONS:
                continue
            digest = _instrument_file_digest(p)
            if digest is not None:
                out[_instrument_relpath(p)] = digest
    return out


@lru_cache(maxsize=1)
def _instrument_pin_load() -> tuple[str, dict[str, Any] | None]:
    """('absent'|'ok'|'corrupt', manifest).

    The three states are deliberately distinct. **Absent** is bootstrap — no pin has
    ever been taken, behaviour is r17's, and that is the only permissive state.
    **Corrupt** is a pin file that exists but will not parse: that is tampering or a
    truncated write, never a normal condition, so it fails closed. Collapsing the two
    would mean `del field\\pinned\\floor_instrument.json` disables the guard, i.e. the
    one thing a snapshot check must not allow.
    """
    if not PINNED_INSTRUMENT_PATH.exists():
        return ("absent", None)
    try:
        data = json.loads(PINNED_INSTRUMENT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ("corrupt", None)
    if not isinstance(data, dict):
        return ("corrupt", None)
    files = data.get("files")
    if not isinstance(files, dict) or not files:
        return ("corrupt", None)
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in files.items()):
        return ("corrupt", None)
    return ("ok", data)


def instrument_pin() -> dict[str, Any] | None:
    """The pinned floor-deck snapshot, or None when absent or unusable."""
    return _instrument_pin_load()[1]


@lru_cache(maxsize=1)
def instrument_pin_drift() -> tuple[dict[str, Any], ...]:
    """Floor decks whose live bytes disagree with the pinned snapshot.

    Empty tuple means either "no pin taken" (r17 behaviour) or "live == pinned".
    Non-empty means no floor may be quoted until a director re-pin.
    """
    state, pin = _instrument_pin_load()
    if state == "absent":
        if not INSTRUMENT_PIN_REQUIRED:
            return ()
        return (
            {
                "path": _instrument_relpath(PINNED_INSTRUMENT_PATH),
                "kind": "no_pin",
                "pinned": None,
                "live": None,
            },
        )
    if state == "corrupt" or pin is None:
        return (
            {
                "path": _instrument_relpath(PINNED_INSTRUMENT_PATH),
                "kind": "corrupt_pin",
                "pinned": None,
                "live": None,
            },
        )
    pinned = {str(k): str(v).upper() for k, v in pin["files"].items()}
    live = live_floor_deck_hashes()
    drift: list[dict[str, Any]] = []
    for rel in sorted(pinned):
        got = live.get(rel)
        if got is None:
            drift.append({"path": rel, "kind": "missing", "pinned": pinned[rel], "live": None})
        elif got != pinned[rel]:
            drift.append({"path": rel, "kind": "changed", "pinned": pinned[rel], "live": got})
    # A deck ADDED to a floor suite moves the suite OVERALL just as surely as one
    # that was edited, so it is drift too, not a free pass.
    for rel in sorted(live):
        if rel not in pinned:
            drift.append({"path": rel, "kind": "unpinned", "pinned": None, "live": live[rel]})
    return tuple(drift)


def instrument_pin_reasons() -> list[str]:
    """Ship-blocking reasons from floor-deck drift, in `evaluate_ship`'s format."""
    if not INSTRUMENT_PIN_ENFORCE:
        return []
    drift = instrument_pin_drift()
    if not drift:
        return []
    head = ", ".join(f"{d['path']} ({d['kind']})" for d in drift[:3])
    more = f" +{len(drift) - 3} more" if len(drift) > 3 else ""
    return [
        f"floor deck drift vs field/pinned: {head}{more}"
        " — director re-pin required (--repin-instrument)"
    ]


def reset_instrument_pin_caches() -> None:
    """Drop the pin/drift caches. Selftests and `--repin-instrument` need this."""
    _instrument_pin_load.cache_clear()
    instrument_pin_drift.cache_clear()
    live_instrument_fp.cache_clear()


def write_instrument_pin(reason: str, pinned_by: str = "director") -> dict[str, Any]:
    """Promote the live floor decks to the pin. This is the re-pin EVENT.

    Taking the pin from the current live state makes `instr_fp` unchanged by
    construction, so a fresh pin invalidates zero existing rows.
    """
    files = live_floor_deck_hashes()
    payload = {
        "scope_v": PINNED_INSTRUMENT_SCOPE_V,
        "fp_scope_v": FP_SCOPE_V,
        "pinned_at": utc_now().isoformat(),
        "pinned_by": pinned_by,
        "reason": reason,
        "instr_fp_at_pin": live_instrument_fp(),
        "files": files,
    }
    PINNED_INSTRUMENT_PATH.parent.mkdir(parents=True, exist_ok=True)
    PINNED_INSTRUMENT_PATH.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    reset_instrument_pin_caches()
    return payload


def _row_script_basename(row: dict[str, Any]) -> str:
    return str(row.get("script") or "").replace("\\", "/").rsplit("/", 1)[-1]


def _row_extra_lever_tokens(row: dict[str, Any]) -> list[str]:
    """CLI flags in `extra` that are NOT the --opponents selector.

    Any such flag is an unmodelled configuration change: Shard-Gate records it, but
    env_effective cannot see it, so it must disqualify the row the same way an
    ARCH_* env lever does.
    """
    extra = row.get("extra")
    if isinstance(extra, str):
        extra = [extra]
    if not isinstance(extra, list):
        return []
    toks = [str(t).strip() for t in extra]
    out: list[str] = []
    i = 0
    while i < len(toks):
        t = toks[i]
        if t == "--opponents":
            i += 1
            while i < len(toks) and not toks[i].startswith("--"):
                i += 1
            continue
        if t.startswith("--"):
            out.append(t)
        i += 1
    return out


def _instrument_reject_reason(row: dict[str, Any]) -> str | None:
    """Why this row's instrument/CLI config disqualifies it from gating, or None."""
    lev = _row_extra_lever_tokens(row)
    if lev:
        return "CLI lever(s) in extra: " + " ".join(sorted(set(lev)))
    script = _row_script_basename(row)
    if script and script != POOLED_GATE_SCRIPT:
        return f"instrument {script} != {POOLED_GATE_SCRIPT} (unvetted harness)"
    try:
        scope = int(row.get("fp_scope_v") or 0)
    except (TypeError, ValueError):
        scope = 0
    if scope != FP_SCOPE_V:
        return f"fp_scope_v {scope or '<unstamped>'} != {FP_SCOPE_V} (instrument scope changed)"
    instr = row.get("instr_fp")
    if not isinstance(instr, str) or instr in ("", "error", "nofiles"):
        return "missing/invalid instr_fp"
    live_instr = live_instrument_fp()
    if live_instr is None:
        return "live instr_fp unavailable"
    if instr != live_instr:
        return f"measured instrument {instr} != on-disk instrument {live_instr}"
    # r18: hash self-consistency is not enough. A row can carry the live instr_fp
    # and still be measured against a deck set nobody authorised — that is exactly
    # what happens once a miner's rewrite sits still long enough to be re-measured.
    pin_reasons = instrument_pin_reasons()
    if pin_reasons:
        return pin_reasons[0]
    return None


def _row_opponents(row: dict[str, Any]) -> list[str] | None:
    """Opponents this row narrowed to via `-Extra @('--opponents',...)`, or None.

    None means the row did NOT narrow, i.e. it measured whatever its suite is.
    Shared by the crustle (needs exactly one named opponent) and dual (needs the
    whole suite) matchers so they cannot drift apart.
    """
    extra = row.get("extra")
    if isinstance(extra, str):
        extra = [extra]
    if not isinstance(extra, list):
        return None
    toks = [str(t).strip() for t in extra]
    try:
        i = toks.index("--opponents")
    except ValueError:
        return None
    opps: list[str] = []
    for t in toks[i + 1 :]:
        if t.startswith("--"):
            break
        opps.extend(x for x in t.split(",") if x)
    return opps


def _row_targets_single_opponent(row: dict[str, Any], opponent: str) -> bool:
    """True only when the row PROVES its OVERALL is that one opponent's win rate.

    A multi-opponent run reports a blended OVERALL, which is not a per-opponent
    floor, so it is rejected. Rows written before Shard-Gate.ps1 recorded `extra`
    have no proof and are rejected on purpose (same rule as _row_targets_iono).
    """
    return _row_opponents(row) == [opponent]


def _row_targets_full_suite(row: dict[str, Any], suite: str) -> bool:
    """True only when the row measured the WHOLE suite, unnarrowed.

    `-Suite dual -Extra @('--opponents','meta_crustle_flg')` records suite='dual'
    but its OVERALL is one matchup, not the dual suite -- hence the explicit
    rejection of any row that carries `--opponents`.
    """
    if row.get("suite") != suite:
        return False
    return _row_opponents(row) is None


def _load_pooled_floor(
    match: Callable[[dict[str, Any]], bool],
    *,
    min_games: float,
    min_shards: int,
    max_age_h: float,
    use_lcb: bool,
    require_current_build: bool,
    pool_across_fleets: bool = False,
) -> dict[str, Any] | None:
    """Newest qualifying pooled row for one floor, never the max.

    Filter chain is byte-for-byte the arch/iono one: fresh, provably-default-config,
    provably-about-the-brain-on-disk, >= min_shards so the se has real dof, and a
    one-sided 95% Student-t lower bound rather than the point estimate. Returns None
    when nothing qualifies -> the caller fails the floor closed; returns a dict with
    floor_value=None plus `rejected` when rows existed but were all disqualified, so
    the board can say WHY instead of just going quiet.

    `pool_across_fleets` (round 14, defect 11) opts the caller into arch's shard-level
    cross-fleet pool via the shared `_fp_pool_stats`, so the reported se contains
    between-fleet scatter instead of only within-fleet scatter. OFF by default: iono
    is deliberately left on the single-fleet estimator this round (one lever), and a
    caller that never opts in gets byte-identical pre-r14 behaviour.
    """
    qualifying: list[tuple[datetime, dict[str, Any]]] = []
    rejected: list[dict[str, Any]] = []
    now = utc_now()
    # None when uncomputable -> filter off, i.e. fall back to pre-fix behaviour rather
    # than blacking out a floor because a hash could not be taken (same fail-safe as arch).
    fp_live = live_build_fp() if require_current_build else None
    text = read_pooled_feed()  # retries past Add-Content; see defect 13
    if text is None:
        return None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r.get("mean"), (int, float)):
            continue
        if not match(r):
            continue
        if float(r.get("total_games_approx") or 0) < min_games:
            continue
        ts = _parse_ts(r.get("ts"))
        if ts is None or (now - ts).total_seconds() / 3600.0 > max_age_h:
            continue
        shards = int(r.get("parsed") or r.get("shards") or 0)
        why = None
        if fp_live is not None and r.get("build_fp") != fp_live:
            got = r.get("build_fp")
            why = (
                "measured build %s != on-disk build %s (brain edited after this fleet)"
                % ("<unstamped>" if not isinstance(got, str) or not got else got, fp_live)
            )
        elif r.get("build_stable") is False:
            why = (
                "build changed during this fleet (%s -> %s); mixed-brain row rejected"
                % (r.get("build_fp_start") or "<unstamped>", r.get("build_fp") or "<unstamped>")
            )
        elif not _is_default_config_row(r):
            why = _nondefault_reason(r)
        elif _instrument_reject_reason(r) is not None:
            why = _instrument_reject_reason(r)
        elif not isinstance(r.get("stderr"), (int, float)):
            why = "no stderr (cannot form a lower bound)"
        elif _incomplete_fleet_reason(r) is not None:
            why = _incomplete_fleet_reason(r)
        elif shards < min_shards:
            why = f"only {shards} shard(s); se has {max(0, shards - 1)} dof, bound not conservative"
        if why is not None:
            rejected.append(
                {"label": r.get("label"), "mean": float(r["mean"]), "ts": r.get("ts"), "why": why}
            )
            continue
        qualifying.append((ts, r))

    # Stable sort keeps the pre-r14 tie-break (`ts >= best["_ts"]`): among equal
    # timestamps the LAST row in the file wins.
    qualifying.sort(key=lambda kv: kv[0])
    best: dict[str, Any] | None = None
    if qualifying:
        anchor = qualifying[-1][1]

        def _single(note: str) -> dict[str, Any]:
            mean = float(anchor["mean"])
            se = float(anchor["stderr"])
            shards = int(anchor.get("parsed") or anchor.get("shards") or 0)
            tcrit = t95_one_sided(shards - 1)
            lcb = round(mean - tcrit * se, 4)
            out = {
                "mean": mean,
                "stderr": se,
                "shards": shards,
                "t95": tcrit,
                "lcb95": lcb,
                "floor_value": lcb if use_lcb else mean,
                "estimator": "pool_lcb95_t" if use_lcb else "pool_mean",
                "n": anchor.get("total_games_approx"),
                "label": anchor.get("label"),
                "role": anchor.get("role"),
                "ts": anchor.get("ts"),
                "config": "default",
                "build_fp": anchor.get("build_fp"),
            }
            if note:
                out["pool_note"] = note
                out["pool_fleets"] = 1
            return out

        if pool_across_fleets and POOLED_FLOOR_ACROSS_FLEETS:
            pooled = _fp_pool_stats(qualifying, anchor, use_lcb=use_lcb)
            if pooled is None:
                best = _single("")  # unpoolable anchor -> exactly the pre-r14 number
            elif pooled.get("heterogeneous"):
                # The fleets disagree by more than within-fleet scatter explains, so
                # their shard values are not one sample. Charge that to precision:
                # fall back to the newest fleet alone rather than averaging away a
                # real fleet effect.
                best = _single(
                    " [fp-pool REFUSED: %d fleets heterogeneous, F=%.2f>%.2f -> newest fleet only]"
                    % (pooled["pool_fleets"], pooled["anova_f_raw"], pooled["anova_f_crit"])
                )
                best["anova_f"] = pooled["anova_f"]
                best["anova_f_crit"] = pooled["anova_f_crit"]
                best["pool_refused_labels"] = pooled["pool_labels"]
            else:
                best = pooled
        else:
            best = _single("")
    if best is not None:
        best["build_fp_live"] = fp_live
        best["build_current"] = None if fp_live is None else (best.get("build_fp") == fp_live)
        if fp_live is None:
            best["pool_note"] = (
                best.get("pool_note") or ""
            ) + " [live build_fp unavailable: staleness UNCHECKED]"
        if rejected:
            best["rejected"] = rejected[-4:]
    elif rejected:
        return {"floor_value": None, "mean": None, "rejected": rejected[-4:]}
    return best


def load_pooled_crustle_min() -> dict[str, Any] | None:
    """min over CRUSTLE_POOLED_OPPONENTS of that opponent's pooled 95% t lower bound.

    Not min-of-means (defect 4 above) and not a bound on the mean of the two: the
    floor asks about the WORSE matchup, so every opponent is bounded separately and
    the worst bound wins. Fails closed unless EVERY opponent has a qualifying row --
    a min over a subset is an upper bound on the true min, i.e. wrong direction.
    """
    per: dict[str, Any] = {}
    missing: list[str] = []
    rejected: list[dict[str, Any]] = []
    for opp in CRUSTLE_POOLED_OPPONENTS:
        row = _load_pooled_floor(
            lambda r, o=opp: _row_targets_single_opponent(r, o),
            min_games=CRUSTLE_POOLED_MIN_GAMES,
            min_shards=CRUSTLE_POOLED_MIN_SHARDS,
            max_age_h=CRUSTLE_POOLED_MAX_AGE_H,
            use_lcb=CRUSTLE_POOLED_USE_LCB,
            require_current_build=CRUSTLE_POOLED_REQUIRE_CURRENT_BUILD,
            pool_across_fleets=True,  # defect 11, round 14
        )
        for rej in (row or {}).get("rejected") or []:
            rejected.append({**rej, "opponent": opp})
        if row is None or row.get("floor_value") is None:
            missing.append(opp)
            continue
        per[opp] = row
    if missing:
        return {
            "floor_value": None,
            "mean": None,
            "estimator": "min_over_opponents(pool_lcb95_t)",
            "missing": missing,
            "per_opponent": per,
            "rejected": rejected[-4:],
        }
    binding = min(per, key=lambda o: per[o]["floor_value"])
    b = per[binding]
    out = {
        "mean": min(per[o]["mean"] for o in per),
        "stderr": b["stderr"],
        "shards": b["shards"],
        "t95": b["t95"],
        "lcb95": b["floor_value"],
        "floor_value": b["floor_value"],
        "estimator": "min_over_opponents(pool_lcb95_t)",
        "n": sum(float(per[o].get("n") or 0) for o in per),
        "label": "+".join(per[o].get("label") or "?" for o in CRUSTLE_POOLED_OPPONENTS),
        "role": b.get("role"),
        "ts": max(per[o].get("ts") or "" for o in per),
        "config": "default",
        "build_fp": b.get("build_fp"),
        "build_fp_live": b.get("build_fp_live"),
        "build_current": b.get("build_current"),
        "binding_opponent": binding,
        "per_opponent": {
            o: {
                "mean": per[o]["mean"],
                "stderr": per[o]["stderr"],
                "shards": per[o]["shards"],
                "lcb95": per[o]["floor_value"],
                "n": per[o].get("n"),
                "label": per[o].get("label"),
            }
            for o in per
        },
    }
    if rejected:
        out["rejected"] = rejected[-4:]
    return out


def load_pooled_dual() -> dict[str, Any] | None:
    """Pooled 95% t lower bound of the whole `dual` suite OVERALL."""
    return _load_pooled_floor(
        lambda r: _row_targets_full_suite(r, DUAL_POOLED_SUITE),
        min_games=DUAL_POOLED_MIN_GAMES,
        min_shards=DUAL_POOLED_MIN_SHARDS,
        max_age_h=DUAL_POOLED_MAX_AGE_H,
        use_lcb=DUAL_POOLED_USE_LCB,
        require_current_build=DUAL_POOLED_REQUIRE_CURRENT_BUILD,
        pool_across_fleets=True,  # defect 11, round 14
    )


# ─── Defect 12: single-matchup step alarm (round 17) ────────────────────────
# Defects 1-11 were all "this statistic cannot support this claim" or "this number
# is not about the artifact we would ship". Defect 12 is neither. On 2026-08-01 at
# 18:16Z one matchup (`real_iono`) stepped 54.7 -> 93.1 while the other eight decks
# in `meta` moved 0.0pp, and that single step carried BOTH red doors green: iono
# directly, and arch via 36.2/9 = +4.02pp of the +4.21pp suite move. Two CAP slots
# were spent on it. Every existing check passed — correct estimator, current
# build_fp, current instr_fp, is_default_config, 8/8 parsed, ANOVA homogeneous,
# build_stability QUIET. Nothing was broken; the check simply did not exist.
#
# A suite OVERALL is an average over decks, so a step confined to one deck is
# indistinguishable from broad progress once averaged. This compares each floor
# opponent's current-build pooled reading against that opponent's reading on the
# PREVIOUS build and fails the ship closed when one matchup moves more than
# MATCHUP_STEP_ALARM_PP without the rest of the field moving with it.
#
# Deliberately NOT filtered on instr_fp: the 18:16Z step and the 19:17Z opponent
# decklist rewrite were both instrument-side events, and an alarm that only looks
# within one instrument generation cannot see either. Cross-generation comparison
# is the point.
#
# This blocks legitimate large gains too. That is intended — a real +38pp on one
# matchup is exactly the thing a human should look at before it costs a CAP slot.
# The escape hatch is an explicit ack keyed to the build, not a lowered threshold.
MATCHUP_STEP_ALARM_ENABLED = True
MATCHUP_STEP_ALARM_PP = 10.0
MATCHUP_STEP_OPPONENTS = ("real_iono", "meta_crustle_flg", "meta_crustle_majkel")
MATCHUP_STEP_MAX_AGE_H = 48.0
MATCHUP_STEP_MIN_SHARDS = 4
MATCHUP_STEP_MIN_GAMES = 400.0
MATCHUP_STEP_ACK_PATH = ROOT.parent / "fleet" / "state" / "matchup_step_ack.json"


def _matchup_step_rows(text: str, opponent: str) -> list[dict[str, Any]]:
    """Usable per-opponent rows for the step alarm, newest last.

    Light filter on purpose. The floor loaders reject anything not measured on the
    live build/instrument, which is correct for a floor and useless here: the whole
    question is what the PREVIOUS build read, and by construction those rows are
    stale. Kept: single-opponent provenance, default config, a real stderr, enough
    shards and games, and a stamped build_fp to group by.
    """
    now = utc_now()
    out: list[dict[str, Any]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r.get("mean"), (int, float)):
            continue
        if not _row_targets_single_opponent(r, opponent):
            continue
        if not _is_default_config_row(r):
            continue
        if r.get("build_stable") is False:
            continue
        fp = r.get("build_fp")
        if not isinstance(fp, str) or not fp or fp in ("error", "nofiles"):
            continue
        if float(r.get("total_games_approx") or 0) < MATCHUP_STEP_MIN_GAMES:
            continue
        if int(r.get("parsed") or r.get("shards") or 0) < MATCHUP_STEP_MIN_SHARDS:
            continue
        ts = _parse_ts(r.get("ts"))
        if ts is None or (now - ts).total_seconds() / 3600.0 > MATCHUP_STEP_MAX_AGE_H:
            continue
        out.append({"ts": ts, "row": r})
    out.sort(key=lambda d: d["ts"])
    return out


def _matchup_step_for_opponent(
    rows: list[dict[str, Any]], opponent: str, live_fp: str | None
) -> dict[str, Any] | None:
    """Current-build vs previous-build reading for one opponent, or None.

    None when the comparison cannot be made honestly — no live fingerprint, no row
    on the live build, or no earlier build to compare against. A missing comparison
    is not an alarm: the floor is already dark in that state, so inventing a block
    here would only make the gate unreadable.
    """
    if not live_fp or not rows:
        return None
    cur = [d for d in rows if d["row"].get("build_fp") == live_fp]
    if not cur:
        return None
    earliest_cur = min(d["ts"] for d in cur)
    prior = [d for d in rows if d["row"].get("build_fp") != live_fp and d["ts"] < earliest_cur]
    if not prior:
        return None
    prev_fp = prior[-1]["row"].get("build_fp")
    prev = [d for d in prior if d["row"].get("build_fp") == prev_fp]
    cur_mean = statistics.fmean(float(d["row"]["mean"]) for d in cur)
    prev_mean = statistics.fmean(float(d["row"]["mean"]) for d in prev)
    return {
        "opponent": opponent,
        "build_fp": live_fp,
        "prev_build_fp": prev_fp,
        "current_mean": round(cur_mean, 4),
        "previous_mean": round(prev_mean, 4),
        "delta_pp": round(cur_mean - prev_mean, 4),
        "threshold_pp": MATCHUP_STEP_ALARM_PP,
        "current_labels": [d["row"].get("label") for d in cur],
        "previous_labels": [d["row"].get("label") for d in prev],
        "alarm": abs(cur_mean - prev_mean) > MATCHUP_STEP_ALARM_PP,
    }


def load_matchup_step_acks() -> list[dict[str, Any]]:
    """Explicit director acknowledgements, keyed to (build_fp, opponent).

    An ack is per-build on purpose: acknowledging a step does not acknowledge the
    next one, and a later brain edit re-arms the alarm automatically.
    """
    try:
        raw = json.loads(MATCHUP_STEP_ACK_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if isinstance(raw, dict):
        raw = raw.get("acks") or []
    if not isinstance(raw, list):
        return []
    return [a for a in raw if isinstance(a, dict)]


def _is_acked(step: dict[str, Any], acks: list[dict[str, Any]]) -> dict[str, Any] | None:
    for a in acks:
        if a.get("opponent") != step["opponent"]:
            continue
        if a.get("build_fp") != step["build_fp"]:
            continue
        prev = a.get("prev_build_fp")
        if prev not in (None, "", step["prev_build_fp"]):
            continue
        return a
    return None


def matchup_step_report(
    text: str | None = None, live_fp: str | None = None, acks: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """All floor opponents' current-vs-previous-build steps + the blocking subset.

    Pure with respect to its arguments so the selftest can drive it with synthetic
    rows; the no-argument form reads the real feed.
    """
    if text is None:
        text = read_pooled_feed()
    if text is None:
        return {"enabled": MATCHUP_STEP_ALARM_ENABLED, "steps": [], "alarms": [], "feed": "unreadable"}
    if live_fp is None:
        live_fp = live_build_fp()
    if acks is None:
        acks = load_matchup_step_acks()
    steps: list[dict[str, Any]] = []
    for opp in MATCHUP_STEP_OPPONENTS:
        step = _matchup_step_for_opponent(_matchup_step_rows(text, opp), opp, live_fp)
        if step is None:
            continue
        ack = _is_acked(step, acks) if step["alarm"] else None
        if ack is not None:
            step["acked_by"] = ack.get("acked_by") or ack.get("by") or "unknown"
            step["ack_ts"] = ack.get("ts")
        steps.append(step)
    alarms = [s for s in steps if s["alarm"] and "acked_by" not in s]
    return {
        "enabled": MATCHUP_STEP_ALARM_ENABLED,
        "threshold_pp": MATCHUP_STEP_ALARM_PP,
        "build_fp": live_fp,
        "steps": steps,
        "alarms": alarms,
    }


def matchup_step_reasons() -> list[str]:
    """Ship-blocking reason strings; [] when nothing is alarming.

    Exceptions fail CLOSED. A silently-failing integrity check is the exact shape
    of the defect this exists to catch, and the ship path is already gated by four
    floors that go dark on the same conditions, so a false block costs nothing.
    """
    if not MATCHUP_STEP_ALARM_ENABLED:
        return []
    try:
        rep = matchup_step_report()
    except Exception as exc:  # noqa: BLE001 - fail closed, never crash the ship path
        return [f"matchup_step_alarm errored ({exc.__class__.__name__}); failing closed"]
    return [
        "matchup_step ALARM %s %.2f -> %.2f (%+.2fpp > %.1fpp) build %s vs %s; "
        "needs director ack in fleet/state/matchup_step_ack.json"
        % (
            s["opponent"],
            s["previous_mean"],
            s["current_mean"],
            s["delta_pp"],
            s["threshold_pp"],
            str(s["build_fp"])[:8],
            str(s["prev_build_fp"])[:8],
        )
        for s in rep["alarms"]
    ]


def _is_default_config_row(row: dict[str, Any]) -> bool:
    """True only when the row PROVES it came from the default build.

    Absence of provenance is not proof of default: every row written before
    Shard-Gate.ps1 started recording env_effective is rejected on purpose, so the
    arch floor fails closed instead of trusting an unknown configuration.
    """
    eff = row.get("env_effective")
    if isinstance(eff, dict):
        return not _lever_env(eff)
    return row.get("is_default_config") is True


# Infra vars, not agent config (Launch-Fleet exports PTCG_ROOT into every lane shell).
# Kept in sync with $FLEET_BENIGN_ENV in fleet\Shard-Gate.ps1; tolerated here too so
# rows written by an older Shard-Gate are still judged on levers only.
BENIGN_ENV_KEYS = frozenset({"PTCG_SHARD", "PTCG_ROOT", "PTCG_QUIET"})


def _lever_env(eff: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in eff.items() if k not in BENIGN_ENV_KEYS and str(v) != ""}


def _nondefault_reason(row: dict[str, Any]) -> str:
    if "env_effective" not in row and "is_default_config" not in row:
        return "no config provenance (pre-dates env_effective recording)"
    eff = row.get("env_effective")
    if isinstance(eff, dict):
        lev = _lever_env(eff)
        if lev:
            return "levers on: " + " ".join(f"{k}={v}" for k, v in sorted(lev.items()))
    return "is_default_config=false"


# ─── defect 13, GATE side: a fleet that lost shards is not the fleet it claims ───
# Shard-Gate.ps1 (r17) already stamped `shards` (launched) and `parsed` (produced a
# number) and shouts at the console when they differ. director_gate never read the
# pair: every floor computed `int(parsed or shards)`, so a fleet that launched 8 and
# survived 4 entered floor authority indistinguishable from an honest 4-shard fleet
# -- and every *_POOLED_MIN_SHARDS is 4, i.e. EXACTLY the survivor count of a
# half-killed 8-shard fleet. Two rows in the live feed were authority-eligible on
# that path: dir_r17_cflg_3720 (4/8, 96.25) and dir_r17_iono_3720 (4/8, 55.75).
#
# Why the survivors are not a fair subsample: shards die to the Windows COMMIT limit
# during the torch-import spike, so the ones that die are the ones that started last
# under the heaviest machine load. That is a property of the launcher and the machine,
# not of the agent -- but it silently halves n while the row keeps advertising a
# fleet-sized label, and the reported se is then the sd of whoever survived.
#
# Rule: floor authority requires a COMPLETE fleet (parsed == shards). Cost measured on
# the live feed before landing: 10 of 541 rows = 1.85%, and no currently-binding floor
# row is among them -- a filter, not an outage.
#
# A row that carries no `parsed` cannot be SHOWN to be incomplete, so it is untouched
# (541/541 rows today carry both fields; this is not a fail-open for real rows).
# Deliberately NOT wired into the matchup step alarm: that is a DETECTOR, and dropping
# evidence there makes it blinder, not safer. One lever per round.
POOLED_REQUIRE_COMPLETE_FLEET = True


def _incomplete_fleet_reason(row: dict[str, Any]) -> str | None:
    """Reason string when a pooled row lost shards; None when it is complete."""
    if not POOLED_REQUIRE_COMPLETE_FLEET:
        return None
    parsed = row.get("parsed")
    launched = row.get("shards")
    if not isinstance(parsed, int) or not isinstance(launched, int):
        return None
    if parsed >= launched:
        return None
    reasons = row.get("shard_loss_reasons")
    detail = ""
    if isinstance(reasons, list) and reasons:
        detail = " [%s]" % ", ".join(str(x) for x in reasons)
    return (
        "incomplete fleet: %d of %d shard(s) produced no result%s; the %d survivors "
        "are not the fleet this row claims" % (launched - parsed, launched, detail, parsed)
    )


def _parse_ts(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        d = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def load_ship_snapshot() -> GateSnapshot | None:
    """Authoritative snapshot for ship: pooled focus + POOLED Arch overall + POOLED Iono.

    Arch ship authority is the pooled multi-shard `meta` mean, not dist/best_gate.json
    (a max-latch, see ARCH_POOLED_* above). The latch is still carried in raw for the
    board, labelled as the optimistic upper bound it is.

    Iono ship authority is the pooled multi-shard real_iono lower bound, not the n=320
    focus pool that reads PASS on 7.6% of ticks at a true ~51pp (see IONO_POOLED_*).
    The focus reading is kept in raw as a variance/liveness diagnostic only.
    """
    reset_feed_cache()  # one fresh read per snapshot; all four floors see the same bytes
    snap = load_focus_pooled() or load_focus_latest()
    if snap is None:
        return None
    iono_focus = snap.iono
    iono_pooled = load_pooled_iono()
    snap.raw["iono_focus_pool"] = iono_focus  # diagnostic, NOT ship authority
    snap.raw["iono_pooled"] = iono_pooled
    if iono_pooled is not None and iono_pooled.get("floor_value") is not None:
        snap.iono = iono_pooled["floor_value"]
        snap.raw["iono_source"] = (
            "pooled:%s n=%s config=default %s=%.2f (mean %.2f ± %.2f)"
            % (
                iono_pooled.get("label"),
                iono_pooled.get("n"),
                iono_pooled.get("estimator"),
                iono_pooled["floor_value"],
                iono_pooled["mean"],
                iono_pooled["stderr"],
            )
        )
    else:
        snap.iono = None  # fail closed: no fresh DEFAULT-CONFIG pooled real_iono evidence
        rej = (iono_pooled or {}).get("rejected") or []
        if rej:
            snap.raw["iono_source"] = (
                "none (%d fresh pooled real_iono run(s) rejected: %s)"
                % (len(rej), rej[-1].get("why"))
            )
            snap.raw["iono_pooled_rejected"] = rej
        else:
            snap.raw["iono_source"] = (
                "none (no pooled real_iono run n>=%d within %.0fh; produce one with "
                "Shard-Gate.ps1 -ClearLeverEnv -Extra @('--opponents','real_iono'))"
                % (IONO_POOLED_MIN_GAMES, IONO_POOLED_MAX_AGE_H)
            )
    pooled = load_pooled_arch_overall()
    latch = load_best_gate_wr()
    if pooled is not None and pooled.get("floor_value") is not None:
        snap.arch_overall = pooled["floor_value"]
        snap.raw["arch_source"] = (
            "pooled:%s n=%s config=default %s=%.2f (mean %.2f ± %.2f, %d shards)%s"
            % (
                pooled.get("label"),
                pooled.get("n"),
                pooled.get("estimator"),
                pooled["floor_value"],
                pooled["mean"],
                float(pooled.get("stderr") or 0.0),
                int(pooled.get("shards") or 0),
                pooled.get("pool_note") or "",
            )
        )
        snap.raw["arch_pooled"] = pooled
    else:
        snap.arch_overall = None  # fail closed: no fresh DEFAULT-CONFIG pooled evidence
        rej = (pooled or {}).get("rejected_nondefault") or []
        if rej:
            snap.raw["arch_source"] = (
                "none (%d fresh pooled meta run(s) rejected: %s)" % (len(rej), rej[-1].get("why"))
            )
            snap.raw["arch_pooled_rejected"] = rej
        else:
            snap.raw["arch_source"] = "none (no pooled meta run within %.0fh)" % ARCH_POOLED_MAX_AGE_H
    snap.raw["arch_best_gate_latch"] = latch  # max-latch, NOT ship authority

    # ── crustle_min and dual: same treatment, r12 re-pin event (see CRUSTLE_POOLED_*)
    # Keep the focus readings in raw as liveness/variance diagnostics, exactly as iono
    # does, so the board can still show the daemon is alive while the FLOOR comes from
    # a provably-default, provably-current, lower-bounded pooled fleet.
    snap.raw["crustle_focus_pool"] = {
        "flg": snap.crustle_flg,
        "majkel": snap.crustle_majkel,
        "min_of_means": snap.crustle_min,
    }
    snap.raw["dual_focus_pool"] = snap.dual_overall
    crustle_pooled = load_pooled_crustle_min()
    snap.raw["crustle_pooled"] = crustle_pooled
    if crustle_pooled is not None and crustle_pooled.get("floor_value") is not None:
        snap.crustle_min = crustle_pooled["floor_value"]
        # Per-opponent means for the board; the FLOOR is crustle_min, and
        # crustle_floor_value() prefers it, so these stay display-only.
        per = crustle_pooled.get("per_opponent") or {}
        for opp, key in (
            ("meta_crustle_flg", "crustle_flg"),
            ("meta_crustle_majkel", "crustle_majkel"),
        ):
            if opp in per:
                setattr(snap, key, per[opp]["mean"])
        snap.raw["crustle_source"] = (
            "pooled:%s n=%s config=default %s=%.2f (binding %s, mean %.2f ± %.2f, %d shards)"
            % (
                crustle_pooled.get("label"),
                crustle_pooled.get("n"),
                crustle_pooled.get("estimator"),
                crustle_pooled["floor_value"],
                crustle_pooled.get("binding_opponent"),
                crustle_pooled["mean"],
                float(crustle_pooled.get("stderr") or 0.0),
                int(crustle_pooled.get("shards") or 0),
            )
        )
    else:
        # fail closed: crustle_floor_value() falls back to min(flg, majkel), so BOTH
        # per-opponent fields must be cleared too or the focus numbers would silently
        # keep gating the ship after the pooled authority went away.
        snap.crustle_min = None
        snap.crustle_flg = None
        snap.crustle_majkel = None
        miss = (crustle_pooled or {}).get("missing") or list(CRUSTLE_POOLED_OPPONENTS)
        rej = (crustle_pooled or {}).get("rejected") or []
        snap.raw["crustle_source"] = (
            "none (no qualifying pooled run for %s%s; produce one per opponent with "
            "Shard-Gate.ps1 -ClearLeverEnv -Shards 8 -Extra @('--opponents','<opp>'))"
            % (
                ", ".join(miss),
                (" — last rejection: %s" % rej[-1].get("why")) if rej else "",
            )
        )
    dual_pooled = load_pooled_dual()
    snap.raw["dual_pooled"] = dual_pooled
    if dual_pooled is not None and dual_pooled.get("floor_value") is not None:
        snap.dual_overall = dual_pooled["floor_value"]
        snap.raw["dual_source"] = (
            "pooled:%s n=%s config=default %s=%.2f (mean %.2f ± %.2f, %d shards)"
            % (
                dual_pooled.get("label"),
                dual_pooled.get("n"),
                dual_pooled.get("estimator"),
                dual_pooled["floor_value"],
                dual_pooled["mean"],
                float(dual_pooled.get("stderr") or 0.0),
                int(dual_pooled.get("shards") or 0),
            )
        )
    else:
        snap.dual_overall = None  # fail closed
        rej = (dual_pooled or {}).get("rejected") or []
        snap.raw["dual_source"] = (
            "none (no pooled %s-suite run n>=%d within %.0fh%s; produce one with "
            "Shard-Gate.ps1 -ClearLeverEnv -Shards 8 -Suite dual)"
            % (
                DUAL_POOLED_SUITE,
                DUAL_POOLED_MIN_GAMES,
                DUAL_POOLED_MAX_AGE_H,
                (" — last rejection: %s" % rej[-1].get("why")) if rej else "",
            )
        )
    # Defect 13: a floor that is dark because the FEED could not be opened must never
    # read as "your evidence expired". Same closed decision, honest reason — a lane
    # that sees this must NOT spend a fleet re-lighting a floor that was never dark.
    ferr = feed_error()
    if ferr:
        snap.raw["feed_unreadable"] = ferr
        for key in ("arch_source", "iono_source", "crustle_source", "dual_source"):
            if str(snap.raw.get(key) or "").startswith("none"):
                snap.raw[key] = "FEED UNREADABLE — %s (NOT stale evidence; do not re-run fleets)" % ferr
    # Defect 16: LAST thing before the snapshot leaves this module. Every floor above is
    # now fixed, so anything that changes one of them from here on is a caller, not an
    # estimator — and evaluate_ship will say so by name instead of quoting the new number.
    return seal_floor_fields(snap)


def load_best_gate_wr() -> float | None:
    p = DIST / "best_gate.json"
    if not p.exists():
        return None
    try:
        return float(json.loads(p.read_text(encoding="utf-8")).get("wr"))
    except Exception:
        return None


def pass_fail(val: float | None, thr: float) -> str:
    if val is None:
        return "—"
    mark = "PASS" if val >= thr else "FAIL"
    return f"{val:.1f}% {mark} (need ≥{thr:.0f}%)"


def format_board(
    *,
    snap: GateSnapshot | None,
    verdict: ShipVerdict | None,
    submits: int,
    processes: dict[str, Any],
    public_mu: dict[str, Any] | None = None,
    decision_line: str = "",
) -> str:
    now_u = utc_now().strftime("%Y-%m-%d %H:%M:%S UTC")
    now_l = datetime.now().strftime("%Y-%m-%d %H:%M:%S local")
    rem = max(0, MAX_SUBMITS_UTC_DAY - submits)
    _bl_prov = baseline_provenance()
    dual_base = float(_bl_prov["value"])
    arch_loop = load_best_gate_wr()

    iono = snap.iono if snap else None
    flg = snap.crustle_flg if snap else None
    maj = snap.crustle_majkel if snap else None
    crust = snap.crustle_floor_value() if snap else None
    dual = snap.dual_overall if snap else None
    # Never fall back to the best_gate.json max-latch for the arch floor row: with no
    # snapshot there is no pooled evidence, and "—" is the honest reading.
    arch = snap.arch_overall if snap else None

    v_dec = verdict.decision if verdict else "—"
    v_why = "; ".join(verdict.reasons) if verdict and verdict.reasons else "all gates green" if verdict and verdict.ship else "—"

    mu_live = (public_mu or {}).get("live_board") or (public_mu or {}).get("latest2") or "—"
    mu_pin = (public_mu or {}).get("pin") or 1196.1
    mu_top = (public_mu or {}).get("top1") or 1198.4

    lines = [
        "# STATUS BOARD — Submission & Evaluation Director",
        "",
        f"**Updated**: {now_l} / {now_u}",
        f"**UTC day**: `{utc_day()}` · **dayroll in**: **{dayroll_eta_str()}**",
        f"**Canonical**: `<WORKSPACE>\\kaggle_pokemon`",
        "",
        "## 1. CAP / Submit",
        "",
        f"| Item | Value |",
        f"|------|-------|",
        f"| Submits today (UTC) | **{submits}/{MAX_SUBMITS_UTC_DAY}** |",
        f"| Remaining | **{rem}** |",
        f"| Board keeps | latest **{ACTIVE_ON_BOARD}** |",
        f"| Auto Dra/Alak | **BLOCKED** |",
        f"| Primary | **{PRIMARY_ID}** |",
        f"| Ship decision | **{v_dec}** |",
        "",
        "## 2. Local gates (ship floors)",
        "",
        f"| Gate | Current (ship=pool) | Floor | Status |",
        f"|------|---------|-------|--------|",
        f"| Arch overall | {arch if arch is not None else '—'} | ≥{SHIP_ARCH_OVERALL:.0f}% | {pass_fail(arch if isinstance(arch, (int, float)) else None, SHIP_ARCH_OVERALL)} |",
        f"| Iono | {iono if iono is not None else '—'} | ≥{SHIP_IONO:.0f}% | {pass_fail(iono, SHIP_IONO)} |",
        f"| Crustle min (flg/majkel) | {crust if crust is not None else '—'} | ≥{SHIP_CRUSTLE_MIN:.0f}% | {pass_fail(crust, SHIP_CRUSTLE_MIN)} |",
        f"| flg Crustle | {flg if flg is not None else '—'} | (component) | — |",
        f"| majkel Crustle | {maj if maj is not None else '—'} | (component) | — |",
        f"| dual overall | {dual if dual is not None else '—'} | ≥max({SHIP_DUAL_FLOOR:.0f}, baseline {dual_base:.1f}) | {pass_fail(dual, max(SHIP_DUAL_FLOOR, dual_base))} |",
        f"| loop best_gate.json | {arch_loop if arch_loop is not None else '—'} | scout/deepen | max-latch, NOT ship authority |",
        f"| arch ship source | {(snap.raw.get('arch_source') if snap else '—')} | pooled `{ARCH_POOLED_SUITE}` n≥{ARCH_POOLED_MIN_GAMES}, ≥{ARCH_POOLED_MIN_SHARDS} shards, t-LCB, build_fp == on-disk brain | fails closed if stale or if the brain was edited after the fleet |",
        f"| iono ship source | {(snap.raw.get('iono_source') if snap else '—')} | pooled `{IONO_POOLED_OPPONENT}` n≥{IONO_POOLED_MIN_GAMES} | fails closed if stale |",
        f"| iono focus pool (diagnostic) | {(snap.raw.get('iono_focus_pool') if snap else '—')} | — | n=320, se≈2.8pp, reads ≥55 on 7.6% of ticks at true ~51 — NOT ship authority |",
        f"| crustle_min estimator | min(mean_flg, mean_majkel) | — | mean-of-cycle-mins = {(snap.raw.get('crustle_mean_of_cycle_mins') if snap else None)} (Jensen-biased low) |",
        f"| dual ratchet provenance | {_bl_prov.get('status')} | estimator `{BASELINE_ESTIMATOR}` + pooled arch auth | {_bl_prov.get('note')} |",
        f"| snapshot source | {(snap.source if snap else '—')} | pool_n={FOCUS_POOL_N} | ship uses pool mean |",
        "",
        f"**Hold reasons**: {v_why}",
        "",
        "## 3. Public μ / ladder",
        "",
        f"| Item | Value |",
        f"|------|-------|",
        f"| Live board (latest-2) | {mu_live} |",
        f"| Hist pin | **{mu_pin}** |",
        f"| Top1 target | **{mu_top}** |",
        f"| Gap to pin | see submissions |",
        "",
        "## 4. Process health",
        "",
        f"| Process | Status |",
        f"|---------|--------|",
    ]
    for name, st in processes.items():
        lines.append(f"| {name} | {st} |")
    lines.extend(
        [
            "",
            "## 5. Executable decision",
            "",
            decision_line or _default_decision(submits, rem, verdict, iono, crust, dual, arch),
            "",
            "## 6. Rules lock",
            "",
            "1. Hard CAP **5/UTC-day** — never force past cap.",
            "2. Wait **UTC dayroll** before any new ship when CAP full.",
            "3. **Never auto-submit** Dragapult / Alakazam.",
            "4. Local-only strengthen while CAP full or gates red.",
            "5. Any local regression → **rollback + log** (`recordings/metrics/regression_log.jsonl`).",
            "6. Ship only when **all** floors green AND dual ≥ rolling baseline.",
            "",
        ]
    )
    lines.extend(_fleet_lanes_lines())
    return "\n".join(lines)


# The board is fully regenerated on every run, so any hand-written Fleet-lanes
# section used to be clobbered. Workers own fleet\state\FLEET_LANES.md instead
# and it gets inlined here.
FLEET_LANES_MD = ROOT.parent / "fleet" / "state" / "FLEET_LANES.md"


def _fleet_lanes_lines() -> list[str]:
    try:
        body = FLEET_LANES_MD.read_text(encoding="utf-8").strip()
    except OSError:
        return []
    if not body:
        return []
    return ["", "## 7. Fleet lanes", "", body, ""]


def _default_decision(
    submits: int,
    rem: int,
    verdict: ShipVerdict | None,
    iono: float | None,
    crust: float | None,
    dual: float | None,
    arch: float | None,
) -> str:
    if rem <= 0:
        return (
            f"**NO SUBMIT** — CAP full {submits}/{MAX_SUBMITS_UTC_DAY}. "
            f"Wait dayroll ({dayroll_eta_str()}). "
            f"Local focus: push Iono→≥{SHIP_IONO:.0f}% (now {iono}), "
            f"hold Crustle≥{SHIP_CRUSTLE_MIN:.0f}% (now {crust}), "
            f"Arch dual≥{SHIP_ARCH_OVERALL:.0f}% (now {arch}/{dual}). "
            f"**Do not** ship Dra/Alak. **Do not** re-wire light Iono stack."
        )
    if verdict and verdict.ship:
        return (
            f"**SHIP ELIGIBLE** — all floors green. Package Arch only; "
            f"1 slot; message must cite iono/crustle/dual. Soft: prefer first slot primary."
        )
    return (
        f"**HOLD** — remaining={rem} but gates red: "
        f"{'; '.join(verdict.reasons) if verdict else 'no snapshot'}. "
        f"Continue local A/B (single lever); no CAP burn."
    )


def write_board(
    *,
    snap: GateSnapshot | None,
    verdict: ShipVerdict | None,
    submits: int,
    processes: dict[str, Any],
    public_mu: dict[str, Any] | None = None,
    decision_line: str = "",
) -> Path:
    text = format_board(
        snap=snap,
        verdict=verdict,
        submits=submits,
        processes=processes,
        public_mu=public_mu,
        decision_line=decision_line,
    )
    BOARD_MD.parent.mkdir(parents=True, exist_ok=True)
    BOARD_MD.write_text(text, encoding="utf-8")
    METRICS.mkdir(parents=True, exist_ok=True)
    payload = {
        "ts": utc_now().isoformat(timespec="seconds"),
        "utc_day": utc_day(),
        "dayroll_sec": seconds_to_utc_dayroll(),
        "submits": submits,
        "remaining": max(0, MAX_SUBMITS_UTC_DAY - submits),
        "snapshot": asdict(snap) if snap else None,
        "verdict": {
            "ship": verdict.ship if verdict else False,
            "decision": verdict.decision if verdict else None,
            "reasons": verdict.reasons if verdict else [],
            "thresholds": verdict.thresholds if verdict else {},
            "dual_baseline": verdict.dual_baseline if verdict else load_dual_baseline(),
        }
        if verdict
        else None,
        "processes": processes,
        "public_mu": public_mu,
    }
    BOARD_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return BOARD_MD


LIVE_MU_JSON = ROOT / "report" / "meta" / "our_submissions_live.json"
LIVE_MU_MAX_AGE_H = 3.0


def load_public_mu() -> dict[str, Any]:
    """Live latest-2 μ from the cached Kaggle submissions read, stamped with its age.

    The board used to hard-code `648.4 / 699.7`. That reading was 19h old AND described
    submissions that had already been evicted from the pool (the real latest-2 are the
    00:07Z refs). A stale μ silently poisons the one decision it feeds — "is the agent in
    the pool weaker than the R7 spine, and should I reship?" — so an old reading is
    labelled STALE rather than presented as current, and a missing one reads "—".
    """
    out: dict[str, Any] = {"pin": 1196.1, "top1": 1198.4, "live_board": "—"}
    try:
        data = json.loads(LIVE_MU_JSON.read_text(encoding="utf-8"))
    except Exception:
        return out
    for k in ("pin", "top1"):
        if isinstance(data.get(k), (int, float)):
            out[k] = float(data[k])
    board = data.get("live_board") or "—"
    ts = _parse_ts(data.get("as_of"))
    if not data.get("latest2"):
        out["live_board"] = "— (reader returned no rows; refresh director_dashboard)"
        return out
    if ts is None:
        out["live_board"] = f"{board} (unknown age)"
        return out
    age_h = (utc_now() - ts).total_seconds() / 3600.0
    stale = " **STALE**" if age_h > LIVE_MU_MAX_AGE_H else ""
    out["live_board"] = f"{board} (as_of {ts.strftime('%H:%MZ')}, {age_h:.1f}h ago{stale})"
    return out


if __name__ == "__main__":
    import sys

    # Cross-check hook for the PowerShell side. `Get-FleetBuildFingerprint` in
    # fleet\Fleet-Common.ps1 must print the same string; if the two ever diverge the
    # arch floor goes to None (fail closed) and this is how you see it in one line.
    if "--print-build-fp" in sys.argv:
        print(live_build_fp() or "unavailable")
        raise SystemExit(0)
    if "--print-instr-fp" in sys.argv:
        print(live_instrument_fp() or "unavailable")
        raise SystemExit(0)

    # r18 floor-deck pin. `--instrument-pin` is read-only; `--repin-instrument` is
    # the deliberate director act that promotes the live decks to the definition.
    if "--instrument-pin" in sys.argv:
        pin = instrument_pin()
        drift = instrument_pin_drift()
        print(
            json.dumps(
                {
                    "pin_path": str(PINNED_INSTRUMENT_PATH),
                    "pinned": pin is not None,
                    "pinned_at": (pin or {}).get("pinned_at"),
                    "reason": (pin or {}).get("reason"),
                    "n_pinned_files": len((pin or {}).get("files") or {}),
                    "n_live_files": len(live_floor_deck_hashes()),
                    "drift": list(drift),
                    "blocks_ship": bool(instrument_pin_reasons()),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        raise SystemExit(2 if drift else 0)

    if "--repin-instrument" in sys.argv:
        i = sys.argv.index("--repin-instrument")
        reason = ""
        if "--reason" in sys.argv:
            j = sys.argv.index("--reason")
            if j + 1 < len(sys.argv):
                reason = sys.argv[j + 1]
        elif i + 1 < len(sys.argv) and not sys.argv[i + 1].startswith("--"):
            reason = sys.argv[i + 1]
        if not reason.strip():
            print(
                "refusing to re-pin without --reason: a re-pin redefines every floor,"
                " and the round-4 ruling requires it be a deliberate, recorded event",
            )
            raise SystemExit(2)
        before = instrument_pin_drift()
        payload = write_instrument_pin(reason)
        print(
            json.dumps(
                {
                    "repinned": True,
                    "resolved_drift": list(before),
                    "n_files": len(payload["files"]),
                    "instr_fp_at_pin": payload["instr_fp_at_pin"],
                    "pinned_at": payload["pinned_at"],
                    "reason": payload["reason"],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        raise SystemExit(0)

    # Operational self-check: use the same authoritative pooled snapshot and
    # UTC submission counter as the shipping path. Never write a board with a
    # hard-coded CAP value or a hard-coded μ.
    from auto_submit import submits_today

    submits = submits_today()
    snap = load_ship_snapshot() or GateSnapshot(ts_utc=utc_now().isoformat())
    v = evaluate_ship(snap, submits_today=submits)
    print(json.dumps({"snap": asdict(snap), "verdict": asdict(v)}, indent=2, ensure_ascii=False))
    p = write_board(
        snap=snap,
        verdict=v,
        submits=submits,
        processes={"self_check": "ok"},
        public_mu=load_public_mu(),
    )
    print("board ->", p)
