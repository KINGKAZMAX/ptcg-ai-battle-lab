#!/usr/bin/env python3
"""Train a research-only option prior on the Arch replay curriculum sample.

The input is the JSONL emitted by ``build_arch_replay_curriculum_sample.py``.
This script uses the sample as a weighted offline curriculum and trains a small
hashed option scorer on CUDA when available. Outcome tags and chosen-action tags
are used for weighting/reporting only, not as input features.

Public export correction (2026-11-30): feature allowlisting, loss-only sample
weights and episode/source-grouped holdout replace the historical row split.
Historical checkpoints and reported metrics do not inherit these guarantees.

No runtime policy, deck, registry, package, director floor, submit counter, or
Kaggle state is changed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import torch
import torch.nn as nn
import torch.nn.functional as F


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "recordings" / "imitation" / "arch_replay_curriculum_sample_20260809.jsonl"
DEFAULT_MANIFEST = ROOT / "recordings" / "intel" / "arch_replay_curriculum_manifest_20260809.json"
DEFAULT_OUT_DIR = ROOT / "artifacts" / "arch_replay_curriculum_sample_prior_20260809"
DEFAULT_OUT_JSON = ROOT / "recordings" / "intel" / "arch_replay_curriculum_sample_prior_20260809.json"
DEFAULT_OUT_MD = ROOT / "recordings" / "intel" / "arch_replay_curriculum_sample_prior_20260809.md"
DEFAULT_REPORT = ROOT / "report" / "CODEX_ARCH_REPLAY_CURRICULUM_SAMPLE_PRIOR_20260809.md"

FEATURE_SCHEMA = "actor-public-option-prior-v2"
PUBLIC_FEATURE_TAGS = frozenset({
    "legal_retreat_seen", "switch_context", "turn_le2", "turn_le4",
    "turn_le8", "turn_gt8", "turn_5_10", "turn_gt10",
})
PUBLIC_NUMERIC_TAGS = frozenset({
    "turn", "my_bench_count", "opp_bench_count", "my_prize_count",
    "opp_prize_count", "hand_size",
})


def _resolve(path_text: str | Path) -> Path:
    path = Path(path_text)
    return path if path.is_absolute() else ROOT / path


def _rel(path_text: str | Path) -> str:
    path = _resolve(path_text)
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _stable_id(text: str, dim: int) -> int:
    digest = hashlib.sha1(text.encode("utf-8", errors="ignore")).hexdigest()
    return 1 + (int(digest[:12], 16) % max(1, dim - 1))


def _as_int(value: Any, default: int = 0) -> int:
    try:
        if value is None:
            return default
        return int(value)
    except Exception:
        return default


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except Exception:
        return default


def _bucket_turn(value: Any) -> str:
    turn = _as_int(value)
    if turn <= 2:
        return "turn_le2"
    if turn <= 4:
        return "turn_le4"
    if turn <= 8:
        return "turn_le8"
    return "turn_gt8"


def _bucket_score(value: Any) -> str:
    score = _as_int(value)
    if score <= -1:
        return "score_neg"
    if score == 0:
        return "score_zero"
    if score <= 5000:
        return "score_low"
    if score <= 16000:
        return "score_mid"
    if score <= 25000:
        return "score_high"
    return "score_vhigh"


def _chosen_position(row: dict[str, Any], options: list[dict[str, Any]]) -> int | None:
    for pos, opt in enumerate(options):
        if opt.get("chosen"):
            return pos
    chosen = row.get("chosen_indices") or []
    if len(chosen) == 1:
        idx = _as_int(chosen[0], -1)
        for pos, opt in enumerate(options):
            if _as_int(opt.get("idx"), pos) == idx:
                return pos
        if 0 <= idx < len(options):
            return idx
    selected = row.get("selected") or []
    if len(selected) == 1:
        idx = _as_int((selected[0] or {}).get("idx"), -1)
        for pos, opt in enumerate(options):
            if _as_int(opt.get("idx"), pos) == idx:
                return pos
    return None


def _row_key(row: dict[str, Any], ordinal: int = 0) -> str:
    """Stable holdout group; both seats and every event stay in the same split.

    Episode IDs are canonical across copied replay files. Without one, group
    the entire source conservatively: game_index can mean a player seat in the
    Top10 schema, so it must not be assumed to identify an independent game.
    """
    episode = row.get("episode_id")
    if isinstance(episode, (str, int)) and not isinstance(episode, bool):
        episode_text = str(episode).strip()
        if episode_text and episode_text != "-1":
            return json.dumps(["episode", episode_text], separators=(",", ":"))
    source = row.get("source")
    if isinstance(source, str) and source.strip():
        normalized = source.strip().replace("\\", "/")
        return json.dumps(["source", normalized], separators=(",", ":"))
    raise ValueError(
        f"curriculum row {ordinal} has no stable episode_id or source; "
        "refusing an ungrouped validation split"
    )


def _validation_groups(keys: list[str], args: argparse.Namespace) -> tuple[set[str], bool]:
    """Choose whole groups, including when a small dataset hashes to one side."""
    if args.folds < 2 or not 0 <= args.val_fold < args.folds:
        raise ValueError("folds must be >=2 and val_fold must be within folds")
    if not 0.0 < args.val_frac < 1.0:
        raise ValueError("val_frac must be between 0 and 1")
    unique = sorted(set(keys))
    if len(unique) < 2:
        raise ValueError("at least two independent episode/source groups are required")
    digest = {key: hashlib.sha256(key.encode("utf-8")).hexdigest() for key in unique}
    valid = {key for key in unique if int(digest[key][:16], 16) % args.folds == args.val_fold}
    fallback = not valid or len(valid) == len(unique)
    if fallback:
        # Never rescue an empty fold by moving individual decisions across it.
        count = max(1, min(len(unique) - 1, int(len(unique) * args.val_frac)))
        valid = set(sorted(unique, key=lambda key: digest[key])[:count])
    return valid, fallback


def _public_feature_tag(value: Any) -> str | None:
    """Unknown/provenance/outcome/action-label tags fail closed."""
    if not isinstance(value, str):
        return None
    if value in PUBLIC_FEATURE_TAGS:
        return value
    name, separator, number = value.partition(":")
    if separator and name in PUBLIC_NUMERIC_TAGS and number.isascii() and number.isdecimal():
        return value
    return None


def _state_tokens(row: dict[str, Any]) -> list[str]:
    tokens = [
        f"turn_bucket:{_bucket_turn(row.get('turn'))}",
    ]
    # Replay provenance, rank and labels are report metadata, not runtime state.
    for key in ("select_context", "select_type", "deck_hash"):
        value = row.get(key)
        if value not in (None, ""):
            tokens.append(f"{key}:{value}")
    public_tags = sorted({tag for value in row.get("features") or []
                          if (tag := _public_feature_tag(value)) is not None})
    tokens.extend(f"tag:{tag}" for tag in public_tags)
    board = row.get("board") or {}
    if isinstance(board, dict):
        for key in ("active_id", "opp_active_id"):
            if board.get(key) is not None:
                tokens.append(f"board:{key}:{board.get(key)}")
        for key in ("bench_size", "opp_bench_size", "hand_size"):
            val = _as_int(board.get(key), -1)
            if val >= 0:
                tokens.append(f"board:{key}_le{min(val, 5)}")
        for key in ("supporter_played", "energy_attached"):
            if board.get(key) is not None:
                tokens.append(f"board:{key}:{bool(board.get(key))}")
    return tokens


def _option_tokens(option: dict[str, Any]) -> list[str]:
    tokens = [
        f"type:{option.get('type') or 'unknown'}",
        f"idx_bucket:{min(max(_as_int(option.get('idx'), 0), 0), 15)}",
        f"score:{_bucket_score(option.get('score'))}",
        f"lethal:{bool(option.get('lethal'))}",
    ]
    if option.get("card_id") is not None:
        tokens.append(f"card:{_as_int(option.get('card_id'))}")
    if option.get("attack_id") is not None:
        tokens.append(f"attack:{_as_int(option.get('attack_id'))}")
    return tokens


def _state_num(row: dict[str, Any], max_options: int) -> list[float]:
    board = row.get("board") or {}
    return [
        _as_float(row.get("turn")) / 20.0,
        _as_float(row.get("n_options"), 0.0) / float(max_options),
        _as_float(board.get("bench_size"), 0.0) / 5.0 if isinstance(board, dict) else 0.0,
        _as_float(board.get("opp_bench_size"), 0.0) / 5.0 if isinstance(board, dict) else 0.0,
        _as_float(board.get("hand_size"), 0.0) / 20.0 if isinstance(board, dict) else 0.0,
    ]


def _option_num(option: dict[str, Any], max_options: int) -> list[float]:
    return [
        _as_float(option.get("idx"), 0.0) / float(max_options),
        max(min(_as_float(option.get("score"), 0.0), 50000.0), -10000.0) / 50000.0,
        1.0 if option.get("lethal") else 0.0,
        _as_float(option.get("card_id"), 0.0) / 1500.0,
        _as_float(option.get("attack_id"), 0.0) / 1500.0,
    ]


def _option_brief(option: dict[str, Any] | None) -> dict[str, Any]:
    if not option:
        return {}
    return {
        "idx": option.get("idx"),
        "type": option.get("type"),
        "card_id": option.get("card_id"),
        "attack_id": option.get("attack_id"),
        "score": option.get("score"),
        "lethal": option.get("lethal"),
        "label": option.get("label"),
    }


def _plain(obj: Any) -> Any:
    if isinstance(obj, Counter):
        return dict(obj)
    if isinstance(obj, defaultdict):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, dict):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_plain(x) for x in obj]
    return obj


def load_dataset(args: argparse.Namespace, device: torch.device) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    skipped: Counter[str] = Counter()
    by_type: Counter[str] = Counter()
    with _resolve(args.data).open(encoding="utf-8-sig") as handle:
        for ordinal, line in enumerate(handle):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                skipped["bad_json"] += 1
                continue
            options = row.get("options") or []
            if not isinstance(options, list) or not options:
                skipped["no_options"] += 1
                continue
            if len(options) > args.max_options:
                skipped["too_many_options"] += 1
                continue
            pick = _chosen_position(row, options)
            if pick is None or not (0 <= pick < len(options)):
                skipped["no_single_choice"] += 1
                continue
            rows.append({"row": row, "options": options, "pick": pick, "key": _row_key(row, ordinal)})
            by_type[str(row.get("record_type") or "unknown")] += 1
    if not rows:
        raise SystemExit("empty curriculum sample after filtering")
    group_keys = [item["key"] for item in rows]
    valid_groups, split_fallback = _validation_groups(group_keys, args)

    state_ids: list[list[int]] = []
    state_num: list[list[float]] = []
    opt_ids: list[list[list[int]]] = []
    opt_num: list[list[list[float]]] = []
    mask: list[list[float]] = []
    pick: list[int] = []
    weight: list[float] = []
    val_mask: list[bool] = []
    record_type: list[str] = []
    tag_sets: list[list[str]] = []
    examples: list[dict[str, Any]] = []

    for item in rows:
        row = item["row"]
        options = item["options"]
        st = [_stable_id(tok, args.hash_dim) for tok in _state_tokens(row)[: args.max_state_tokens]]
        st += [0] * (args.max_state_tokens - len(st))
        state_ids.append(st)
        state_num.append(_state_num(row, args.max_options))
        opt_row: list[list[int]] = []
        opt_num_row: list[list[float]] = []
        mask_row = [0.0] * args.max_options
        for pos in range(args.max_options):
            if pos < len(options) and isinstance(options[pos], dict):
                toks = [_stable_id(tok, args.hash_dim) for tok in _option_tokens(options[pos])[: args.max_option_tokens]]
                toks += [0] * (args.max_option_tokens - len(toks))
                opt_row.append(toks)
                opt_num_row.append(_option_num(options[pos], args.max_options))
                mask_row[pos] = 1.0
            else:
                opt_row.append([0] * args.max_option_tokens)
                opt_num_row.append([0.0] * 5)
        opt_ids.append(opt_row)
        opt_num.append(opt_num_row)
        mask.append(mask_row)
        pick.append(int(item["pick"]))
        sample_weight = float(row.get("sample_weight", 1.0))
        if not math.isfinite(sample_weight) or sample_weight <= 0:
            raise ValueError("sample_weight must be finite and strictly positive")
        # A label-derived weight is allowed only in the loss, never _batch().
        weight.append(sample_weight)
        val_mask.append(item["key"] in valid_groups)
        record_type.append(str(row.get("record_type") or "unknown"))
        tag_sets.append([str(tag) for tag in row.get("features") or []])
        examples.append(
            {
                "record_type": str(row.get("record_type") or "unknown"),
                "source": row.get("source"),
                "episode_id": row.get("episode_id"),
                "game_index": row.get("game_index"),
                "event_index": row.get("event_index"),
                "turn": row.get("turn"),
                "sample_weight": float(row.get("sample_weight") or 1.0),
                "reward": row.get("reward"),
                "features": [str(tag) for tag in row.get("features") or []],
                "predicate": row.get("predicate"),
                "pick": int(item["pick"]),
                "chosen": _option_brief(options[int(item["pick"])]),
                "options_brief": [_option_brief(opt) for opt in options],
                "n_options": len(options),
            }
        )

    ds = {
        "state_ids": torch.tensor(state_ids, dtype=torch.long, device=device),
        "state_num": torch.tensor(state_num, dtype=torch.float32, device=device),
        "opt_ids": torch.tensor(opt_ids, dtype=torch.long, device=device),
        "opt_num": torch.tensor(opt_num, dtype=torch.float32, device=device),
        "mask": torch.tensor(mask, dtype=torch.float32, device=device),
        "pick": torch.tensor(pick, dtype=torch.long, device=device),
        "weight": torch.tensor(weight, dtype=torch.float32, device=device),
        "val_mask": torch.tensor(val_mask, dtype=torch.bool, device=device),
        "meta": {
            "feature_schema": FEATURE_SCHEMA,
            "split": {
                "strategy": "episode_id_else_entire_source",
                "groups": len(set(group_keys)),
                "train_groups": len(set(group_keys) - valid_groups),
                "val_groups": len(valid_groups),
                "group_fallback_used": split_fallback,
                "assignment_sha256": hashlib.sha256(json.dumps(
                    sorted((key, key in valid_groups) for key in set(group_keys)),
                    separators=(",", ":"),
                ).encode("utf-8")).hexdigest(),
            },
            "rows": len(rows),
            "skipped": dict(skipped),
            "by_type": dict(by_type),
            "record_type": record_type,
            "tag_sets": tag_sets,
            "examples": examples,
        },
    }
    return ds


class HashedOptionPrior(nn.Module):
    def __init__(self, hash_dim: int, emb_dim: int, state_num_dim: int, opt_num_dim: int, hidden: int):
        super().__init__()
        self.emb = nn.Embedding(hash_dim, emb_dim, padding_idx=0)
        self.state_net = nn.Sequential(
            nn.Linear(emb_dim + state_num_dim, hidden),
            nn.SiLU(),
            nn.Linear(hidden, hidden),
            nn.SiLU(),
        )
        self.option_net = nn.Sequential(
            nn.Linear(emb_dim + opt_num_dim, hidden),
            nn.SiLU(),
            nn.Linear(hidden, hidden),
            nn.SiLU(),
        )
        self.score = nn.Sequential(nn.Linear(hidden * 2, hidden), nn.SiLU(), nn.Linear(hidden, 1))

    @staticmethod
    def _mean_embed(emb: torch.Tensor, ids: torch.Tensor) -> torch.Tensor:
        mask = (ids != 0).float().unsqueeze(-1)
        denom = mask.sum(dim=-2).clamp_min(1.0)
        return (emb * mask).sum(dim=-2) / denom

    def forward(self, state_ids, state_num, opt_ids, opt_num, mask):
        state_emb = self._mean_embed(self.emb(state_ids), state_ids)
        state = self.state_net(torch.cat([state_emb, state_num], dim=-1))
        opt_emb = self._mean_embed(self.emb(opt_ids), opt_ids)
        opt = self.option_net(torch.cat([opt_emb, opt_num], dim=-1))
        expanded = state.unsqueeze(1).expand(-1, opt.shape[1], -1)
        logits = self.score(torch.cat([expanded, opt], dim=-1)).squeeze(-1)
        return logits.masked_fill(mask < 0.5, -1e9)


def _batch(ds: dict[str, Any], idx: torch.Tensor) -> tuple[torch.Tensor, ...]:
    return (
        ds["state_ids"][idx],
        ds["state_num"][idx],
        ds["opt_ids"][idx],
        ds["opt_num"][idx],
        ds["mask"][idx],
    )


def evaluate(model: nn.Module, ds: dict[str, Any], idx: torch.Tensor, batch_size: int) -> dict[str, float]:
    model.eval()
    total = 0
    loss_sum = 0.0
    hit1 = 0
    hit3 = 0
    weight_sum = 0.0
    with torch.no_grad():
        for start in range(0, idx.numel(), batch_size):
            b = idx[start : start + batch_size]
            logits = model(*_batch(ds, b))
            pick = ds["pick"][b]
            weight = ds["weight"][b]
            loss = F.cross_entropy(logits.float(), pick, reduction="none")
            loss_sum += float((loss * weight).sum().item())
            weight_sum += float(weight.sum().item())
            k = min(3, logits.shape[1])
            top = logits.topk(k, dim=-1).indices
            hit1 += int((top[:, 0] == pick).sum().item())
            hit3 += int((top == pick.unsqueeze(1)).any(dim=1).sum().item())
            total += int(b.numel())
    return {
        "rows": float(total),
        "weighted_ce": loss_sum / max(weight_sum, 1e-9),
        "top1": hit1 / max(total, 1),
        "top3": hit3 / max(total, 1),
    }


def evaluate_groups(model: nn.Module, ds: dict[str, Any], idx: torch.Tensor, batch_size: int) -> dict[str, dict[str, float]]:
    meta = ds["meta"]
    idx_cpu = idx.detach().cpu().tolist()
    by_type: defaultdict[str, list[int]] = defaultdict(list)
    by_tag: defaultdict[str, list[int]] = defaultdict(list)
    for i in idx_cpu:
        by_type[meta["record_type"][i]].append(i)
        for tag in meta["tag_sets"][i]:
            if tag in {
                "bench_empty_seen",
                "lucario_ready",
                "engine_play_not_legal",
                "active_hp_le30",
                "bc",
                "early",
                "weak4_trace",
                "turbo_legal",
                "turbo_rescue_like_legal",
                "no_route_candidate_event",
                "legal_route_candidate_event",
                "active_cinderace",
            }:
                by_tag[f"tag:{tag}"].append(i)
    out: dict[str, dict[str, float]] = {}
    device = idx.device
    for name, rows in sorted(by_type.items()):
        out[f"type:{name}"] = evaluate(model, ds, torch.tensor(rows, dtype=torch.long, device=device), batch_size)
    for name, rows in sorted(by_tag.items()):
        if len(rows) >= 10:
            out[name] = evaluate(model, ds, torch.tensor(rows, dtype=torch.long, device=device), batch_size)
    return out


def collect_val_misses(model: nn.Module, ds: dict[str, Any], idx: torch.Tensor, batch_size: int, limit: int) -> list[dict[str, Any]]:
    examples = ds["meta"]["examples"]
    misses: list[dict[str, Any]] = []
    model.eval()
    with torch.no_grad():
        for start in range(0, idx.numel(), batch_size):
            b = idx[start : start + batch_size]
            logits = model(*_batch(ds, b))
            picks = ds["pick"][b]
            top = logits.topk(min(3, logits.shape[1]), dim=-1)
            for row_i, abs_idx in enumerate(b.detach().cpu().tolist()):
                pick = int(picks[row_i].detach().cpu().item())
                pred = int(top.indices[row_i, 0].detach().cpu().item())
                if pred == pick:
                    continue
                option_scores = logits[row_i].detach().cpu()
                ex = dict(examples[abs_idx])
                chosen_score = float(option_scores[pick].item())
                pred_score = float(option_scores[pred].item())
                options_brief = ex.get("options_brief") or []
                predicted = options_brief[pred] if 0 <= pred < len(options_brief) else {}
                ex.update(
                    {
                        "predicted_position": pred,
                        "predicted": predicted,
                        "chosen_position": pick,
                        "chosen_logit": chosen_score,
                        "predicted_logit": pred_score,
                        "logit_gap": pred_score - chosen_score,
                        "top3_positions": [int(x) for x in top.indices[row_i].detach().cpu().tolist()],
                        "sort_key": float(ex.get("sample_weight") or 1.0) * max(0.0, pred_score - chosen_score + 1.0),
                    }
                )
                misses.append(ex)
    misses.sort(key=lambda row: (float(row.get("sort_key") or 0.0), float(row.get("sample_weight") or 0.0)), reverse=True)
    for row in misses:
        row.pop("sort_key", None)
    return misses[:limit]


def train(args: argparse.Namespace) -> dict[str, Any]:
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    if args.device == "cuda":
        device = torch.device("cuda")
    elif args.device == "cpu":
        device = torch.device("cpu")
    else:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    ds = load_dataset(args, device)
    val_idx = torch.nonzero(ds["val_mask"], as_tuple=False).squeeze(1)
    train_idx = torch.nonzero(~ds["val_mask"], as_tuple=False).squeeze(1)
    model = HashedOptionPrior(
        hash_dim=args.hash_dim,
        emb_dim=args.emb_dim,
        state_num_dim=ds["state_num"].shape[1],
        opt_num_dim=ds["opt_num"].shape[2],
        hidden=args.hidden,
    ).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    history: list[dict[str, float]] = []
    gen = torch.Generator(device=device).manual_seed(args.seed + 911)
    for epoch in range(args.epochs):
        model.train()
        perm = train_idx[torch.randperm(train_idx.numel(), generator=gen, device=device)]
        loss_sum = 0.0
        weight_sum = 0.0
        for start in range(0, perm.numel(), args.batch_size):
            b = perm[start : start + args.batch_size]
            logits = model(*_batch(ds, b))
            pick = ds["pick"][b]
            weight = ds["weight"][b]
            loss_each = F.cross_entropy(logits.float(), pick, reduction="none")
            loss = (loss_each * weight).sum() / weight.sum().clamp_min(1e-9)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            loss_sum += float((loss_each.detach() * weight).sum().item())
            weight_sum += float(weight.sum().item())
        train_metrics = evaluate(model, ds, train_idx, args.batch_size)
        val_metrics = evaluate(model, ds, val_idx, args.batch_size)
        history.append(
            {
                "epoch": float(epoch + 1),
                "train_loss": loss_sum / max(weight_sum, 1e-9),
                "train_top1": train_metrics["top1"],
                "val_top1": val_metrics["top1"],
                "val_top3": val_metrics["top3"],
                "val_weighted_ce": val_metrics["weighted_ce"],
            }
        )
    groups = evaluate_groups(model, ds, val_idx, args.batch_size)
    misses = collect_val_misses(model, ds, val_idx, args.batch_size, args.miss_limit)
    out_dir = _resolve(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    model_path = out_dir / "arch_replay_curriculum_sample_prior.pt"
    torch.save(
        {
            "feature_schema": FEATURE_SCHEMA,
            "state_dict": model.state_dict(),
            "args": vars(args),
            "device": str(device),
            "history": history,
            "meta": ds["meta"],
        },
        model_path,
    )
    return {
        "feature_schema": FEATURE_SCHEMA,
        "split": ds["meta"]["split"],
        "device": str(device),
        "model_path": _rel(model_path),
        "rows": int(ds["meta"]["rows"]),
        "train_rows": int(train_idx.numel()),
        "val_rows": int(val_idx.numel()),
        "skipped": ds["meta"]["skipped"],
        "by_type": ds["meta"]["by_type"],
        "history": history,
        "final_train": evaluate(model, ds, train_idx, args.batch_size),
        "final_val": evaluate(model, ds, val_idx, args.batch_size),
        "val_groups": groups,
        "top_val_misses": misses,
    }


def _fmt_pct(value: float) -> str:
    return f"{100.0 * value:.2f}%"


def render(payload: dict[str, Any]) -> str:
    meta = payload["meta"]
    result = payload["result"]
    val = result["final_val"]
    lines = [
        "# Arch Replay Curriculum Sample Prior",
        "",
        f"- generated_utc: `{meta['generated_utc']}`",
        f"- data: `{meta['data']}`",
        f"- data_sha256: `{str(meta.get('data_sha256') or '')[:12]}`",
        f"- manifest: `{meta['manifest']}`",
        f"- device: `{result['device']}`",
        f"- rows: `{result['rows']}` train `{result['train_rows']}` val `{result['val_rows']}`",
        f"- model: `{result['model_path']}`",
        f"- feature_schema: `{result['feature_schema']}`",
        f"- holdout: `{result['split']['strategy']}`; "
        f"train groups `{result['split']['train_groups']}`; "
        f"validation groups `{result['split']['val_groups']}`",
        "- comparability: historical checkpoints/metrics predate this leakage correction",
        "- boundary: research only; no runtime/deck/registry/package/floor/counter/submit state changed",
        "",
        "## Final Metrics",
        "",
        f"- val weighted CE: `{val['weighted_ce']:.4f}`",
        f"- val top1: `{_fmt_pct(val['top1'])}`",
        f"- val top3: `{_fmt_pct(val['top3'])}`",
        "",
        "## Validation Groups",
        "",
    ]
    for name, row in sorted(result.get("val_groups", {}).items()):
        lines.append(
            f"- `{name}` rows `{int(row['rows'])}` top1 `{_fmt_pct(row['top1'])}` "
            f"top3 `{_fmt_pct(row['top3'])}` CE `{row['weighted_ce']:.4f}`"
        )
    lines += [
        "",
        "## Row Mix",
        "",
    ]
    for key, value in (result.get("by_type") or {}).items():
        lines.append(f"- `{key}`: `{value}`")
    lines += [
        "",
        "## High-Weight Validation Misses",
        "",
    ]
    for row in (result.get("top_val_misses") or [])[:12]:
        chosen = row.get("chosen") or {}
        predicted = row.get("predicted") or {}
        lines.append(
            f"- `{row.get('record_type')}` weight `{row.get('sample_weight')}` "
            f"turn `{row.get('turn')}` pred_pos `{row.get('predicted_position')}` "
            f"pred `{predicted.get('type')}:{predicted.get('card_id')}:{predicted.get('attack_id')}` "
            f"chosen `{chosen.get('type')}:{chosen.get('card_id')}:{chosen.get('attack_id')}` "
            f"tags `{','.join(row.get('features') or [])}` gap `{row.get('logit_gap'):.3f}`"
        )
    lines += [
        "",
        "## Decision",
        "",
        f"- status: `{payload['decision']['status']}`",
        f"- read: {payload['decision']['read']}",
        f"- next_step: `{payload['decision']['next_step']}`",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default=str(DEFAULT_DATA))
    ap.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    ap.add_argument("--out-json", default=str(DEFAULT_OUT_JSON))
    ap.add_argument("--out-md", default=str(DEFAULT_OUT_MD))
    ap.add_argument("--report", default=str(DEFAULT_REPORT))
    ap.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto")
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--batch-size", type=int, default=1024)
    ap.add_argument("--hash-dim", type=int, default=8192)
    ap.add_argument("--emb-dim", type=int, default=64)
    ap.add_argument("--hidden", type=int, default=192)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--weight-decay", type=float, default=1e-4)
    ap.add_argument("--max-options", type=int, default=64)
    ap.add_argument("--max-state-tokens", type=int, default=64)
    ap.add_argument("--max-option-tokens", type=int, default=12)
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--val-fold", type=int, default=0)
    ap.add_argument("--val-frac", type=float, default=0.15,
                    help="Whole-group validation fraction only if hash folds are empty/full")
    ap.add_argument("--miss-limit", type=int, default=24)
    ap.add_argument("--seed", type=int, default=20260809)
    args = ap.parse_args()

    result = train(args)
    data = _resolve(args.data)
    manifest = _resolve(args.manifest)
    payload = {
        "schema": "arch-replay-curriculum-sample-prior-v1",
        "meta": {
            "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "script": str(Path(__file__).relative_to(ROOT)),
            "data": _rel(data),
            "data_sha256": _sha256(data),
            "manifest": _rel(manifest),
            "manifest_sha256": _sha256(manifest),
            "args": vars(args),
        },
        "boundary": {
            "research_only": True,
            "runtime_edited": False,
            "deck_files_edited": False,
            "registry_edited": False,
            "package_edited": False,
            "director_floor_edited": False,
            "submit_state_changed": False,
            "ship_authority": False,
        },
        "result": _plain(result),
        "decision": {
            "status": "CURRICULUM_OPTION_PRIOR_ONLY",
            "read": "The sample is now consumable by a weighted CUDA option-prior trainer, but this is imitation/curriculum evidence only.",
            "next_step": "mine high-loss validation mistakes into one exact predicate before any paired A/B",
        },
    }
    out_json = _resolve(args.out_json)
    out_md = _resolve(args.out_md)
    report = _resolve(args.report)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    rendered = render(payload)
    out_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    out_md.write_text(rendered, encoding="utf-8")
    report.write_text(rendered, encoding="utf-8")
    print(rendered)
    print(json.dumps({"json": _rel(out_json), "report": _rel(report), "model": result["model_path"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
