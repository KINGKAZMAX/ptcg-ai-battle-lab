#!/usr/bin/env python3
"""Build a research-only opening route-availability curriculum for Archaludon.

This consolidates the recent route-starvation findings into one JSONL that can
be consumed by offline samplers or small GPU priors. It is deliberately not a
runtime policy, A/B screen, package artifact, or ship authority.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
ROW_SCHEMA = "arch_opening_route_availability_curriculum_v1"

DEFAULT_TOP1_TRACE = ROOT / "recordings" / "intel" / "arch_top1_lucario_empty_bench_transition_trace_g500.json"
DEFAULT_ROUTE_DENOM = (
    ROOT
    / "recordings"
    / "intel"
    / "arch_top1_lucario_empty_bench_route_starvation_denominator_g500_20260809.json"
)
DEFAULT_WEAK4_TRACE = (
    ROOT
    / "recordings"
    / "intel"
    / "arch_weak4_pre_ready_trace_mine_currentbc53_allweak4_g400_s20260831_20260809.json"
)
DEFAULT_WEAK4_ROUTE_BODY = ROOT / "recordings" / "intel" / "arch_weak4_route_body_denominator_20260809.json"
DEFAULT_CURRENT_META = ROOT / "recordings" / "intel" / "arch_current_meta_loss_census_current_meta_weak4_g40_20260809.json"
DEFAULT_PRIOR_MISS = ROOT / "recordings" / "intel" / "arch_replay_curriculum_prior_miss_mine_20260809.json"

DEFAULT_OUT_JSONL = ROOT / "recordings" / "imitation" / "arch_route_availability_curriculum_20260809.jsonl"
DEFAULT_OUT_JSON = ROOT / "recordings" / "intel" / "arch_route_availability_curriculum_20260809.summary.json"
DEFAULT_OUT_MD = ROOT / "recordings" / "intel" / "arch_route_availability_curriculum_20260809.md"
DEFAULT_OUT_SCHEMA = ROOT / "recordings" / "intel" / "arch_route_availability_source_schema_20260809.json"
DEFAULT_REPORT = ROOT / "report" / "CODEX_ARCH_ROUTE_AVAILABILITY_CURRICULUM_20260809.md"


def _resolve(path_text: str | Path) -> Path:
    path = Path(path_text)
    return path if path.is_absolute() else ROOT / path


def _rel(path_text: str | Path) -> str:
    path = _resolve(path_text)
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _boundary() -> dict[str, bool]:
    return {
        "research_only": True,
        "exact_eligible": False,
        "ship_authority": False,
        "runtime_edited": False,
        "deck_files_edited": False,
        "registry_edited": False,
        "package_edited": False,
        "director_floor_edited": False,
        "submit_state_changed": False,
    }


def _score(option: dict[str, Any] | None) -> int:
    if option is None:
        return -999999
    value = option.get("score")
    if value is None:
        return -999999
    try:
        return int(value)
    except (TypeError, ValueError):
        return -999999


def _family(option: dict[str, Any] | None) -> str:
    if option is None:
        return "none"
    typ = str(option.get("type") or "").upper()
    cid = option.get("card_id")
    label = str(option.get("label") or "").casefold()
    if typ == "ATTACK":
        return "attack"
    if typ == "ATTACH":
        return "cape_attach" if cid == 1159 or "cape" in label else "attach"
    if typ == "EVOLVE":
        return "evolve"
    if typ == "RETREAT":
        return "retreat"
    if typ == "END":
        return "end"
    if typ == "PLAY":
        return {
            57: "bench_basic",
            169: "bench_basic",
            1097: "night_stretcher",
            1121: "ultra_ball",
            1122: "pokegear",
            1152: "poke_pad",
            1159: "cape_play",
            1182: "boss",
            1185: "explorer",
            1227: "lillie",
            1244: "fml",
        }.get(cid, f"play_{cid}")
    return typ.casefold() or "unknown"


def _best_positive_constructive(options: list[dict[str, Any]]) -> dict[str, Any] | None:
    constructive = {
        "bench_basic",
        "ultra_ball",
        "pokegear",
        "poke_pad",
        "explorer",
        "lillie",
        "night_stretcher",
        "fml",
        "cape_attach",
        "cape_play",
        "boss",
        "evolve",
        "attack",
    }
    candidates = [
        option
        for option in options
        if not option.get("chosen") and _family(option) in constructive and _score(option) > 0
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda option: (_score(option), -int(option.get("idx") or 0)))


def _wr(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    wins = sum(1 for row in rows if row.get("won"))
    p = wins / n if n else 0.0
    return {
        "games": n,
        "wins": wins,
        "losses": n - wins,
        "wr_pct": 100.0 * p,
        "se_pct": 100.0 * math.sqrt(max(p * (1.0 - p), 1e-9) / n) if n else 0.0,
    }


def _fmt_wr(row: dict[str, Any]) -> str:
    return f"{row['wins']}/{row['games']} = {row['wr_pct']:.2f}% +/- {row['se_pct']:.2f}"


def _route_label(first_route_ready: Any, first_attacker_ready: Any) -> str:
    route = None if first_route_ready is None else int(first_route_ready)
    attacker = None if first_attacker_ready is None else int(first_attacker_ready)
    if route is None and attacker is None:
        return "route_never_attacker_never"
    if attacker is None:
        return "attacker_never"
    if route is None:
        return "route_never"
    if route <= 4 and attacker <= 4:
        return "route_ready_t0_4_attacker_ready_t0_4"
    if route <= 4 and attacker > 4:
        return "route_ready_t0_4_attacker_late"
    if route > 4 and attacker > 4:
        return "route_late_attacker_late"
    return "mixed_route"


def _weak4_route_weight(row: dict[str, Any], route_body_keys: set[tuple[str, int]]) -> float:
    game_idx = int(row.get("game_idx") or -1)
    key = (str(row.get("opponent") or ""), game_idx)
    won = bool(row.get("won"))
    label = _route_label(row.get("first_route_ready"), row.get("first_attacker_ready"))
    if key in route_body_keys:
        return 10.0
    if not won and label in {"route_never_attacker_never", "attacker_never"}:
        return 8.0
    if not won and "late" in label:
        return 5.0
    if won and label == "route_ready_t0_4_attacker_ready_t0_4":
        return 1.0
    return 2.0


def _weak4_target_bucket(label: str, is_route_body: bool) -> str:
    if is_route_body:
        return "route_starved"
    if label in {
        "route_never_engine_unseen",
        "route_never_attacker_never",
        "route_never",
        "attacker_never",
        "route_late_attacker_late",
        "mixed_route",
    }:
        return "route_starved"
    return "route_available"


def _first_event(row: dict[str, Any]) -> dict[str, Any] | None:
    events = row.get("events") or []
    return events[0] if events else None


def _compact_hand(hand: dict[str, Any] | None) -> dict[str, Any]:
    return {
        key: int(value)
        for key, value in (hand or {}).items()
        if isinstance(value, (int, float)) and value
    }


def _weak4_rows(weak4_trace: dict[str, Any], route_body: dict[str, Any], source: Path) -> list[dict[str, Any]]:
    route_body_keys = {
        (str(row.get("opponent") or ""), int(row.get("game_idx") or -1))
        for row in route_body.get("examples") or []
    }
    out: list[dict[str, Any]] = []
    for row in weak4_trace.get("rows") or []:
        first = _first_event(row) or {}
        legal = first.get("legal") or {}
        board = first.get("board") or {}
        active = board.get("active") or {}
        first_route_ready = row.get("first_route_ready")
        first_attacker_ready = row.get("first_attacker_ready")
        label = _route_label(first_route_ready, first_attacker_ready)
        game_idx = int(row.get("game_idx") or -1)
        is_route_body = (str(row.get("opponent") or ""), game_idx) in route_body_keys
        out.append(
            {
                "schema": ROW_SCHEMA,
                "record_type": "weak4_route_game",
                "source": _rel(source),
                "game_id": game_idx,
                "opponent": row.get("opponent"),
                "won": bool(row.get("won")),
                "result": row.get("result"),
                "result_reason": row.get("reason"),
                "label": "route_never_engine_unseen" if is_route_body else label,
                "route_label": label,
                "target_bucket": _weak4_target_bucket(label, is_route_body),
                "turn": first.get("turn"),
                "first_route_ready": first_route_ready,
                "first_attacker_ready": first_attacker_ready,
                "features": sorted(set(row.get("features") or []))[:80],
                "opening": {
                    "chosen": first.get("chosen_label"),
                    "active_id": active.get("id"),
                    "active_label": active.get("label"),
                    "active_energy": active.get("energy"),
                    "line_count": board.get("line_count"),
                    "line_energy_max": board.get("line_energy_max"),
                    "duraludon_in_play": board.get("duraludon_in_play"),
                    "arch_ex_in_play": board.get("arch_ex_in_play"),
                    "energy_attached": board.get("energy_attached"),
                    "engine_play_legal": bool(legal.get("engine_play")),
                    "route_candidate_legal": bool(legal.get("candidate_kinds")),
                    "line_attach_legal": bool(legal.get("metal_attach")),
                    "body_play_legal": bool(legal.get("body_play")),
                    "arch_evolve_legal": bool(legal.get("arch_evolve")),
                    "hand": _compact_hand(first.get("hand")),
                },
                "sample_weight": _weak4_route_weight(row, route_body_keys),
                "boundary": _boundary(),
            }
        )
    return out


def _matches_top1_route_starvation(event_index: int, event: dict[str, Any]) -> bool:
    chosen = event.get("chosen_best") or {}
    facts = event.get("facts") or {}
    snap = event.get("snapshot") or {}
    return (
        event_index == 0
        and int(event.get("turn") or 0) == 2
        and facts.get("engine_play_legal") is False
        and not (snap.get("bench") or [])
        and str(chosen.get("type") or "").upper() == "ATTACH"
        and chosen.get("card_id") == 8
    )


def _route_denominator_rows(route_denominator: dict[str, Any], source: Path) -> list[dict[str, Any]]:
    if not route_denominator:
        return []
    screen = route_denominator.get("screen") or {}
    screen_name = str(screen.get("name") or "first_t2_engine_not_legal_attach8")
    examples = []
    for row in route_denominator.get("examples") or []:
        chosen = row.get("chosen") or {}
        active = row.get("active") or {}
        opp_active = row.get("opp_active") or {}
        best_non_attach = row.get("best_non_attach") or {}
        examples.append(
            {
                "game_index": row.get("game_index"),
                "event_index": row.get("event_index"),
                "seed": row.get("seed"),
                "won": row.get("won"),
                "result": row.get("result"),
                "result_reason": row.get("result_reason"),
                "turn": row.get("turn"),
                "chosen": {
                    "family": chosen.get("family"),
                    "card_id": chosen.get("card_id"),
                    "score": chosen.get("score"),
                    "target_id": chosen.get("target_id"),
                    "target_label": chosen.get("target_label"),
                },
                "active": {
                    "id": active.get("id"),
                    "hp": active.get("hp"),
                    "energy": active.get("energy"),
                },
                "opp_active": {
                    "id": opp_active.get("id"),
                    "hp": opp_active.get("hp"),
                    "energy": opp_active.get("energy"),
                },
                "legal_families": row.get("legal_families"),
                "positive_constructive_options": row.get("positive_constructive_options"),
                "best_non_attach": {
                    "family": best_non_attach.get("family"),
                    "score": best_non_attach.get("score"),
                },
            }
        )
    return [
        {
            "schema": ROW_SCHEMA,
            "record_type": "top1_route_starvation_denominator",
            "source": _rel(source),
            "label": screen_name,
            "target_bucket": "route_starved",
            "aggregate": {
                "source_games": route_denominator.get("source_games"),
                "predicate": screen.get("predicate") or {},
                "overall": screen.get("overall") or {},
                "complement": screen.get("complement") or {},
                "positive_constructive_alt_games": screen.get("positive_constructive_alt_games"),
                "best_non_attach_families": screen.get("best_non_attach_families") or {},
                "by_target_id": route_denominator.get("by_target_id") or {},
                "by_active_id": route_denominator.get("by_active_id") or {},
                "by_opp_active_id": route_denominator.get("by_opp_active_id") or {},
                "by_result_reason": route_denominator.get("by_result_reason") or {},
                "decision": route_denominator.get("decision") or {},
                "safety": route_denominator.get("safety") or {},
                "examples": examples,
            },
            "sample_weight": float((screen.get("overall") or {}).get("games") or len(examples) or 1),
            "boundary": _boundary(),
        }
    ]


def _top1_rows(top1_trace: dict[str, Any], source: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for game_row in top1_trace.get("rows") or []:
        events = game_row.get("events") or []
        if not events:
            continue
        event = events[0]
        options = list(event.get("options") or [])
        chosen = event.get("chosen_best") or {}
        target = chosen.get("target") or {}
        snap = event.get("snapshot") or {}
        active = snap.get("active") or {}
        opp_active = snap.get("opp_active") or {}
        best_alt = _best_positive_constructive(options)
        route_starved = _matches_top1_route_starvation(0, event)
        flags = event.get("flags") or {}
        facts = event.get("facts") or {}
        out.append(
            {
                "schema": ROW_SCHEMA,
                "record_type": "top1_empty_bench_first_event",
                "source": _rel(source),
                "game_id": game_row.get("game_index"),
                "opponent": "top1_majkel_lucario_current_20260809",
                "won": bool(game_row.get("won")),
                "result": game_row.get("result"),
                "result_reason": game_row.get("result_reason"),
                "label": "first_t2_engine_not_legal_attach8" if route_starved else "empty_bench_first_event",
                "target_bucket": "route_starved" if route_starved else "empty_bench_context",
                "turn": event.get("turn"),
                "features": sorted(set(game_row.get("features") or []) | set(event.get("features") or [])),
                "opening": {
                    "chosen_family": _family(chosen),
                    "chosen_card_id": chosen.get("card_id"),
                    "chosen_attack_id": chosen.get("attack_id"),
                    "chosen_score": chosen.get("score"),
                    "chosen_target_id": target.get("id"),
                    "chosen_target_label": target.get("label"),
                    "active_id": active.get("id"),
                    "active_label": active.get("label"),
                    "active_energy": active.get("energy"),
                    "opp_active_id": opp_active.get("id"),
                    "opp_active_label": opp_active.get("label"),
                    "engine_play_legal": facts.get("engine_play_legal"),
                    "attack_legal": flags.get("attack_legal"),
                    "direct_basic_play_legal": flags.get("direct_basic_play_legal"),
                    "body_search_legal": flags.get("body_search_legal"),
                    "best_positive_alt_family": _family(best_alt),
                    "best_positive_alt_score": None if best_alt is None else best_alt.get("score"),
                    "positive_constructive_alt": best_alt is not None,
                },
                "sample_weight": 12.0 if route_starved else 2.0 if not game_row.get("won") else 1.0,
                "boundary": _boundary(),
            }
        )
    return out


def _current_meta_rows(current_meta: dict[str, Any], source: Path) -> list[dict[str, Any]]:
    out = []
    for row in current_meta.get("route_classes") or []:
        wr = row.get("wr") or {}
        route_class = str(row.get("route_class") or "")
        out.append(
            {
                "schema": ROW_SCHEMA,
                "record_type": "current_meta_route_class",
                "source": _rel(source),
                "label": route_class,
                "target_bucket": "route_available" if "clean" in route_class else "route_risk",
                "aggregate": {
                    "wr": wr,
                    "loss_buckets": row.get("loss_buckets") or {},
                },
                "sample_weight": 6.0 if "never" in route_class or "late" in route_class else 1.0,
                "boundary": _boundary(),
            }
        )
    for row in current_meta.get("feature_lifts") or []:
        feature = str(row.get("feature") or "")
        if "ready" not in feature and "route" not in feature:
            continue
        out.append(
            {
                "schema": ROW_SCHEMA,
                "record_type": "current_meta_feature_lift",
                "source": _rel(source),
                "label": feature,
                "target_bucket": "route_risk",
                "aggregate": {
                    "yes": row.get("yes"),
                    "complement": row.get("complement"),
                    "delta_vs_complement_pp": row.get("delta_vs_complement_pp"),
                    "loss_share_pct": row.get("loss_share_pct"),
                    "loss_buckets": row.get("loss_buckets") or {},
                },
                "sample_weight": 5.0,
                "boundary": _boundary(),
            }
        )
    return out


def _prior_shadow_rows(prior_miss: dict[str, Any], source: Path) -> list[dict[str, Any]]:
    out = []
    result = prior_miss.get("result") or {}
    for row in result.get("candidates") or []:
        decision = str(row.get("decision") or row.get("verdict") or row.get("status") or "")
        key = str(row.get("key") or "")
        explicit_shadow = (
            "PUBLIC_BC_ARCH_COMPAT_SHADOW_ONLY" in decision
            or "PUBLIC_BC_ARCH_COMPAT_SHADOW_ONLY" in key
        )
        arch_bc_shadow = (
            row.get("record_type") == "bc_decision"
            and row.get("arch_applicable_predicted") is True
            and row.get("arch_applicable_chosen") is True
        )
        if not (explicit_shadow and arch_bc_shadow):
            continue
        out.append(
            {
                "schema": ROW_SCHEMA,
                "record_type": "prior_miss_shadow",
                "source": _rel(source),
                "label": "public_bc_arch_compat_shadow",
                "target_bucket": "shadow_only",
                "aggregate": {
                    "context": row.get("context"),
                    "predicted_key": row.get("predicted_key"),
                    "chosen_key": row.get("chosen_key"),
                    "miss_rows": row.get("miss_rows"),
                    "miss_weight": row.get("miss_weight"),
                    "avg_gap": row.get("avg_gap"),
                    "decision": decision,
                    "denominators": row.get("denominators"),
                },
                "sample_weight": 1.5,
                "boundary": _boundary(),
            }
        )
    return out


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def _source_schema(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "schema": "arch_route_availability_source_schema_v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "row_schema": ROW_SCHEMA,
        "inputs": {
            "top1_trace": {
                "path": _rel(args.top1_trace),
                "row_fields": [
                    "game_index",
                    "seed",
                    "won",
                    "result",
                    "result_reason",
                    "features",
                    "events[].turn",
                    "events[].context",
                    "events[].chosen_best",
                    "events[].facts.engine_play_legal",
                    "events[].flags",
                    "events[].snapshot",
                    "events[].options",
                ],
            },
            "route_denominator": {
                "path": _rel(args.route_denominator),
                "row_fields": [
                    "screen.name",
                    "screen.predicate",
                    "screen.overall",
                    "screen.complement",
                    "screen.positive_constructive_alt_games",
                    "screen.best_non_attach_families",
                    "examples[].chosen",
                    "examples[].active",
                    "examples[].opp_active",
                    "examples[].legal_families",
                    "examples[].best_non_attach",
                ],
            },
            "weak4_trace": {
                "path": _rel(args.weak4_trace),
                "row_fields": [
                    "opponent",
                    "game_idx",
                    "won",
                    "result",
                    "reason",
                    "first_route_ready",
                    "first_attacker_ready",
                    "features",
                    "events[].turn",
                    "events[].chosen_label",
                    "events[].board",
                    "events[].hand",
                    "events[].legal",
                ],
            },
            "weak4_route_body": {
                "path": _rel(args.weak4_route_body),
                "row_fields": [
                    "overall",
                    "route_never_engine_unseen",
                    "by_line_state",
                    "by_constructive_signature",
                    "by_opening_signature",
                    "examples[].game_idx",
                    "examples[].line_state",
                    "examples[].action_path",
                ],
            },
            "current_meta": {
                "path": _rel(args.current_meta),
                "row_fields": [
                    "overall",
                    "route_classes",
                    "feature_lifts",
                    "decision",
                    "boundary",
                ],
            },
            "prior_miss": {
                "path": _rel(args.prior_miss),
                "row_fields": [
                    "result.public_bc_arch_compat_candidate_count",
                    "result.candidates[].record_type",
                    "result.candidates[].predicted_key",
                    "result.candidates[].chosen_key",
                    "result.candidates[].arch_applicable_predicted",
                    "result.candidates[].arch_applicable_chosen",
                    "result.candidates[].decision",
                    "result.candidates[].denominators",
                ],
            },
        },
        "labels": {
            "hard_negative": [
                "first_t2_engine_not_legal_attach8",
                "route_never_engine_unseen",
                "route_never_attacker_never",
                "attacker_never",
            ],
            "positive_control": [
                "route_ready_t0_4_attacker_ready_t0_4",
                "route_ready_t0_4_attacker_late",
            ],
            "shadow_only": ["public_bc_arch_compat_shadow"],
        },
        "boundary": _boundary(),
    }


def _summary(rows: list[dict[str, Any]], args: argparse.Namespace) -> dict[str, Any]:
    by_type = Counter(str(row.get("record_type")) for row in rows)
    by_label = Counter(str(row.get("label")) for row in rows)
    by_bucket = Counter(str(row.get("target_bucket")) for row in rows)
    weight_by_bucket: Counter[str] = Counter()
    outcomes: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        bucket = str(row.get("target_bucket"))
        weight_by_bucket[bucket] += float(row.get("sample_weight") or 0.0)
        if "won" in row:
            outcomes.setdefault(bucket, []).append(row)
    return {
        "schema": "arch_route_availability_curriculum_summary_v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "inputs": {
            "top1_trace": _rel(args.top1_trace),
            "route_denominator": _rel(args.route_denominator),
            "weak4_trace": _rel(args.weak4_trace),
            "weak4_route_body": _rel(args.weak4_route_body),
            "current_meta": _rel(args.current_meta),
            "prior_miss": _rel(args.prior_miss),
        },
        "out_jsonl": _rel(args.out_jsonl),
        "out_source_schema": _rel(args.source_schema_out),
        "rows": len(rows),
        "by_type": dict(by_type.most_common()),
        "by_bucket": dict(by_bucket.most_common()),
        "top_labels": dict(by_label.most_common(30)),
        "weight_by_bucket": dict(weight_by_bucket.most_common()),
        "outcome_by_bucket": {key: _wr(value) for key, value in outcomes.items()},
        "decision": {
            "status": "ROUTE_AVAILABILITY_CURRICULUM_ONLY",
            "read": (
                "Route-starved openers are strongly loss-skewed but still lack a legal positive "
                "runtime replacement. Use for oversampling/offline priors only."
            ),
            "next": (
                "Train or mine a tiny route-availability prior that predicts opening route failure, "
                "then use it to choose one exact hand-checkable A/B candidate if a replacement denominator appears."
            ),
        },
        "boundary": _boundary(),
    }


def _render(summary: dict[str, Any]) -> str:
    lines = [
        "# Arch Route Availability Curriculum",
        "",
        f"- generated_utc: `{summary['generated_utc']}`",
        f"- jsonl: `{summary['out_jsonl']}`",
        f"- source_schema: `{summary['out_source_schema']}`",
        f"- rows: `{summary['rows']}`",
        f"- status: `{summary['decision']['status']}`",
        f"- read: {summary['decision']['read']}",
        "",
        "## Row Counts",
        "",
    ]
    for key, value in summary["by_type"].items():
        lines.append(f"- `{key}`: `{value}`")
    lines += ["", "## Buckets", ""]
    for key, value in summary["by_bucket"].items():
        weight = summary["weight_by_bucket"].get(key, 0.0)
        outcome = summary["outcome_by_bucket"].get(key)
        wr_text = "n/a" if not outcome else _fmt_wr(outcome)
        lines.append(f"- `{key}`: rows `{value}`, weight `{weight:.2f}`, WR `{wr_text}`")
    lines += ["", "## Top Labels", ""]
    for key, value in summary["top_labels"].items():
        lines.append(f"- `{key}`: `{value}`")
    lines += [
        "",
        "## Decision",
        "",
        f"- status: `{summary['decision']['status']}`",
        f"- next: {summary['decision']['next']}",
        "",
        "## Safety",
        "",
        "- Research-only curriculum. No runtime, deck, package, registry, director floor, submit counter, or Kaggle state was changed.",
        "- Negative buckets are for oversampling and prior training; they are not action replacements.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top1-trace", default=str(DEFAULT_TOP1_TRACE))
    parser.add_argument("--route-denominator", default=str(DEFAULT_ROUTE_DENOM))
    parser.add_argument("--weak4-trace", default=str(DEFAULT_WEAK4_TRACE))
    parser.add_argument("--weak4-route-body", default=str(DEFAULT_WEAK4_ROUTE_BODY))
    parser.add_argument("--current-meta", default=str(DEFAULT_CURRENT_META))
    parser.add_argument("--prior-miss", default=str(DEFAULT_PRIOR_MISS))
    parser.add_argument("--out-jsonl", default=str(DEFAULT_OUT_JSONL))
    parser.add_argument("--out-json", default=str(DEFAULT_OUT_JSON))
    parser.add_argument("--out-md", default=str(DEFAULT_OUT_MD))
    parser.add_argument("--source-schema-out", default=str(DEFAULT_OUT_SCHEMA))
    parser.add_argument("--report-out", default=str(DEFAULT_REPORT))
    args = parser.parse_args(argv)

    args.top1_trace = _resolve(args.top1_trace)
    args.route_denominator = _resolve(args.route_denominator)
    args.weak4_trace = _resolve(args.weak4_trace)
    args.weak4_route_body = _resolve(args.weak4_route_body)
    args.current_meta = _resolve(args.current_meta)
    args.prior_miss = _resolve(args.prior_miss)
    args.out_jsonl = _resolve(args.out_jsonl)
    args.out_json = _resolve(args.out_json)
    args.out_md = _resolve(args.out_md)
    args.source_schema_out = _resolve(args.source_schema_out)
    args.report_out = _resolve(args.report_out)

    rows: list[dict[str, Any]] = []
    rows.extend(_route_denominator_rows(_read_json(args.route_denominator), args.route_denominator))
    rows.extend(_top1_rows(_read_json(args.top1_trace), args.top1_trace))
    rows.extend(_weak4_rows(_read_json(args.weak4_trace), _read_json(args.weak4_route_body), args.weak4_trace))
    rows.extend(_current_meta_rows(_read_json(args.current_meta), args.current_meta))
    rows.extend(_prior_shadow_rows(_read_json(args.prior_miss), args.prior_miss))

    _write_jsonl(args.out_jsonl, rows)
    summary = _summary(rows, args)
    text = _render(summary)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.source_schema_out.parent.mkdir(parents=True, exist_ok=True)
    args.report_out.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    args.out_md.write_text(text, encoding="utf-8")
    args.source_schema_out.write_text(
        json.dumps(_source_schema(args), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    args.report_out.write_text(text, encoding="utf-8")
    print(text)
    print(
        json.dumps(
            {
                "jsonl": _rel(args.out_jsonl),
                "summary": _rel(args.out_json),
                "source_schema": _rel(args.source_schema_out),
                "report": _rel(args.report_out),
                "rows": len(rows),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
