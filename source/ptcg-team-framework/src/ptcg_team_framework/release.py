"""Separate daily data release from full proof release."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Mapping, Sequence


class GateLevel(str, Enum):
    MINOR_DATA = "MINOR_DATA"
    MAJOR_PROOF = "MAJOR_PROOF"


@dataclass(frozen=True, slots=True)
class ReleaseEvidence:
    deck_valid: bool
    changed_loss_checkpoints: int
    improved_loss_checkpoints: int
    representative_wins: int
    regressed_wins: int
    entry_smoke: bool
    reset_smoke: bool
    exact_tar_smoke: bool
    runtime_errors: int = 0
    frozen_losses: int = 0
    recovered_losses: int = 0
    open_losses: int = 0
    paired_worlds_complete: bool = False
    terminal_continuations_complete: bool = False
    full_win_guard: bool = False
    draw_guard: bool = False
    holdout_guard: bool = False
    exact_labels: int = 0
    heuristic_labels: int = 0
    bundle_hash: str | None = None
    notes: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ReleaseReport:
    level: GateLevel
    passed: bool
    failures: tuple[str, ...]
    warnings: tuple[str, ...]


class ReleaseGate:
    def evaluate(
        self,
        evidence: ReleaseEvidence,
        level: GateLevel,
    ) -> ReleaseReport:
        failures: list[str] = []
        warnings: list[str] = []
        if not evidence.deck_valid:
            failures.append("deck_invalid")
        if evidence.changed_loss_checkpoints <= 0:
            failures.append("no_changed_loss_checkpoint")
        if evidence.improved_loss_checkpoints <= 0:
            failures.append("no_improved_loss_checkpoint")
        if evidence.improved_loss_checkpoints > evidence.changed_loss_checkpoints:
            failures.append("improvement_count_exceeds_changed_count")
        if evidence.representative_wins <= 0:
            failures.append("no_representative_win_guard")
        if evidence.regressed_wins:
            failures.append("win_regression")
        if not evidence.entry_smoke:
            failures.append("entry_smoke_failed")
        if not evidence.reset_smoke:
            failures.append("reset_smoke_failed")
        if not evidence.exact_tar_smoke:
            failures.append("exact_tar_smoke_failed")
        if evidence.runtime_errors:
            failures.append("runtime_errors")
        if not evidence.bundle_hash:
            failures.append("missing_bundle_hash")
        if evidence.heuristic_labels and not evidence.exact_labels:
            warnings.append("heuristic_only_evidence_has_no_proof_authority")

        if level is GateLevel.MAJOR_PROOF:
            if evidence.frozen_losses <= 0:
                failures.append("empty_frozen_loss_universe")
            if evidence.recovered_losses != evidence.frozen_losses:
                failures.append("not_all_frozen_losses_recovered")
            if evidence.open_losses:
                failures.append("open_losses_remain")
            if not evidence.paired_worlds_complete:
                failures.append("paired_worlds_incomplete")
            if not evidence.terminal_continuations_complete:
                failures.append("terminal_continuations_incomplete")
            if not evidence.full_win_guard:
                failures.append("full_win_guard_failed")
            if not evidence.draw_guard:
                failures.append("draw_guard_failed")
            if not evidence.holdout_guard:
                failures.append("holdout_guard_failed")
            if evidence.exact_labels <= 0:
                failures.append("no_exact_proof_labels")
        return ReleaseReport(level, not failures, tuple(failures), tuple(warnings))


def validate_append_only_manifest_chain(
    manifests: Sequence[Mapping[str, object]],
) -> tuple[str, ...]:
    """Every later frozen universe must contain every earlier member/hash."""

    failures: list[str] = []
    prior: dict[str, str] = {}
    for index, manifest in enumerate(manifests):
        rows = manifest.get("members")
        if not isinstance(rows, list):
            failures.append(f"manifest[{index}] missing members list")
            continue
        current: dict[str, str] = {}
        for row in rows:
            if not isinstance(row, Mapping):
                failures.append(f"manifest[{index}] has malformed member")
                continue
            identity = row.get("id")
            digest = row.get("hash")
            if not isinstance(identity, str) or not isinstance(digest, str):
                failures.append(f"manifest[{index}] member lacks id/hash")
                continue
            current[identity] = digest
        for identity, digest in prior.items():
            if current.get(identity) != digest:
                failures.append(f"manifest[{index}] rewrites or removes {identity}")
        prior = current
    return tuple(failures)
