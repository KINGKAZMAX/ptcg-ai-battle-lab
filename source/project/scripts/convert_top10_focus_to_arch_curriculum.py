#!/usr/bin/env python3
"""Convert Top10 public imitation rows into the Arch option-prior schema.

The source rows are public replay decisions produced by
``build_top10_focus_imitation_dataset.py``. This converter makes them
consumable by ``train_arch_replay_curriculum_sample_prior.py`` while preserving
the boundary as research-only curriculum data. It does not edit runtime policy,
deck files, registries, packages, director floors, submit counters, or Kaggle
state.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_IN = ROOT / "recordings" / "imitation" / "top10_focus_imitation_deepseek_retreat_20260812.jsonl"
DEFAULT_OUT = ROOT / "recordings" / "imitation" / "top10_focus_arch_curriculum_deepseek_retreat_20260812.jsonl"
DEFAULT_JSON = ROOT / "recordings" / "intel" / "top10_focus_arch_curriculum_deepseek_retreat_20260812.summary.json"
DEFAULT_MD = ROOT / "recordings" / "intel" / "top10_focus_arch_curriculum_deepseek_retreat_20260812.md"
DEFAULT_REPORT = ROOT / "report" / "CODEX_TOP10_FOCUS_ARCH_CURRICULUM_DEEPSEEK_RETREAT_20260812.md"


def _resolve(path_text: str | Path) -> Path:
    path = Path(path_text)
    return path if path.is_absolute() else ROOT / path


def _rel(path_text: str | Path) -> str:
    path = _resolve(path_text)
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def _as_int(value: Any, default: int | None = None) -> int | None:
    try:
        if value is None:
            return default
        return int(value)
    except Exception:
        return default


def _parse_label(label: str) -> dict[str, Any]:
    parts = str(label or "").split(":")
    typ = parts[0] if parts and parts[0] else "UNKNOWN"
    card_id = None
    attack_id = None
    if typ in {"PLAY", "ATTACH", "ABILITY", "CARD", "EVOLVE"} and len(parts) > 1:
        card_id = _as_int(parts[1])
    elif typ == "ATTACK" and len(parts) > 1:
        attack_id = _as_int(parts[1])
    return {
        "type": typ,
        "card_id": card_id,
        "attack_id": attack_id,
        "score": 0,
        "lethal": False,
        "label": label,
    }


def _features(row: dict[str, Any], chosen_label: str, legal_labels: list[str]) -> list[str]:
    raw = row.get("features") or {}
    feats = [
        "top10_public_imitation",
        f"context:{row.get('context')}",
        f"rank_le:{min(_as_int(row.get('rank'), 99) or 99, 10)}",
        f"team:{row.get('team')}",
        f"opponent:{row.get('opponent')}",
        f"reward:{row.get('reward')}",
    ]
    if str(row.get("context")) == "MAIN" and any(str(x).startswith("RETREAT:") for x in legal_labels):
        feats.append("legal_retreat_seen")
    if str(chosen_label).startswith("RETREAT:"):
        feats.append("retreat_chosen")
    if str(row.get("context")) == "SWITCH":
        feats.append("switch_context")
    if isinstance(raw, dict):
        turn = _as_int(raw.get("turn"), 0) or 0
        feats.append(f"turn:{turn}")
        if turn <= 4:
            feats.append("turn_le4")
        elif turn <= 10:
            feats.append("turn_5_10")
        else:
            feats.append("turn_gt10")
        for key in ("my_bench_count", "opp_bench_count", "my_prize_count", "opp_prize_count"):
            val = _as_int(raw.get(key))
            if val is not None:
                feats.append(f"{key}:{val}")
        if raw.get("my_hand_ids"):
            feats.append(f"hand_size:{len(raw.get('my_hand_ids') or [])}")
    return feats


def _sample_weight(row: dict[str, Any], chosen_label: str, legal_labels: list[str]) -> float:
    weight = 1.0
    rank = _as_int(row.get("rank"), 99) or 99
    if rank <= 3:
        weight += 0.75
    elif rank <= 10:
        weight += 0.35
    if int(row.get("reward") or 0) > 0:
        weight += 0.5
    if any(str(x).startswith("RETREAT:") for x in legal_labels):
        weight += 1.0
    if str(chosen_label).startswith("RETREAT:"):
        weight += 2.0
    if str(row.get("context")) == "SWITCH":
        weight += 0.75
    return min(weight, 6.0)


def convert_row(row: dict[str, Any]) -> dict[str, Any] | None:
    labels = [str(x) for x in row.get("legal_labels") or []]
    if not labels:
        return None
    chosen_indices = row.get("chosen_indices") or []
    if len(chosen_indices) != 1:
        return None
    chosen_pos = _as_int(chosen_indices[0], -1)
    if chosen_pos is None or chosen_pos < 0 or chosen_pos >= len(labels):
        return None

    options = []
    for idx, label in enumerate(labels):
        opt = _parse_label(label)
        opt["idx"] = idx
        opt["chosen"] = idx == chosen_pos
        options.append(opt)

    chosen = options[chosen_pos]
    raw_features = row.get("features") or {}
    board = {}
    if isinstance(raw_features, dict):
        board = {
            "active_id": raw_features.get("my_active"),
            "opp_active_id": raw_features.get("opp_active"),
            "bench_size": raw_features.get("my_bench_count"),
            "opp_bench_size": raw_features.get("opp_bench_count"),
            "hand_size": len(raw_features.get("my_hand_ids") or []),
            "supporter_played": None,
            "energy_attached": None,
        }

    return {
        "schema": "arch_replay_curriculum_sample_v1",
        "record_type": "top10_public_decision",
        "source": row.get("replay"),
        "episode_id": row.get("episode_id"),
        "game_index": row.get("seat"),
        "event_index": row.get("step_idx"),
        "opponent": row.get("opponent"),
        "team": row.get("team"),
        "rank": row.get("rank"),
        "score": row.get("score"),
        "deck_hash": row.get("deck_hash"),
        "hero_side": row.get("seat"),
        "result": "win" if int(row.get("reward") or 0) > 0 else "loss",
        "reward": row.get("reward"),
        "turn": (raw_features or {}).get("turn") if isinstance(raw_features, dict) else None,
        "matchup": "top10_public",
        "predicate": f"top10_focus:{row.get('context')}",
        "select_context": row.get("context"),
        "select_type": row.get("context"),
        "features": _features(row, str(chosen.get("label")), labels),
        "board": board,
        "selected": [chosen],
        "best_alternative": next((opt for opt in options if not opt.get("chosen")), None),
        "options": options,
        "n_options": len(options),
        "sample_weight": _sample_weight(row, str(chosen.get("label")), labels),
        "boundary": {
            "research_only": True,
            "exact_eligible": False,
            "ship_authority": False,
            "runtime_edited": False,
            "submit_state_changed": False,
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", default=str(DEFAULT_IN))
    ap.add_argument("--out-jsonl", default=str(DEFAULT_OUT))
    ap.add_argument("--out-json", default=str(DEFAULT_JSON))
    ap.add_argument("--out-md", default=str(DEFAULT_MD))
    ap.add_argument("--report", default=str(DEFAULT_REPORT))
    args = ap.parse_args()

    src = _resolve(args.input)
    out_jsonl = _resolve(args.out_jsonl)
    out_json = _resolve(args.out_json)
    out_md = _resolve(args.out_md)
    report = _resolve(args.report)
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    report.parent.mkdir(parents=True, exist_ok=True)

    counters: Counter[str] = Counter()
    context_counts: Counter[str] = Counter()
    chosen_counts: Counter[str] = Counter()
    rows_written = 0
    with src.open(encoding="utf-8-sig") as inp, out_jsonl.open("w", encoding="utf-8", newline="\n") as out:
        for line in inp:
            counters["source_rows"] += 1
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                counters["bad_json"] += 1
                continue
            conv = convert_row(row)
            if not conv:
                counters["skipped"] += 1
                continue
            out.write(json.dumps(conv, ensure_ascii=True) + "\n")
            rows_written += 1
            context_counts[str(conv.get("select_context"))] += 1
            chosen = (conv.get("selected") or [{}])[0]
            chosen_counts[str(chosen.get("type"))] += 1

    summary = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "input": _rel(src),
        "out_jsonl": _rel(out_jsonl),
        "rows_written": rows_written,
        "counters": dict(counters),
        "context_counts": dict(context_counts.most_common(20)),
        "chosen_counts": dict(chosen_counts.most_common(20)),
        "boundary": {
            "research_only": True,
            "runtime_edited": False,
            "submit_state_changed": False,
            "ship_authority": False,
        },
    }
    out_json.write_text(json.dumps(summary, ensure_ascii=True, indent=2), encoding="utf-8")
    md = [
        "# Top10 Focus Arch Curriculum",
        "",
        f"- generated_utc: `{summary['generated_utc']}`",
        f"- input: `{summary['input']}`",
        f"- jsonl: `{summary['out_jsonl']}`",
        f"- rows_written: `{rows_written}`",
        "- boundary: research only; no runtime/registry/package/floor/counter/submit changes",
        "",
        "## Context Counts",
        "",
    ]
    md.extend(f"- `{k}`: `{v}`" for k, v in summary["context_counts"].items())
    md.extend(["", "## Chosen Types", ""])
    md.extend(f"- `{k}`: `{v}`" for k, v in summary["chosen_counts"].items())
    md.extend([
        "",
        "## Decision",
        "",
        "- status: `CURRICULUM_READY_FOR_OPTION_PRIOR`",
        "- read: Top10 public decisions are converted for offline imitation only.",
        "- no runtime patch, package, CAP, or submit authority.",
    ])
    text = "\n".join(md) + "\n"
    out_md.write_text(text, encoding="utf-8")
    report.write_text(text, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
