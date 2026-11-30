#!/usr/bin/env python3
"""Build compact imitation/RL rows from extracted current Top10 focus replays.

Input is the `summary.json` produced by `extract_focus_episodes_from_zip.py`.
Output is a compact JSONL: one row per visible decision for a focused Top10
seat, carrying legal option labels, chosen labels, small board/hand features,
rank/score/deck hash, and final reward.

Research-only. This does not edit runtime policy, registry, packages, director
floors, submit counters, or Kaggle state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = ROOT / "data" / "sim" / "sample_submission"
import sys

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from cg.api import AreaType, OptionType, SelectContext, SelectType, all_card_data  # noqa: E402


OPTION_NAMES = {int(x): x.name for x in OptionType}
CONTEXT_NAMES = {int(x): x.name for x in SelectContext}
SELECT_TYPE_NAMES = {int(x): x.name for x in SelectType}
AREA_NAMES = {int(x): x.name for x in AreaType}
CARD_DB = {int(c.cardId): c for c in all_card_data()}


def _resolve(path_text: str | Path) -> Path:
    path = Path(path_text)
    return path if path.is_absolute() else ROOT / path


def _rel(path_text: str | Path) -> str:
    path = _resolve(path_text)
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def _safe_slug(text: str, limit: int = 64) -> str:
    slug = re.sub(r"[^\w\-]+", "_", str(text), flags=re.UNICODE).strip("_")
    slug = re.sub(r"_+", "_", slug)
    return (slug or "team")[:limit]


def _deck_hash(ids: list[int]) -> str:
    return hashlib.sha1(",".join(map(str, sorted(ids))).encode("utf-8")).hexdigest()[:12]


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default


def _card_name(card_id: int | None) -> str:
    if not card_id:
        return ""
    card = CARD_DB.get(int(card_id))
    return str(getattr(card, "name", card_id)) if card is not None else str(card_id)


def _cards_from_area(obs: dict[str, Any], area: int | None, index: int | None, player_index: int | None) -> dict[str, Any] | None:
    current = obs.get("current") or {}
    players = current.get("players") or []
    yi = _int(current.get("yourIndex"), 0)
    pi = yi if player_index is None else int(player_index)
    if pi < 0 or pi >= len(players) or index is None:
        return None
    side = players[pi] or {}
    if area == int(AreaType.DECK):
        cards = (obs.get("select") or {}).get("deck")
    elif area == int(AreaType.HAND):
        cards = side.get("hand")
    elif area == int(AreaType.DISCARD):
        cards = side.get("discard")
    elif area == int(AreaType.ACTIVE):
        cards = side.get("active")
    elif area == int(AreaType.BENCH):
        cards = side.get("bench")
    elif area == int(AreaType.PRIZE):
        cards = side.get("prize")
    elif area == int(AreaType.STADIUM):
        cards = current.get("stadium")
    elif area == int(AreaType.LOOKING):
        cards = current.get("looking")
    else:
        return None
    if isinstance(cards, list) and 0 <= int(index) < len(cards):
        card = cards[int(index)]
        return card if isinstance(card, dict) else None
    return None


def _option_card_id(obs: dict[str, Any], opt: dict[str, Any]) -> int | None:
    cid = opt.get("cardId")
    if cid is not None:
        return _int(cid)
    otype = _int(opt.get("type"), -1)
    current = obs.get("current") or {}
    yi = _int(current.get("yourIndex"), 0)
    if otype == int(OptionType.PLAY):
        card = _cards_from_area(obs, int(AreaType.HAND), opt.get("index"), yi)
    else:
        card = _cards_from_area(obs, opt.get("area"), opt.get("index"), opt.get("playerIndex"))
    if card and card.get("id") is not None:
        return _int(card.get("id"))
    return None


def _option_label(obs: dict[str, Any], opt: dict[str, Any]) -> str:
    otype = _int(opt.get("type"), -1)
    oname = OPTION_NAMES.get(otype, str(otype))
    if otype == int(OptionType.ATTACK):
        return f"ATTACK:{opt.get('attackId')}"
    cid = _option_card_id(obs, opt)
    if cid:
        return f"{oname}:{cid}"
    area = opt.get("area")
    area_name = AREA_NAMES.get(_int(area, -1), str(area))
    return f"{oname}:{area_name}:{opt.get('index')}"


def _option_row(obs: dict[str, Any], opt: dict[str, Any], idx: int, chosen: set[int]) -> dict[str, Any]:
    type_id = _int(opt.get("type"), 0)
    card_id = _option_card_id(obs, opt)
    return {
        "idx": idx,
        "chosen": idx in chosen,
        "type": OPTION_NAMES.get(type_id, str(type_id)),
        "type_id": type_id,
        "card_id": card_id,
        "card_name": _card_name(card_id),
        "attack_id": opt.get("attackId"),
        "area": opt.get("area"),
        "index": opt.get("index"),
        "player_index": opt.get("playerIndex"),
        "number": opt.get("number"),
    }


def _card_ids(cards: Any, limit: int = 32) -> list[int]:
    out: list[int] = []
    for card in cards or []:
        if isinstance(card, dict) and card.get("id") is not None:
            out.append(_int(card.get("id")))
    return out[:limit]


def _pokemon_summary(card: Any) -> dict[str, Any] | None:
    if not isinstance(card, dict):
        return None
    return {
        "id": card.get("id"),
        "hp": card.get("hp"),
        "energy": len(card.get("energy") or []),
        "tool": bool(card.get("tool")),
    }


def _board_features(obs: dict[str, Any], seat: int) -> dict[str, Any]:
    current = obs.get("current") or {}
    players = current.get("players") or []
    mine = players[seat] if 0 <= seat < len(players) and isinstance(players[seat], dict) else {}
    opp = players[1 - seat] if len(players) == 2 and seat in (0, 1) and isinstance(players[1 - seat], dict) else {}
    return {
        "turn": _int(current.get("turn"), -1),
        "your_index": _int(current.get("yourIndex"), -1),
        "my_active": _pokemon_summary(mine.get("active")),
        "opp_active": _pokemon_summary(opp.get("active")),
        "my_bench_count": len(mine.get("bench") or []),
        "opp_bench_count": len(opp.get("bench") or []),
        "my_hand_ids": _card_ids(mine.get("hand"), limit=24),
        "my_discard_ids": _card_ids(mine.get("discard"), limit=40),
        "my_prize_count": len(mine.get("prize") or []),
        "opp_prize_count": len(opp.get("prize") or []),
        "stadium_ids": _card_ids(current.get("stadium"), limit=4),
    }


def _legacy_board(features: dict[str, Any]) -> dict[str, Any]:
    active = features.get("my_active") if isinstance(features.get("my_active"), dict) else {}
    opp_active = features.get("opp_active") if isinstance(features.get("opp_active"), dict) else {}
    return {
        "turn": features.get("turn"),
        "hand_size": len(features.get("my_hand_ids") or []),
        "bench_size": features.get("my_bench_count"),
        "discard_size": len(features.get("my_discard_ids") or []),
        "prize_size": features.get("my_prize_count"),
        "opp_bench_size": features.get("opp_bench_count"),
        "active_id": active.get("id"),
        "opp_active_id": opp_active.get("id"),
        "supporter_played": False,
        "energy_attached": False,
    }


def _focus_records(summary: dict[str, Any], top: int) -> dict[tuple[str, int], list[dict[str, Any]]]:
    if "leaderboard_focus" not in summary and isinstance(summary.get("summary"), dict):
        return _focus_records_from_top_deck_extract(summary, top)
    rank_by_team = {str(r["team"]): r for r in summary.get("leaderboard_focus", []) if int(r.get("rank") or 999) <= top}
    out: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for rec in summary.get("records") or []:
        team = str(rec.get("team") or "")
        if team not in rank_by_team:
            continue
        episode_id = str(rec.get("episode_id") or "")
        if not episode_id:
            continue
        merged = dict(rec)
        merged.update({f"leaderboard_{k}": v for k, v in rank_by_team[team].items()})
        out[(episode_id, int(rec.get("seat") or 0))].append(merged)
    return out


def _focus_records_from_top_deck_extract(payload: dict[str, Any], top: int) -> dict[tuple[str, int], list[dict[str, Any]]]:
    """Adapt scripts/extract_deck_from_episode.py --top full JSON output.

    That safe extractor writes `{"summary": ..., "records": ...}` with
    representative TopN replays. Keep the original downstream JSONL schema by
    normalizing those records to the `extract_focus_episodes_from_zip.py`
    fields used above.
    """
    summary = payload.get("summary") or {}
    teams = {
        str(row.get("teamName") or ""): row
        for row in summary.get("teams") or []
        if 0 < _int(row.get("rank"), 999) <= top
    }
    by_episode: dict[str, dict[int, str]] = defaultdict(dict)
    for rec in payload.get("records") or []:
        episode_id = str(rec.get("episode_id") or "")
        seat = _int(rec.get("player"), -1)
        team = str(rec.get("team") or "")
        if episode_id and seat in (0, 1) and team:
            by_episode[episode_id][seat] = team

    out: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    seen: set[tuple[str, int, str, str]] = set()
    for rec in payload.get("records") or []:
        team = str(rec.get("team") or "")
        team_row = teams.get(team)
        if not team_row:
            continue
        episode_id = str(rec.get("episode_id") or "")
        seat = _int(rec.get("player"), -1)
        if not episode_id or seat not in (0, 1):
            continue
        deck_ids = [int(x) for x in (rec.get("deck") or []) if isinstance(x, int)]
        deck_hash = _deck_hash(deck_ids) if deck_ids else ""
        key = (episode_id, seat, team, deck_hash)
        if key in seen:
            continue
        seen.add(key)
        opponent = by_episode.get(episode_id, {}).get(1 - seat, "")
        out[(episode_id, seat)].append(
            {
                "episode_id": episode_id,
                "replay": rec.get("episode_file") or "",
                "team": team,
                "seat": seat,
                "opponent": opponent,
                "reward": rec.get("reward"),
                "deck_hash": deck_hash,
                "leaderboard_rank": team_row.get("rank"),
                "leaderboard_score": team_row.get("lb_score"),
                "leaderboard_team_id": team_row.get("teamId"),
            }
        )
    return out


def build(args: argparse.Namespace) -> dict[str, Any]:
    summary_path = _resolve(args.summary)
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    focus = _focus_records(summary, int(args.top))
    out_jsonl = _resolve(args.out_jsonl)
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)

    rows = 0
    decisions_by_team: Counter[str] = Counter()
    choices_by_team: dict[str, Counter[str]] = defaultdict(Counter)
    contexts_by_team: dict[str, Counter[str]] = defaultdict(Counter)
    option_types: Counter[str] = Counter()
    selected_cards: Counter[str] = Counter()
    replay_paths = {str(rec.get("replay")) for recs in focus.values() for rec in recs}

    with out_jsonl.open("w", encoding="utf-8", newline="\n") as out:
        for replay_text in sorted(replay_paths):
            replay_path = _resolve(replay_text)
            try:
                rep = json.loads(replay_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            info = rep.get("info") or {}
            episode_id = str(info.get("EpisodeId") or replay_path.stem)
            for step_idx, step in enumerate(rep.get("steps") or []):
                if not isinstance(step, list):
                    continue
                for seat, agent_row in enumerate(step[:2]):
                    recs = focus.get((episode_id, seat))
                    if not recs or not isinstance(agent_row, dict):
                        continue
                    action = agent_row.get("action")
                    obs = agent_row.get("observation") or {}
                    select = obs.get("select") or {}
                    options = select.get("option") or []
                    if not isinstance(action, list) or not isinstance(options, list) or not options:
                        continue
                    chosen_indices = [_int(i, -1) for i in action]
                    if any(i < 0 or i >= len(options) for i in chosen_indices):
                        continue
                    ctx_i = _int(select.get("context"), -1)
                    ctx = CONTEXT_NAMES.get(ctx_i, str(ctx_i))
                    select_type_i = _int(select.get("type"), -1)
                    select_type = SELECT_TYPE_NAMES.get(select_type_i, str(select_type_i))
                    chosen_set = {idx for idx in chosen_indices if idx >= 0}
                    legal_labels = [_option_label(obs, opt) for opt in options if isinstance(opt, dict)]
                    chosen_labels = [
                        _option_label(obs, options[i])
                        for i in chosen_indices
                        if isinstance(options[i], dict)
                    ]
                    if not chosen_labels:
                        continue
                    for rec in recs:
                        team = str(rec.get("team") or "")
                        features = _board_features(obs, seat)
                        legacy_board = _legacy_board(features)
                        option_rows = [
                            _option_row(obs, opt, idx, chosen_set)
                            for idx, opt in enumerate(options)
                            if isinstance(opt, dict)
                        ]
                        row = {
                            "schema": "top_replay_bc_v1",
                            "episode_id": episode_id,
                            "replay": _rel(replay_path),
                            "step_idx": step_idx,
                            "seat": seat,
                            "team": team,
                            "rank": _int(rec.get("leaderboard_rank"), 0),
                            "score": rec.get("leaderboard_score"),
                            "opponent": rec.get("opponent"),
                            "reward": rec.get("reward"),
                            "deck_hash": rec.get("deck_hash"),
                            "deck_hash_source": "initial_deck_sorted_sha1_12",
                            "turn": legacy_board["turn"],
                            "early": _int(legacy_board["turn"], 0) <= 4,
                            "select_type": select_type,
                            "select_context": ctx,
                            "select_type_id": select_type_i,
                            "select_context_id": ctx_i,
                            "n_options": len(option_rows),
                            "board": legacy_board,
                            "options": option_rows,
                            "context": ctx,
                            "context_id": ctx_i,
                            "min_count": select.get("minCount"),
                            "max_count": select.get("maxCount"),
                            "legal_count": len(options),
                            "legal_labels": legal_labels,
                            "chosen_indices": chosen_indices,
                            "chosen_labels": chosen_labels,
                            "chosen_card_ids": [
                                _option_card_id(obs, options[i])
                                for i in chosen_indices
                                if isinstance(options[i], dict)
                            ],
                            "chosen_card_names": [
                                _card_name(_option_card_id(obs, options[i]))
                                for i in chosen_indices
                                if isinstance(options[i], dict)
                            ],
                            "features": features,
                        }
                        out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                        rows += 1
                        decisions_by_team[team] += 1
                        contexts_by_team[team][ctx] += 1
                        for label in chosen_labels:
                            choices_by_team[team][label] += 1
                            option_types[label.split(":", 1)[0]] += 1
                            if ":" in label and label.split(":", 1)[1].isdigit():
                                cid = label.split(":", 1)[1]
                                selected_cards[f"{cid}:{_card_name(int(cid))}"] += 1

    payload = {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": "scripts/build_top10_focus_imitation_dataset.py",
        "summary": _rel(summary_path),
        "out_jsonl": _rel(out_jsonl),
        "top": int(args.top),
        "replay_files": len(replay_paths),
        "decision_rows": rows,
        "teams": {
            team: {
                "decision_rows": n,
                "contexts": contexts_by_team[team].most_common(8),
                "top_choices": choices_by_team[team].most_common(14),
            }
            for team, n in decisions_by_team.most_common()
        },
        "option_types": option_types.most_common(),
        "selected_cards": selected_cards.most_common(30),
        "boundary": {
            "research_only": True,
            "runtime_edited": False,
            "registry_edited": False,
            "submit_state_changed": False,
        },
    }
    return payload


def write_md(payload: dict[str, Any], path: Path) -> None:
    top_label = f"Top{int(payload.get('top') or 10)}"
    lines = [
        f"# {top_label} Focus Imitation Dataset",
        "",
        f"- generated_utc: `{payload['generated_utc']}`",
        f"- source summary: `{payload['summary']}`",
        f"- jsonl: `{payload['out_jsonl']}`",
        f"- replay files: `{payload['replay_files']}`",
        f"- decision rows: `{payload['decision_rows']}`",
        "- boundary: research only; no runtime/registry/package/floor/counter/submit changes",
        "",
        "## Teams",
        "",
        "| team | rows | top contexts | top choices |",
        "|---|---:|---|---|",
    ]
    for team, row in payload["teams"].items():
        contexts = ", ".join(f"`{k}` x{v}" for k, v in row["contexts"][:4])
        choices = ", ".join(f"`{k}` x{v}" for k, v in row["top_choices"][:6])
        lines.append(f"| `{team}` | {row['decision_rows']} | {contexts or '-'} | {choices or '-'} |")
    lines.extend(["", "## Global Selected Cards", ""])
    for label, count in payload["selected_cards"][:20]:
        lines.append(f"- `{label}` x{count}")
    lines.extend(
        [
            "",
            "## Use",
            "",
            "- Use JSONL rows as behavior-cloning / offline-RL curriculum and for exact denominator mining.",
            "- Rows are observable replay behavior only; private Kaggle agent code is not recoverable.",
            "- Do not ship a learned lever without pooled local evidence and director green floors.",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--summary", required=True)
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--out-jsonl", default=None)
    ap.add_argument("--out-json", default=None)
    ap.add_argument("--out-md", default=None)
    args = ap.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if args.out_jsonl is None:
        args.out_jsonl = str(ROOT / "recordings" / "imitation" / f"top10_focus_decisions_{stamp}.jsonl")
    payload = build(args)
    out_json = _resolve(args.out_json) if args.out_json else _resolve(args.out_jsonl).with_suffix(".summary.json")
    out_md = _resolve(args.out_md) if args.out_md else _resolve(args.out_jsonl).with_suffix(".summary.md")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")
    write_md(payload, out_md)
    print(json.dumps({"out_jsonl": payload["out_jsonl"], "out_json": _rel(out_json), "out_md": _rel(out_md), "decision_rows": payload["decision_rows"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
