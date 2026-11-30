"""Append-only planner and training receipts."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import time
from typing import Any, Mapping


REQUIRED_TRAINING_FIELDS = frozenset(
    {
        "root_hash",
        "encoder_version",
        "candidate_population",
        "paired_world_ids",
        "transitions",
        "chance",
        "cutoffs",
        "terminal",
        "proof_status",
        "candidate_hash",
        "deck_hash",
        "engine_hash",
        "bundle_hash",
    }
)


def canonical_json(value: Mapping[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def receipt_hash(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ReceiptValidation:
    complete: bool
    missing_fields: tuple[str, ...]
    exact_eligible: bool
    reasons: tuple[str, ...]


def validate_training_receipt(receipt: Mapping[str, Any]) -> ReceiptValidation:
    missing = tuple(sorted(REQUIRED_TRAINING_FIELDS - receipt.keys()))
    reasons: list[str] = []
    if missing:
        reasons.append("missing_required_fields")
    if receipt.get("paired_denominator_complete") is not True:
        reasons.append("paired_denominator_incomplete")
    if receipt.get("cutoffs"):
        reasons.append("cutoff_present")
    if receipt.get("runtime_error"):
        reasons.append("runtime_error")
    proof = receipt.get("proof_status")
    if proof != "PROVED":
        reasons.append("not_proved")
    complete = not missing and "paired_denominator_incomplete" not in reasons
    return ReceiptValidation(
        complete=complete,
        missing_fields=missing,
        exact_eligible=complete and not reasons,
        reasons=tuple(reasons),
    )


class ReceiptStore:
    """Content-address receipts without an update or overwrite operation."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.receipts = self.root / "receipts"
        self.index = self.root / "receipt-index.jsonl"

    def append(
        self,
        receipt: Mapping[str, Any],
        *,
        kind: str = "planner",
    ) -> Path:
        payload = dict(receipt)
        digest = receipt_hash(payload)
        self.receipts.mkdir(parents=True, exist_ok=True)
        destination = self.receipts / f"{digest}.json"
        encoded = canonical_json(payload) + "\n"
        if destination.exists():
            if destination.read_text(encoding="utf-8") != encoded:
                raise RuntimeError(f"receipt hash collision at {destination}")
            return destination
        # Exclusive create makes append-only semantics observable under races.
        with destination.open("x", encoding="utf-8") as handle:
            handle.write(encoded)
        index_row = {
            "receipt_hash": digest,
            "kind": kind,
            "created_unix": time.time(),
            "path": str(destination.relative_to(self.root)),
        }
        with self.index.open("a", encoding="utf-8") as handle:
            handle.write(canonical_json(index_row) + "\n")
        return destination


def build_training_receipt(
    planner_receipt: Mapping[str, Any],
    *,
    candidate_hash: str,
    deck_hash: str,
    engine_hash: str,
    bundle_hash: str,
) -> dict[str, Any]:
    searches = tuple(planner_receipt.get("searches") or ())
    cutoffs = sorted(
        {
            cutoff
            for row in searches
            if isinstance(row, Mapping)
            for cutoff in row.get("cutoffs") or ()
        }
    )
    chance = tuple(
        {
            "world_id": row.get("world_id"),
            "candidate": row.get("candidate"),
            "nodes": row.get("chance_nodes", 0),
        }
        for row in searches
        if isinstance(row, Mapping) and row.get("chance_nodes", 0)
    )
    terminal = tuple(
        row.get("terminal")
        for row in searches
        if isinstance(row, Mapping) and row.get("terminal") is not None
    )
    return {
        "schema": "ptcg-team-training-receipt-v1",
        "root_hash": planner_receipt.get("root_hash"),
        "encoder_version": planner_receipt.get("encoder_version"),
        "candidate_population": planner_receipt.get("candidate_population", ()),
        "paired_world_ids": planner_receipt.get("paired_world_ids", ()),
        "paired_denominator_complete": planner_receipt.get(
            "paired_denominator_complete", False
        ),
        "transitions": searches,
        "chance": chance,
        "cutoffs": cutoffs,
        "terminal": terminal,
        "proof_status": planner_receipt.get("proof_status"),
        "paired_comparison": planner_receipt.get("ranked_candidates", ()),
        "runtime_error": planner_receipt.get("runtime_error"),
        "candidate_hash": candidate_hash,
        "deck_hash": deck_hash,
        "engine_hash": engine_hash,
        "bundle_hash": bundle_hash,
    }
