#!/usr/bin/env python3
"""Train a research-only Arch opening route-availability prior.

This consumes ``build_arch_opening_route_curriculum.py`` output. It predicts
route-starved and loss-risk buckets from actor-public opening features so the
next miner can focus on hand-checkable replacement denominators.

Research-only: no runtime policy, decks, registry, package, director floors,
submit counters, or Kaggle state are edited.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import torch


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
DEFAULT_INPUT = ROOT / "recordings" / "imitation" / "arch_route_availability_curriculum_20260809.jsonl"
DEFAULT_OUT_DIR = ROOT / "artifacts" / "arch_route_availability_prior_20260809"
DEFAULT_OUT_JSON = ROOT / "recordings" / "intel" / "arch_route_availability_prior_20260809.json"
DEFAULT_OUT_MD = ROOT / "recordings" / "intel" / "arch_route_availability_prior_20260809.md"
DEFAULT_REPORT = ROOT / "report" / "CODEX_ARCH_ROUTE_AVAILABILITY_PRIOR_20260809.md"
DEFAULT_FRAMEWORK = WORKSPACE / "ptcg-team-framework"
DEFAULT_RECEIPT_ROOT = ROOT / "recordings" / "framework_rl" / "archaludon_public"

TARGETS = ("route_failure", "loss")
VARIANTS = ("state", "state_action")
TARGET_LEAK_PREFIXES = ("result_", "route_ready_", "attacker_ready_")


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


def _plain(obj: Any) -> Any:
    if isinstance(obj, Counter):
        return dict(obj)
    if isinstance(obj, defaultdict):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, dict):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_plain(v) for v in obj]
    return obj


def _safe(text: Any) -> str:
    value = str(text if text is not None else "none").strip().lower()
    value = value.encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^a-z0-9_.:-]+", "_", value).strip("_")
    return value or "none"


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


def _bucket(value: Any, key: str, cuts: tuple[int, ...]) -> list[str]:
    val = _as_int(value)
    out: list[str] = []
    for cut in cuts:
        if val <= cut:
            out.append(f"{key}_le{cut}")
    if cuts and val > cuts[-1]:
        out.append(f"{key}_gt{cuts[-1]}")
    return out


def _score_bucket(value: Any) -> str:
    score = _as_int(value)
    if score <= 0:
        return "score_le0"
    if score <= 2500:
        return "score_le2500"
    if score <= 10000:
        return "score_le10000"
    if score <= 20000:
        return "score_le20000"
    return "score_gt20000"


def _auc(scores: list[float], labels: list[int]) -> float | None:
    pos = sum(labels)
    neg = len(labels) - pos
    if pos <= 0 or neg <= 0:
        return None
    ranked = sorted(zip(scores, labels), key=lambda row: row[0])
    rank_sum = 0.0
    for rank, (_score, label) in enumerate(ranked, start=1):
        if label:
            rank_sum += rank
    return (rank_sum - pos * (pos + 1) / 2.0) / (pos * neg)


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _std(values: list[float]) -> float:
    if len(values) <= 1:
        return 0.0
    avg = _mean(values)
    return math.sqrt(sum((value - avg) ** 2 for value in values) / (len(values) - 1))


def _wr(rows: list[dict[str, Any]]) -> dict[str, Any]:
    decided = [row for row in rows if row.get("won") in {True, False}]
    wins = sum(1 for row in decided if row.get("won") is True)
    n = len(decided)
    p = wins / n if n else 0.0
    return {
        "games": n,
        "wins": wins,
        "losses": n - wins,
        "wr_pct": 100.0 * p if n else None,
        "se_pct": 100.0 * math.sqrt(max(p * (1.0 - p), 1e-9) / n) if n else None,
    }


def _copy_boundary(row: dict[str, Any]) -> dict[str, Any]:
    boundary = dict(row.get("boundary") or {})
    boundary.setdefault("research_only", True)
    boundary.setdefault("exact_eligible", False)
    boundary.setdefault("ship_authority", False)
    boundary.setdefault("runtime_edited", False)
    boundary.setdefault("deck_files_edited", False)
    boundary.setdefault("registry_edited", False)
    boundary.setdefault("package_edited", False)
    boundary.setdefault("director_floor_edited", False)
    boundary.setdefault("submit_state_changed", False)
    return boundary


def _example_to_row(parent: dict[str, Any], example: dict[str, Any], idx: int) -> dict[str, Any]:
    chosen = example.get("chosen") or {}
    active = example.get("active") or {}
    opp_active = example.get("opp_active") or {}
    legal_families = example.get("legal_families") or {}
    best_non_attach = example.get("best_non_attach") or {}
    opening = {
        "chosen_family": chosen.get("family"),
        "chosen_card_id": chosen.get("card_id"),
        "chosen_attack_id": None,
        "chosen_score": chosen.get("score"),
        "chosen_target_id": chosen.get("target_id"),
        "active_id": active.get("id"),
        "active_energy": active.get("energy"),
        "opp_active_id": opp_active.get("id"),
        "engine_play_legal": False,
        "attack_legal": bool(legal_families.get("attack")),
        "direct_basic_play_legal": bool(legal_families.get("bench_basic")),
        "body_search_legal": bool(
            legal_families.get("body_search")
            or legal_families.get("ultra_ball")
            or legal_families.get("pokegear")
            or legal_families.get("poke_pad")
        ),
        "best_positive_alt_family": best_non_attach.get("family"),
        "best_positive_alt_score": best_non_attach.get("score"),
        "positive_constructive_alt": False,
        "legal_families": legal_families,
    }
    return {
        "schema": parent.get("schema"),
        "record_type": "top1_route_starvation_example",
        "source": parent.get("source"),
        "game_id": example.get("game_index", idx),
        "opponent": "top1_majkel_lucario_current_20260809",
        "won": bool(example.get("won", False)),
        "result": example.get("result") or "loss",
        "result_reason": example.get("result_reason") or "unknown",
        "label": parent.get("label"),
        "target_bucket": parent.get("target_bucket"),
        "turn": example.get("turn"),
        "features": [
            "bench_empty_seen",
            "engine_play_not_legal",
            f"chosen_{_safe(chosen.get('family'))}",
            f"active_{_as_int(active.get('id'))}",
            f"opp_active_{_as_int(opp_active.get('id'))}",
        ],
        "opening": opening,
        "sample_weight": 1.0,
        "boundary": _copy_boundary(parent),
    }


def load_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8-sig") as handle:
        for line_idx, line in enumerate(handle):
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("opening"):
                row["_row_id"] = len(rows)
                rows.append(row)
            for idx, example in enumerate(((row.get("aggregate") or {}).get("examples") or [])):
                expanded = _example_to_row(row, example, idx)
                expanded["_row_id"] = len(rows)
                rows.append(expanded)
    return rows


def _base_features(row: dict[str, Any], *, variant: str, include_opponent: bool) -> set[str]:
    feats: set[str] = set()
    opening = row.get("opening") or {}
    for feat in _bucket(row.get("turn"), "turn", (2, 4, 6, 8)):
        feats.add(f"state:{feat}")
    for key, cuts in (
        ("active_energy", (0, 1, 2, 3)),
        ("line_count", (0, 1, 2)),
        ("line_energy_max", (0, 1, 2, 3)),
    ):
        if key in opening:
            for feat in _bucket(opening.get(key), key, cuts):
                feats.add(f"state:{feat}")
    for key in ("active_id", "opp_active_id"):
        value = opening.get(key)
        if value not in (None, ""):
            feats.add(f"state:{key}:{_as_int(value)}")
    for key in (
        "engine_play_legal",
        "attack_legal",
        "direct_basic_play_legal",
        "body_search_legal",
        "route_candidate_legal",
        "line_attach_legal",
        "body_play_legal",
        "arch_evolve_legal",
        "energy_attached",
    ):
        if key in opening:
            feats.add(f"state:{key}:{bool(opening.get(key))}")
    hand = opening.get("hand") or {}
    if isinstance(hand, dict):
        for key, value in sorted(hand.items()):
            if _as_int(value) > 0:
                feats.add(f"state:hand:{_safe(key)}")
    legal_families = opening.get("legal_families") or {}
    if isinstance(legal_families, dict):
        for key, value in sorted(legal_families.items()):
            if _as_int(value) > 0:
                feats.add(f"state:legal_family:{_safe(key)}")
    if include_opponent and row.get("opponent"):
        feats.add(f"state:opponent:{_safe(row.get('opponent'))}")

    if variant == "state_action":
        for key in ("chosen_family", "chosen_card_id", "chosen_attack_id", "chosen_target_id"):
            value = opening.get(key)
            if value not in (None, ""):
                feats.add(f"action:{key}:{_safe(value)}")
        feats.add(f"action:chosen_score:{_score_bucket(opening.get('chosen_score'))}")
        if opening.get("best_positive_alt_family") not in (None, ""):
            feats.add(f"action:best_alt_family:{_safe(opening.get('best_positive_alt_family'))}")
        if opening.get("best_positive_alt_score") is not None:
            feats.add(f"action:best_alt_score:{_score_bucket(opening.get('best_positive_alt_score'))}")
        if "positive_constructive_alt" in opening:
            feats.add(f"action:positive_constructive_alt:{bool(opening.get('positive_constructive_alt'))}")
    return feats


def _target(row: dict[str, Any], target: str) -> int | None:
    if target == "route_failure":
        bucket = str(row.get("target_bucket") or "")
        if bucket == "route_starved":
            return 1
        if bucket in {"route_available", "empty_bench_context"}:
            return 0
        return None
    if target == "loss":
        if row.get("won") not in {True, False}:
            return None
        return 0 if row.get("won") is True else 1
    raise KeyError(target)


def _build_dataset(
    rows: list[dict[str, Any]],
    *,
    target: str,
    variant: str,
    min_feature_count: int,
    include_opponent: bool,
) -> dict[str, Any]:
    examples: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for row in rows:
        label = _target(row, target)
        if label is None:
            continue
        feats = _base_features(row, variant=variant, include_opponent=include_opponent)
        if not feats:
            continue
        example = {
            "row": row,
            "label": label,
            "features": sorted(feats),
            "weight": max(_as_float(row.get("sample_weight"), 1.0), 0.05),
        }
        examples.append(example)
        counts.update(example["features"])
    vocab = sorted(feat for feat, count in counts.items() if count >= min_feature_count)
    return {"examples": examples, "vocab": vocab}


def _matrix(dataset: dict[str, Any], device: torch.device) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, list[str]]:
    examples = dataset["examples"]
    vocab = dataset["vocab"]
    index = {feat: idx for idx, feat in enumerate(vocab)}
    x = torch.zeros((len(examples), len(vocab)), dtype=torch.float32, device=device)
    y = torch.zeros((len(examples), 1), dtype=torch.float32, device=device)
    w = torch.zeros((len(examples), 1), dtype=torch.float32, device=device)
    groups: list[str] = []
    for row_idx, example in enumerate(examples):
        for feat in example["features"]:
            idx = index.get(feat)
            if idx is not None:
                x[row_idx, idx] = 1.0
        y[row_idx, 0] = float(example["label"])
        w[row_idx, 0] = float(example["weight"])
        row = example["row"]
        game_id = row.get("game_id")
        if game_id in (None, "", -1):
            game_id = row.get("_row_id")
        groups.append(f"{row.get('source')}|{row.get('opponent')}|{game_id}")
    if w.numel():
        w = w / torch.clamp(w.mean(), min=1e-6)
    return x, y, w, groups


def _folds(groups: list[str], folds: int) -> list[tuple[list[int], list[int]]]:
    unique = sorted(set(groups))
    group_fold = {group: idx % folds for idx, group in enumerate(unique)}
    out: list[tuple[list[int], list[int]]] = []
    for fold in range(folds):
        valid = [idx for idx, group in enumerate(groups) if group_fold[group] == fold]
        train = [idx for idx, group in enumerate(groups) if group_fold[group] != fold]
        out.append((train, valid))
    return out


def _train_one(
    x: torch.Tensor,
    y: torch.Tensor,
    w: torch.Tensor,
    train_idx: list[int],
    valid_idx: list[int],
    *,
    epochs: int,
    lr: float,
    weight_decay: float,
    seed: int,
) -> tuple[torch.nn.Linear, dict[str, Any]]:
    torch.manual_seed(seed)
    model = torch.nn.Linear(x.shape[1], 1, device=x.device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=weight_decay)
    train = torch.tensor(train_idx, dtype=torch.long, device=x.device)
    valid = torch.tensor(valid_idx, dtype=torch.long, device=x.device)
    y_train = y[train]
    pos = float((y_train * w[train]).sum().item())
    neg = float(((1.0 - y_train) * w[train]).sum().item())
    pos_weight = torch.tensor([neg / max(pos, 1e-6)], dtype=torch.float32, device=x.device)
    for _ in range(epochs):
        opt.zero_grad(set_to_none=True)
        raw = torch.nn.functional.binary_cross_entropy_with_logits(
            model(x[train]),
            y_train,
            pos_weight=pos_weight,
            reduction="none",
        )
        loss = (raw * w[train]).mean()
        loss.backward()
        opt.step()
    with torch.no_grad():
        probs = torch.sigmoid(model(x[valid])).detach().cpu().flatten().tolist()
    labels = [int(v) for v in y[valid].detach().cpu().flatten().tolist()]
    preds = [1 if p >= 0.5 else 0 for p in probs]
    tp = sum(1 for pred, label in zip(preds, labels) if pred == 1 and label == 1)
    fp = sum(1 for pred, label in zip(preds, labels) if pred == 1 and label == 0)
    fn = sum(1 for pred, label in zip(preds, labels) if pred == 0 and label == 1)
    correct = sum(1 for pred, label in zip(preds, labels) if pred == label)
    return model, {
        "n": len(valid_idx),
        "positives": sum(labels),
        "accuracy": correct / len(labels) if labels else 0.0,
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "auc": _auc(probs, labels),
    }


def _train_full(
    dataset: dict[str, Any],
    *,
    device: torch.device,
    folds: int,
    epochs: int,
    lr: float,
    weight_decay: float,
    seed: int,
    model_path: Path,
    vocab_path: Path,
) -> dict[str, Any]:
    examples = dataset["examples"]
    vocab = dataset["vocab"]
    if len(examples) < 20 or len(vocab) < 2:
        return {"skipped": True, "reason": "too_few_examples_or_features", "examples": len(examples), "features": len(vocab)}
    x, y, w, groups = _matrix(dataset, device)
    fold_rows: list[dict[str, Any]] = []
    coefs: list[list[float]] = []
    for fold, (train_idx, valid_idx) in enumerate(_folds(groups, folds)):
        if not train_idx or not valid_idx:
            continue
        model, metrics = _train_one(
            x,
            y,
            w,
            train_idx,
            valid_idx,
            epochs=epochs,
            lr=lr,
            weight_decay=weight_decay,
            seed=seed + fold,
        )
        metrics["fold"] = fold
        fold_rows.append(metrics)
        coefs.append(model.weight.detach().cpu().flatten().tolist())
    all_idx = list(range(len(examples)))
    model, full_metrics = _train_one(
        x,
        y,
        w,
        all_idx,
        all_idx,
        epochs=epochs,
        lr=lr,
        weight_decay=weight_decay,
        seed=seed + 101,
    )
    model_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": model.state_dict(), "features": vocab, "metrics": full_metrics}, model_path)
    vocab_path.write_text(json.dumps(vocab, indent=2), encoding="utf-8")
    if not coefs:
        coefs = [model.weight.detach().cpu().flatten().tolist()]
    per_feature: list[dict[str, Any]] = []
    for idx, feat in enumerate(vocab):
        vals = [row[idx] for row in coefs]
        per_feature.append({"feature": feat, "mean_coef": _mean(vals), "std_coef": _std(vals)})
    pos = int(y.detach().cpu().sum().item())
    aucs = [row["auc"] for row in fold_rows if row.get("auc") is not None]
    return {
        "skipped": False,
        "examples": len(examples),
        "positives": pos,
        "prevalence_pct": 100.0 * pos / len(examples) if examples else 0.0,
        "features": len(vocab),
        "folds": fold_rows,
        "mean_auc": _mean([float(v) for v in aucs]),
        "std_auc": _std([float(v) for v in aucs]),
        "full_metrics": full_metrics,
        "model_path": _rel(model_path),
        "vocab_path": _rel(vocab_path),
        "top_positive": sorted(per_feature, key=lambda row: row["mean_coef"], reverse=True)[:16],
        "top_negative": sorted(per_feature, key=lambda row: row["mean_coef"])[:16],
    }


def _score_examples(model_blob: dict[str, Any], examples: list[dict[str, Any]], *, variant: str, include_opponent: bool) -> list[dict[str, Any]]:
    model_path = _resolve(model_blob["model_path"])
    checkpoint = torch.load(model_path, map_location="cpu", weights_only=False)
    vocab = list(checkpoint["features"])
    index = {feat: idx for idx, feat in enumerate(vocab)}
    model = torch.nn.Linear(len(vocab), 1)
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    out: list[dict[str, Any]] = []
    for row in examples:
        feats = _base_features(row, variant=variant, include_opponent=include_opponent)
        x = torch.zeros((1, len(vocab)), dtype=torch.float32)
        for feat in feats:
            idx = index.get(feat)
            if idx is not None:
                x[0, idx] = 1.0
        with torch.no_grad():
            score = float(torch.sigmoid(model(x)).item())
        out.append({"row": row, "score": score})
    return out


def _group_key(row: dict[str, Any]) -> str:
    opening = row.get("opening") or {}
    parts = [
        f"active{opening.get('active_id', 'none')}",
        f"opp{opening.get('opp_active_id', 'none')}",
        f"chosen{_safe(opening.get('chosen_family') or opening.get('chosen'))}",
        f"card{opening.get('chosen_card_id', 'none')}",
        f"target{opening.get('chosen_target_id', 'none')}",
        f"alt{_safe(opening.get('best_positive_alt_family'))}",
    ]
    return "|".join(parts)


def _queue(rows: list[dict[str, Any]], models: dict[str, Any], *, include_opponent: bool, top_n: int) -> dict[str, Any]:
    route_model = ((models.get("route_failure") or {}).get("state") or {})
    if route_model.get("skipped"):
        return {"skipped": True, "reason": "route_failure_state_model_skipped"}
    scored = _score_examples(route_model, rows, variant="state", include_opponent=include_opponent)

    high_constructive: dict[str, list[dict[str, Any]]] = defaultdict(list)
    starved: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in scored:
        row = item["row"]
        opening = row.get("opening") or {}
        enriched = {
            "score": item["score"],
            "won": row.get("won"),
            "record_type": row.get("record_type"),
            "target_bucket": row.get("target_bucket"),
            "label": row.get("label"),
            "source": row.get("source"),
            "game_id": row.get("game_id"),
            "turn": row.get("turn"),
            "opening": {
                "active_id": opening.get("active_id"),
                "opp_active_id": opening.get("opp_active_id"),
                "chosen_family": opening.get("chosen_family") or opening.get("chosen"),
                "chosen_card_id": opening.get("chosen_card_id"),
                "chosen_target_id": opening.get("chosen_target_id"),
                "best_positive_alt_family": opening.get("best_positive_alt_family"),
                "positive_constructive_alt": opening.get("positive_constructive_alt"),
            },
        }
        if row.get("target_bucket") == "route_starved":
            starved[_group_key(row)].append(enriched)
        if opening.get("positive_constructive_alt") is True:
            high_constructive[_group_key(row)].append(enriched)

    def summarise(groups: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for key, vals in groups.items():
            score_avg = _mean([float(v["score"]) for v in vals])
            decided = [v for v in vals if v.get("won") in {True, False}]
            wins = sum(1 for v in decided if v.get("won") is True)
            losses = sum(1 for v in decided if v.get("won") is False)
            out.append(
                {
                    "key": key,
                    "rows": len(vals),
                    "avg_route_failure_score": score_avg,
                    "wins": wins,
                    "losses": losses,
                    "wr_pct": 100.0 * wins / (wins + losses) if wins + losses else None,
                    "examples": sorted(vals, key=lambda v: v["score"], reverse=True)[:3],
                }
            )
        return sorted(out, key=lambda row: (row["avg_route_failure_score"], row["rows"]), reverse=True)[:top_n]

    return {
        "replacement_candidate_groups": summarise(high_constructive),
        "starved_exact_groups": summarise(starved),
        "read": (
            "Use replacement_candidate_groups to choose exact legal replacement "
            "mining. starved_exact_groups are risk denominators, not replacement "
            "rules."
        ),
    }


def _decision(models: dict[str, Any], queue: dict[str, Any]) -> dict[str, Any]:
    route_state = ((models.get("route_failure") or {}).get("state") or {})
    route_action = ((models.get("route_failure") or {}).get("state_action") or {})
    loss_state = ((models.get("loss") or {}).get("state") or {})
    state_auc = route_state.get("mean_auc")
    action_auc = route_action.get("mean_auc")
    replacement_groups = queue.get("replacement_candidate_groups") or []
    if state_auc is not None and float(state_auc) >= 0.70:
        status = "ROUTE_PRIOR_USE_FOR_MINING_QUEUE"
    else:
        status = "WEAK_ROUTE_PRIOR_CURRICULUM_ONLY"
    return {
        "status": status,
        "route_state_auc": state_auc,
        "route_state_action_auc": action_auc,
        "loss_state_auc": loss_state.get("mean_auc"),
        "replacement_group_count": len(replacement_groups),
        "next_step": (
            "Mine the top replacement_candidate_groups with an exact hand/legal "
            "denominator. Do not wire learned scores into runtime."
        ),
    }


def _store_receipts(payload: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    if not args.framework_receipts:
        return {"ok": False, "skipped": True, "reason": "disabled"}
    framework_root = _resolve(args.framework_root)
    try:
        src = framework_root / "src"
        if str(src) not in sys.path:
            sys.path.insert(0, str(src))
        from ptcg_team_framework.receipts import (  # noqa: WPS433
            ReceiptStore,
            receipt_hash,
            validate_training_receipt,
        )
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    receipt_payload = {
        "schema": "arch-route-availability-prior-receipt-v1",
        "generated_utc": payload["meta"]["generated_utc"],
        "source_sha256": payload["meta"].get("source_sha256"),
        "summary": payload["summary"],
        "decision": payload["decision"],
        "queue": payload["mining_queue"],
        "boundary": payload["boundary"],
    }
    root_hash = receipt_hash(receipt_payload)
    training_boundary = {
        "schema": "ptcg-team-training-receipt-v1",
        "root_hash": root_hash,
        "encoder_version": "arch-route-availability-prior-v1",
        "candidate_population": [row["key"] for row in (payload["mining_queue"].get("replacement_candidate_groups") or [])],
        "paired_world_ids": [],
        "paired_denominator_complete": False,
        "transitions": [],
        "chance": [],
        "cutoffs": [
            "observational_curriculum_training",
            "no_counterfactual_ab",
            "not_runtime_wired",
            "not_ship_authority",
        ],
        "terminal": [],
        "proof_status": "OPEN",
        "paired_comparison": [],
        "runtime_error": None,
        "candidate_hash": root_hash,
        "deck_hash": "archaludon_current_bc53_route_curriculum",
        "engine_hash": "current-local-cg-not-bound",
        "bundle_hash": "none",
    }
    store = ReceiptStore(_resolve(args.receipt_root))
    prior_path = store.append(receipt_payload, kind="arch_route_availability_prior")
    boundary_path = store.append(training_boundary, kind="training_boundary")
    validation = validate_training_receipt(training_boundary)
    return {
        "ok": True,
        "prior_receipt": _rel(prior_path),
        "prior_receipt_hash": prior_path.stem,
        "training_boundary": _rel(boundary_path),
        "training_boundary_hash": boundary_path.stem,
        "training_validation": {
            "complete": validation.complete,
            "missing_fields": validation.missing_fields,
            "exact_eligible": validation.exact_eligible,
            "reasons": validation.reasons,
        },
    }


def render(payload: dict[str, Any]) -> str:
    lines: list[str] = ["# Arch Route Availability Prior", ""]
    meta = payload["meta"]
    for key in ("generated_utc", "source", "source_sha256", "out_dir", "device", "rows", "train_rows"):
        value = meta.get(key)
        if key == "source_sha256" and value:
            value = str(value)[:12]
        lines.append(f"- {key}: `{value}`")
    lines.append("- boundary: research only; no runtime/deck/registry/package/floor/submit state changed")
    lines.append("")
    lines.append("## Targets")
    lines.append("| target | variant | rows | positives | prevalence | features | mean AUC | std AUC |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|")
    for target in TARGETS:
        for variant in VARIANTS:
            row = payload["models"][target][variant]
            if row.get("skipped"):
                lines.append(f"| `{target}` | `{variant}` | {row.get('examples', 0)} | - | - | {row.get('features', 0)} | skipped | - |")
                continue
            lines.append(
                f"| `{target}` | `{variant}` | {row['examples']} | {row['positives']} | "
                f"{row['prevalence_pct']:.2f}% | {row['features']} | {row['mean_auc']:.3f} | {row['std_auc']:.3f} |"
            )
    lines.append("")
    lines.append("## Route Failure Coefficients")
    for variant in VARIANTS:
        row = payload["models"]["route_failure"][variant]
        if row.get("skipped"):
            continue
        lines.append(f"### {variant}")
        lines.append("| route-risk feature | coef | protective feature | coef |")
        lines.append("|---|---:|---|---:|")
        pos = row.get("top_positive") or []
        neg = row.get("top_negative") or []
        for idx in range(min(8, len(pos), len(neg))):
            lines.append(
                f"| `{pos[idx]['feature']}` | {pos[idx]['mean_coef']:.3f} | "
                f"`{neg[idx]['feature']}` | {neg[idx]['mean_coef']:.3f} |"
            )
        lines.append("")
    queue = payload["mining_queue"]
    lines.append("## Replacement Mining Queue")
    lines.append("| key | rows | avg route-failure score | WR | top example |")
    lines.append("|---|---:|---:|---:|---|")
    for row in (queue.get("replacement_candidate_groups") or [])[:12]:
        wins = row.get("wins", 0)
        losses = row.get("losses", 0)
        wr = "n/a" if row.get("wr_pct") is None else f"{row['wr_pct']:.2f}% ({wins}/{wins + losses})"
        ex = (row.get("examples") or [{}])[0]
        lines.append(
            f"| `{row['key']}` | {row['rows']} | {row['avg_route_failure_score']:.3f} | "
            f"{wr} | `{ex.get('record_type')}#{ex.get('game_id')}` |"
        )
    lines.append("")
    lines.append("## Starved Exact Groups")
    lines.append("| key | rows | avg route-failure score | WR |")
    lines.append("|---|---:|---:|---:|")
    for row in (queue.get("starved_exact_groups") or [])[:12]:
        wins = row.get("wins", 0)
        losses = row.get("losses", 0)
        wr = "n/a" if row.get("wr_pct") is None else f"{row['wr_pct']:.2f}% ({wins}/{wins + losses})"
        lines.append(f"| `{row['key']}` | {row['rows']} | {row['avg_route_failure_score']:.3f} | {wr} |")
    receipts = payload.get("framework_receipts") or {}
    lines.append("")
    lines.append("## Framework Receipts")
    lines.append(f"- ok: `{receipts.get('ok')}`")
    if receipts.get("ok"):
        lines.append(f"- prior receipt: `{receipts.get('prior_receipt')}`")
        lines.append(f"- prior receipt hash: `{receipts.get('prior_receipt_hash')}`")
        lines.append(f"- training boundary: `{receipts.get('training_boundary')}`")
        validation = receipts.get("training_validation") or {}
        lines.append(f"- exact eligible: `{validation.get('exact_eligible')}`; reasons: `{', '.join(validation.get('reasons') or [])}`")
    elif receipts.get("error"):
        lines.append(f"- error: `{receipts.get('error')}`")
    decision = payload["decision"]
    lines.append("")
    lines.append("## Decision")
    lines.append(f"- status: `{decision['status']}`")
    lines.append(f"- next_step: `{decision['next_step']}`")
    lines.append("- read: This is a mining/sampling prior only. It cannot authorize runtime wiring or submission.")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", default=str(DEFAULT_INPUT))
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    ap.add_argument("--out-json", default=str(DEFAULT_OUT_JSON))
    ap.add_argument("--out-md", default=str(DEFAULT_OUT_MD))
    ap.add_argument("--report", default=str(DEFAULT_REPORT))
    ap.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto")
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--epochs", type=int, default=320)
    ap.add_argument("--lr", type=float, default=0.04)
    ap.add_argument("--weight-decay", type=float, default=0.01)
    ap.add_argument("--min-feature-count", type=int, default=5)
    ap.add_argument("--queue-top-n", type=int, default=24)
    ap.add_argument("--seed", type=int, default=20260809)
    ap.add_argument("--include-opponent", action="store_true")
    ap.add_argument("--framework-root", default=str(DEFAULT_FRAMEWORK))
    ap.add_argument("--receipt-root", default=str(DEFAULT_RECEIPT_ROOT))
    ap.add_argument("--framework-receipts", action=argparse.BooleanOptionalAction, default=True)
    args = ap.parse_args()

    source = _resolve(args.input)
    rows = load_rows(source)
    if not rows:
        raise SystemExit("no opening rows in curriculum")
    dev_name = "cuda" if args.device == "auto" and torch.cuda.is_available() else args.device
    if dev_name == "auto":
        dev_name = "cpu"
    device = torch.device(dev_name)
    out_dir = _resolve(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    models: dict[str, Any] = {}
    for target in TARGETS:
        models[target] = {}
        for variant in VARIANTS:
            dataset = _build_dataset(
                rows,
                target=target,
                variant=variant,
                min_feature_count=args.min_feature_count,
                include_opponent=args.include_opponent,
            )
            tag = f"{target}_{variant}"
            models[target][variant] = _train_full(
                dataset,
                device=device,
                folds=args.folds,
                epochs=args.epochs,
                lr=args.lr,
                weight_decay=args.weight_decay,
                seed=args.seed + len(models[target]),
                model_path=out_dir / f"{tag}.pt",
                vocab_path=out_dir / f"{tag}_vocab.json",
            )

    summary = {
        "rows": len(rows),
        "by_record_type": Counter(str(row.get("record_type")) for row in rows),
        "by_bucket": Counter(str(row.get("target_bucket")) for row in rows),
        "wr_by_bucket": {
            bucket: _wr([row for row in rows if str(row.get("target_bucket")) == bucket])
            for bucket in sorted({str(row.get("target_bucket")) for row in rows})
        },
    }
    queue = _queue(rows, models, include_opponent=args.include_opponent, top_n=args.queue_top_n)
    decision = _decision(models, queue)
    payload = {
        "schema": "arch-route-availability-prior-v1",
        "meta": {
            "generated_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
            "source": _rel(source),
            "source_sha256": _sha256(source),
            "out_dir": _rel(out_dir),
            "device": str(device),
            "rows": summary["rows"],
            "train_rows": sum(1 for row in rows if row.get("opening")),
            "script": str(Path(__file__).relative_to(ROOT)),
            "epochs": args.epochs,
            "folds": args.folds,
            "min_feature_count": args.min_feature_count,
            "include_opponent": args.include_opponent,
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
        "summary": summary,
        "models": models,
        "mining_queue": queue,
        "decision": decision,
    }
    payload["framework_receipts"] = _store_receipts(payload, args)
    rendered = render(payload)
    out_json = _resolve(args.out_json)
    out_md = _resolve(args.out_md)
    report = _resolve(args.report)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    report.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(_plain(payload), indent=2), encoding="utf-8")
    out_md.write_text(rendered, encoding="utf-8")
    report.write_text(rendered, encoding="utf-8")
    print(rendered)
    print(f"wrote {out_json}")
    print(f"wrote {out_md}")
    print(f"wrote {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
