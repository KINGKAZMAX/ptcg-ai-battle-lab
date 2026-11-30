"""Optional learned prior boundary with no candidate pruning authority."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Mapping, Sequence, TypeVar

from .contracts import OptionalScorer


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class PriorRank(Generic[T]):
    candidate: T
    prior: float


def rank_with_optional_prior(
    candidates: Sequence[tuple[T, Mapping[str, float]]],
    scorer: OptionalScorer | None = None,
) -> tuple[PriorRank[T], ...]:
    """Rank all candidates; scorer failure becomes a zero-prior stable tie."""

    rows: list[PriorRank[T]] = []
    for candidate, features in candidates:
        prior = 0.0
        if scorer is not None:
            try:
                prior = float(scorer.score(features))
            except Exception:
                prior = 0.0
        rows.append(PriorRank(candidate, prior))
    return tuple(
        row
        for _, row in sorted(
            enumerate(rows),
            key=lambda item: (-item[1].prior, item[0]),
        )
    )
