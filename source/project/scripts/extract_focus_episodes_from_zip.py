#!/usr/bin/env python3
"""Extract focus-team replays and deck signatures from daily episode data.

The daily Kaggle datasets are large, so this first scans only the JSON prefix
for TeamNames, then fully parses/copies matched replays. Inputs can be the
original Kaggle zip or an already-unpacked replay directory. Research-only: no
runtime agent, registry, package, floor, counter, or Kaggle submission changes.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ZIP = (
    ROOT
    / "recordings"
    / "intel"
    / "episodes_20260807_latest"
    / "pokemon-tcg-ai-battle-episodes-2026-08-07.zip"
)
DEFAULT_LEADERBOARD = (
    ROOT
    / "recordings"
    / "intel"
    / "leaderboard_goal_20260809_refresh"
    / "unzipped"
    / "pokemon-tcg-ai-battle-publicleaderboard-2026-08-08T19_14_24.csv"
)
DEFAULT_OUT_DIR = ROOT / "recordings" / "metrics" / "top_extract" / "episodes_20260807_focus_top10"
TEAM_RE = re.compile(r'"TeamNames"\s*:\s*\[(?P<body>[^\]]+)\]')


def _resolve(path_text: str | Path) -> Path:
    path = Path(path_text)
    return path if path.is_absolute() else ROOT / path


def _rel(path: str | Path) -> str:
    path = _resolve(path)
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def _slug(text: str, limit: int = 48) -> str:
    slug = re.sub(r"[^\w\-]+", "_", str(text), flags=re.UNICODE).strip("_")
    slug = re.sub(r"_+", "_", slug)
    return (slug or "team")[:limit]


def _deck_hash(ids: list[int]) -> str:
    return hashlib.sha1(",".join(map(str, sorted(ids))).encode("utf-8")).hexdigest()[:12]


def _parse_teamnames_prefix(data: bytes) -> list[str]:
    text = data.decode("utf-8", errors="ignore")
    match = TEAM_RE.search(text)
    if not match:
        return []
    try:
        return json.loads("[" + match.group("body") + "]")
    except Exception:
        return []


def _leaderboard_focus(path: Path, top: int) -> tuple[list[dict[str, Any]], set[str]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            try:
                rank = int(row.get("Rank") or 0)
                score = float(row.get("Score") or 0.0)
            except Exception:
                continue
            if rank <= 0 or rank > top:
                continue
            rows.append(
                {
                    "rank": rank,
                    "team_id": row.get("TeamId") or "",
                    "team": row.get("TeamName") or "",
                    "score": score,
                    "last_submission_date": row.get("LastSubmissionDate") or "",
                    "submission_count": row.get("SubmissionCount") or "",
                }
            )
    rows.sort(key=lambda r: int(r["rank"]))
    return rows, {str(row["team"]).casefold() for row in rows}


def _initial_decks(rep: dict[str, Any]) -> dict[int, list[int]]:
    try:
        players = rep["steps"][0][0]["visualize"][0]["current"]["players"]
    except Exception:
        return {}
    out: dict[int, list[int]] = {}
    for seat, player in enumerate(players or []):
        cards = player.get("deck") if isinstance(player, dict) else None
        ids = [
            int(card["id"])
            for card in (cards or [])
            if isinstance(card, dict) and isinstance(card.get("id"), int)
        ]
        if ids:
            out[seat] = ids
    return out


def _write_deck_csv(path: Path, ids: list[int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(str(card_id) for card_id in ids) + "\n", encoding="utf-8")


def _summarize_rep(rep: dict[str, Any], source_name: str, focus: set[str], out_replay_dir: Path) -> list[dict[str, Any]]:
    info = rep.get("info") or {}
    teams = info.get("TeamNames") or []
    rewards = rep.get("rewards") or []
    episode_id = str(info.get("EpisodeId") or Path(source_name).stem)
    decks = _initial_decks(rep)
    out: list[dict[str, Any]] = []
    for seat, team in enumerate(teams):
        team_text = str(team)
        if team_text.casefold() not in focus:
            continue
        ids = decks.get(seat, [])
        out.append(
            {
                "episode_id": episode_id,
                "zip_entry": source_name,
                "replay": _rel(out_replay_dir / source_name),
                "team": team_text,
                "seat": seat,
                "opponent": str(teams[1 - seat]) if len(teams) == 2 and seat in (0, 1) else "",
                "reward": rewards[seat] if isinstance(rewards, list) and seat < len(rewards) else None,
                "opponent_reward": rewards[1 - seat] if isinstance(rewards, list) and len(rewards) == 2 and seat in (0, 1) else None,
                "deck_hash": _deck_hash(ids) if ids else "",
                "deck_ids": ids,
                "deck_size": len(ids),
            }
        )
    return out


def extract(args: argparse.Namespace) -> dict[str, Any]:
    zip_path = _resolve(args.zip)
    replay_dir = _resolve(args.replay_dir) if args.replay_dir else None
    lb_path = _resolve(args.leaderboard)
    out_dir = _resolve(args.out_dir)
    out_replay_dir = out_dir / "replays"
    out_deck_dir = out_dir / "decks"
    out_replay_dir.mkdir(parents=True, exist_ok=True)
    out_deck_dir.mkdir(parents=True, exist_ok=True)

    lb_rows, focus = _leaderboard_focus(lb_path, int(args.top))
    focus.update(team.casefold() for team in args.team)
    matched_entries: list[str] = []
    scanned = 0
    prefix_bytes = int(args.prefix_bytes)

    records: list[dict[str, Any]] = []
    source_label = _rel(zip_path)
    if replay_dir is not None:
        source_label = _rel(replay_dir)
        matched_paths: list[Path] = []
        for path in sorted(replay_dir.rglob("*.json")):
            scanned += 1
            with path.open("rb") as fh:
                teams = _parse_teamnames_prefix(fh.read(prefix_bytes))
            if any(str(team).casefold() in focus for team in teams):
                matched_paths.append(path)
                matched_entries.append(str(path.relative_to(replay_dir)).replace("\\", "/"))
        for path in matched_paths:
            raw = path.read_bytes()
            name = str(path.relative_to(replay_dir)).replace("\\", "/")
            rep = json.loads(raw.decode("utf-8"))
            target = out_replay_dir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            records.extend(_summarize_rep(rep, name, focus, out_replay_dir))
    else:
        with zipfile.ZipFile(zip_path) as zf:
            for info in zf.infolist():
                if not info.filename.endswith(".json"):
                    continue
                scanned += 1
                with zf.open(info) as fh:
                    teams = _parse_teamnames_prefix(fh.read(prefix_bytes))
                if any(str(team).casefold() in focus for team in teams):
                    matched_entries.append(info.filename)

            for name in matched_entries:
                with zf.open(name) as fh:
                    raw = fh.read()
                rep = json.loads(raw.decode("utf-8"))
                target = out_replay_dir / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
                records.extend(_summarize_rep(rep, name, focus, out_replay_dir))

    by_team: dict[str, dict[str, Any]] = {}
    deck_examples: dict[tuple[str, str], list[int]] = {}
    for rec in records:
        team = str(rec["team"])
        row = by_team.setdefault(
            team,
            {
                "episodes": 0,
                "wins": 0,
                "losses": 0,
                "draws": 0,
                "deck_hashes": Counter(),
                "opponents": Counter(),
            },
        )
        row["episodes"] += 1
        reward = rec.get("reward")
        if reward == 1:
            row["wins"] += 1
        elif reward == -1:
            row["losses"] += 1
        else:
            row["draws"] += 1
        if rec.get("deck_hash"):
            row["deck_hashes"][rec["deck_hash"]] += 1
            deck_examples.setdefault((team, rec["deck_hash"]), list(rec.get("deck_ids") or []))
        if rec.get("opponent"):
            row["opponents"][rec["opponent"]] += 1

    deck_exports = []
    for (team, deck_hash), ids in sorted(deck_examples.items()):
        deck_path = out_deck_dir / f"{_slug(team)}_{deck_hash}.csv"
        _write_deck_csv(deck_path, ids)
        deck_exports.append({"team": team, "deck_hash": deck_hash, "deck_csv": _rel(deck_path), "deck_size": len(ids)})

    summary_teams = {}
    for team, row in sorted(by_team.items(), key=lambda kv: (-kv[1]["episodes"], kv[0])):
        total = int(row["episodes"])
        summary_teams[team] = {
            "episodes": total,
            "wins": int(row["wins"]),
            "losses": int(row["losses"]),
            "draws": int(row["draws"]),
            "win_rate": (row["wins"] / total) if total else None,
            "deck_hashes": row["deck_hashes"].most_common(8),
            "opponents": row["opponents"].most_common(12),
        }

    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": "scripts/extract_focus_episodes_from_zip.py",
        "inputs": {
            "source": source_label,
            "zip": _rel(zip_path),
            "replay_dir": _rel(replay_dir) if replay_dir is not None else None,
            "leaderboard": _rel(lb_path),
        },
        "leaderboard_focus": lb_rows,
        "focus_teams": sorted(focus),
        "scanned_entries": scanned,
        "matched_entries": len(matched_entries),
        "records": [
            {k: v for k, v in rec.items() if k != "deck_ids"}
            for rec in records
        ],
        "teams": summary_teams,
        "deck_exports": deck_exports,
        "boundary": {
            "research_only": True,
            "runtime_edited": False,
            "registry_edited": False,
            "submit_state_changed": False,
        },
    }


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{100.0 * value:.1f}%"


def write_md(payload: dict[str, Any], path: Path) -> None:
    lines = [
        "# Focus Episodes From Daily Data",
        "",
        f"- generated_utc: `{payload['generated_utc']}`",
        f"- source: `{payload['inputs'].get('source')}`",
        f"- leaderboard: `{payload['inputs']['leaderboard']}`",
        f"- scanned entries: `{payload['scanned_entries']}`",
        f"- matched entries: `{payload['matched_entries']}`",
        "- boundary: research only; no runtime/registry/package/submit changes",
        "",
        "## Leaderboard Focus",
        "",
        "| rank | team | score | last submission |",
        "|---:|---|---:|---|",
    ]
    for row in payload["leaderboard_focus"]:
        lines.append(
            f"| {row['rank']} | `{row['team']}` | {row['score']:.1f} | `{row['last_submission_date']}` |"
        )
    lines.extend(
        [
            "",
            "## Matched Teams",
            "",
            "| team | episodes | W-L-D | win rate | top deck hashes | top opponents |",
            "|---|---:|---|---:|---|---|",
        ]
    )
    for team, row in payload["teams"].items():
        decks = ", ".join(f"`{h}` x{n}" for h, n in row["deck_hashes"][:4])
        opponents = ", ".join(f"`{name}` x{n}" for name, n in row["opponents"][:4])
        lines.append(
            f"| `{team}` | {row['episodes']} | {row['wins']}-{row['losses']}-{row['draws']} | "
            f"{_pct(row['win_rate'])} | {decks or '-'} | {opponents or '-'} |"
        )
    lines.extend(["", "## Deck Exports", "", "| team | deck hash | csv | size |", "|---|---|---|---:|"])
    for row in payload["deck_exports"]:
        lines.append(f"| `{row['team']}` | `{row['deck_hash']}` | `{row['deck_csv']}` | {row['deck_size']} |")
    lines.extend(
        [
            "",
            "## Decision",
            "",
            "- Use these replays/decks as current Top10 imitation and curriculum sources.",
            "- Latest Top1 submission is newer than the 2026-08-07 dataset, so this is a latest-available replay source, not proof of the 2026-08-08 submission's private policy.",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", default=str(DEFAULT_ZIP))
    parser.add_argument("--replay-dir", default=None, help="Already-unpacked directory of episode JSON files")
    parser.add_argument("--leaderboard", default=str(DEFAULT_LEADERBOARD))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--team", action="append", default=[])
    parser.add_argument("--prefix-bytes", type=int, default=8192)
    args = parser.parse_args()

    payload = extract(args)
    out_dir = _resolve(args.out_dir)
    out_json = out_dir / "summary.json"
    out_md = out_dir / "summary.md"
    out_json.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")
    write_md(payload, out_md)
    print(
        json.dumps(
            {
                "out_json": str(out_json),
                "out_md": str(out_md),
                "matched_entries": payload["matched_entries"],
                "teams": {
                    team: {"episodes": row["episodes"], "win_rate": row["win_rate"]}
                    for team, row in payload["teams"].items()
                },
                "deck_exports": len(payload["deck_exports"]),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
