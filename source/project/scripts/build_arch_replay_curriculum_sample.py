#!/usr/bin/env python3
"""Build a research-only JSONL sample from the Arch replay curriculum manifest.

Rows come from two sources:

* Arch-vs-Top1-Lucario empty-bench trace events, weighted by risk cohorts.
* Public top replay BC rows, deterministically sampled from local JSONL files.

The sample is for offline mining/training only. It is not exact proof and is not
runtime or submission authority.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "recordings" / "intel" / "arch_replay_curriculum_manifest_20260809.json"
DEFAULT_TRACE = ROOT / "recordings" / "intel" / "arch_top1_lucario_empty_bench_transition_trace_g500.json"
DEFAULT_OUT_JSONL = ROOT / "recordings" / "imitation" / "arch_replay_curriculum_sample_20260809.jsonl"
DEFAULT_OUT_JSON = ROOT / "recordings" / "intel" / "arch_replay_curriculum_sample_20260809.summary.json"
DEFAULT_OUT_MD = ROOT / "recordings" / "intel" / "arch_replay_curriculum_sample_20260809.md"
DEFAULT_REPORT = ROOT / "report" / "CODEX_ARCH_REPLAY_CURRICULUM_SAMPLE_20260809.md"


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
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _boundary() -> dict[str, bool]:
    return {
        "research_only": True,
        "exact_eligible": False,
        "ship_authority": False,
        "runtime_edited": False,
        "submit_state_changed": False,
    }


def _compact_option(option: dict[str, Any]) -> dict[str, Any]:
    return {
        "idx": option.get("idx"),
        "chosen": bool(option.get("chosen")),
        "type": option.get("type"),
        "card_id": option.get("card_id"),
        "attack_id": option.get("attack_id"),
        "score": option.get("score"),
        "lethal": option.get("lethal"),
        "label": option.get("label"),
    }


def _score_value(option: dict[str, Any]) -> int:
    score = option.get("score")
    if score is None:
        return -999999
    try:
        return int(score)
    except (TypeError, ValueError):
        return -999999


def _trace_tags(game_row: dict[str, Any], event: dict[str, Any]) -> list[str]:
    flags = event.get("flags") or {}
    facts = event.get("facts") or {}
    tags = ["trace", "bench_empty_seen"]
    result = game_row.get("result")
    reason = game_row.get("result_reason")
    if result == "loss":
        tags.append("loss_games")
    if result == "loss" and reason == "prize":
        tags.append("prize_loss_games")
    if result == "loss" and reason == "no_active":
        tags.append("no_active_loss_games")
    if int(event.get("turn") or 0) >= 6:
        tags.append("empty_t6_plus")
    if flags.get("active_hp_le30"):
        tags.append("active_hp_le30")
    if flags.get("lucario_ready"):
        tags.append("lucario_ready")
    if flags.get("end_taken"):
        tags.append("end_taken")
    if flags.get("attack_taken"):
        tags.append("attack_taken")
    if facts.get("engine_play_legal") is False:
        tags.append("engine_play_not_legal")
    return sorted(set(tags))


def _cohort_weights(manifest: dict[str, Any]) -> dict[str, float]:
    out = {"bench_empty_seen": 2.0}
    for row in manifest.get("trace_oversample_cohorts") or []:
        out[str(row.get("name"))] = float(row.get("oversample_weight") or 1.0)
    return out


def _sample_weight(tags: list[str], weights: dict[str, float]) -> float:
    value = 1.0
    for tag in tags:
        value = max(value, float(weights.get(tag, 1.0)))
    return value


def _trace_rows(trace_path: Path, manifest: dict[str, Any]) -> list[dict[str, Any]]:
    trace = _read_json(trace_path)
    weights = _cohort_weights(manifest)
    rows: list[dict[str, Any]] = []
    for game_row in trace.get("rows") or []:
        for event_i, event in enumerate(game_row.get("events") or []):
            tags = _trace_tags(game_row, event)
            snap = event.get("snapshot") or {}
            active = snap.get("active") or {}
            opp_active = snap.get("opp_active") or {}
            options = [_compact_option(opt) for opt in event.get("options") or []]
            selected = [opt for opt in options if opt.get("chosen")]
            candidates = [opt for opt in options if not opt.get("chosen")]
            candidates.sort(key=lambda opt: (_score_value(opt), bool(opt.get("lethal"))), reverse=True)
            rows.append(
                {
                    "schema": "arch_replay_curriculum_sample_v1",
                    "record_type": "trace_event",
                    "source": _rel(trace_path),
                    "game_index": game_row.get("game_index"),
                    "event_index": event_i,
                    "opponent": "top1_majkel_lucario_current_20260809",
                    "hero_side": game_row.get("hero_side"),
                    "result": game_row.get("result"),
                    "result_reason": game_row.get("result_reason"),
                    "won": bool(game_row.get("won")),
                    "reward": 1 if game_row.get("won") else -1,
                    "turn": event.get("turn"),
                    "matchup": snap.get("matchup"),
                    "predicate": "+".join(tags),
                    "features": tags,
                    "selected": selected,
                    "best_alternative": candidates[0] if candidates else None,
                    "options": options,
                    "sample_weight": _sample_weight(tags, weights),
                    "boundary": _boundary(),
                }
            )
    return rows


def _public_lane_by_hash(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(row.get("deck_hash")): row
        for row in manifest.get("p0_public_lanes") or []
        if row.get("deck_hash")
    }


def _compact_bc(row: dict[str, Any], source: Path, lane: dict[str, Any] | None) -> dict[str, Any]:
    board = row.get("board") or {}
    tags = ["bc", f"context:{row.get('select_context')}", f"team:{row.get('team')}"]
    if row.get("early"):
        tags.append("early")
    if lane:
        tags.append(f"lane:{lane.get('lane')}")
        tags.append(f"archetype:{lane.get('archetype')}")
    weight = 1.0
    if lane:
        weight += float(lane.get("curriculum_weight") or 0.0)
    if row.get("early"):
        weight += 0.25
    if row.get("select_context") == "MAIN":
        weight += 0.25
    return {
        "schema": "arch_replay_curriculum_sample_v1",
        "record_type": "bc_decision",
        "source": _rel(source),
        "replay": row.get("replay"),
        "episode_id": row.get("episode_id"),
        "team": row.get("team"),
        "opponent": row.get("opponent"),
        "seat": row.get("seat"),
        "reward": row.get("reward"),
        "turn": row.get("turn"),
        "select_type": row.get("select_type"),
        "select_context": row.get("select_context"),
        "deck_hash": row.get("deck_hash"),
        "lane": None if lane is None else lane.get("lane"),
        "predicate": "+".join(tags),
        "features": sorted(set(tags)),
        "board": {
            "active_id": board.get("active_id"),
            "bench_size": board.get("bench_size"),
            "opp_active_id": board.get("opp_active_id"),
            "opp_bench_size": board.get("opp_bench_size"),
            "hand_size": board.get("hand_size"),
            "supporter_played": board.get("supporter_played"),
            "energy_attached": board.get("energy_attached"),
        },
        "chosen_indices": row.get("chosen_indices") or [],
        "n_options": row.get("n_options"),
        "options": [_compact_option(opt) for opt in row.get("options") or []],
        "sample_weight": round(weight, 4),
        "boundary": _boundary(),
    }


def _load_bc_rows(
    manifest: dict[str, Any],
    *,
    max_per_source: int,
    seed: int,
    context: str,
) -> list[dict[str, Any]]:
    lane_by_hash = _public_lane_by_hash(manifest)
    rng = random.Random(seed)
    out: list[dict[str, Any]] = []
    for source_row in manifest.get("bc_inputs") or []:
        source = _resolve(source_row.get("path") or "")
        if not source.exists():
            continue
        candidates: list[dict[str, Any]] = []
        with source.open(encoding="utf-8-sig") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                if context and row.get("select_context") != context:
                    continue
                lane = lane_by_hash.get(str(row.get("deck_hash")))
                candidates.append(_compact_bc(row, source, lane))
        if len(candidates) > max_per_source:
            candidates = rng.sample(candidates, max_per_source)
            candidates.sort(key=lambda row: (str(row.get("source")), str(row.get("episode_id")), int(row.get("turn") or 0)))
        out.extend(candidates)
    return out


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def _summary(rows: list[dict[str, Any]], args: argparse.Namespace) -> dict[str, Any]:
    by_type = Counter(str(row.get("record_type")) for row in rows)
    tag_counts: Counter[str] = Counter()
    source_counts: Counter[str] = Counter()
    weight_by_type: Counter[str] = Counter()
    for row in rows:
        source_counts[str(row.get("source"))] += 1
        weight_by_type[str(row.get("record_type"))] += float(row.get("sample_weight") or 0.0)
        for tag in row.get("features") or []:
            tag_counts[str(tag)] += 1
    return {
        "schema": "arch_replay_curriculum_sample_summary_v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "manifest": _rel(args.manifest),
        "trace": _rel(args.trace),
        "out_jsonl": _rel(args.out_jsonl),
        "rows": len(rows),
        "by_type": dict(by_type),
        "source_counts": dict(source_counts),
        "weight_by_type": dict(weight_by_type),
        "top_tags": dict(tag_counts.most_common(30)),
        "filters": {
            "max_bc_per_source": args.max_bc_per_source,
            "bc_context": args.bc_context,
            "seed": args.seed,
        },
        "boundary": _boundary(),
        "decision": {
            "status": "CURRICULUM_SAMPLE_ONLY",
            "read": "Weighted JSONL for offline mining/training only; not exact proof or runtime authority.",
        },
    }


def _render(summary: dict[str, Any]) -> str:
    lines = [
        "# Arch Replay Curriculum Sample",
        "",
        f"- generated_utc: `{summary['generated_utc']}`",
        f"- jsonl: `{summary['out_jsonl']}`",
        f"- rows: `{summary['rows']}`",
        f"- status: `{summary['decision']['status']}`",
        f"- read: {summary['decision']['read']}",
        "",
        "## Row Counts",
        "",
    ]
    for key, value in summary.get("by_type", {}).items():
        lines.append(f"- `{key}`: `{value}`")
    lines += [
        "",
        "## Weight Mass",
        "",
    ]
    for key, value in summary.get("weight_by_type", {}).items():
        lines.append(f"- `{key}`: `{value:.2f}`")
    lines += [
        "",
        "## Top Tags",
        "",
    ]
    for key, value in (summary.get("top_tags") or {}).items():
        lines.append(f"- `{key}`: `{value}`")
    lines += [
        "",
        "## Safety",
        "",
        "- Research-only JSONL. It may rank future ideas, but cannot authorize runtime wiring, package changes, or Kaggle submission.",
        "- Any candidate mined from this sample must be rewritten as one hand-checkable predicate and pass paired pooled multi-shard A/B.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--trace", default=str(DEFAULT_TRACE))
    parser.add_argument("--max-bc-per-source", type=int, default=3500)
    parser.add_argument("--bc-context", default="MAIN")
    parser.add_argument("--seed", type=int, default=20260809)
    parser.add_argument("--out-jsonl", default=str(DEFAULT_OUT_JSONL))
    parser.add_argument("--out-json", default=str(DEFAULT_OUT_JSON))
    parser.add_argument("--out-md", default=str(DEFAULT_OUT_MD))
    parser.add_argument("--report-out", default=str(DEFAULT_REPORT))
    args = parser.parse_args(argv)

    args.manifest = _resolve(args.manifest)
    args.trace = _resolve(args.trace)
    args.out_jsonl = _resolve(args.out_jsonl)
    args.out_json = _resolve(args.out_json)
    args.out_md = _resolve(args.out_md)
    args.report_out = _resolve(args.report_out)

    manifest = _read_json(args.manifest)
    rows = _trace_rows(args.trace, manifest)
    rows.extend(
        _load_bc_rows(
            manifest,
            max_per_source=args.max_bc_per_source,
            seed=args.seed,
            context=args.bc_context,
        )
    )
    _write_jsonl(args.out_jsonl, rows)
    summary = _summary(rows, args)
    text = _render(summary)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.report_out.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    args.out_md.write_text(text, encoding="utf-8")
    args.report_out.write_text(text, encoding="utf-8")
    print(text)
    print(json.dumps({"jsonl": _rel(args.out_jsonl), "summary": _rel(args.out_json), "report": _rel(args.report_out), "rows": len(rows)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
