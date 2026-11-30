"""Deck-independent strategic invariants used by adapters and fixtures."""

from __future__ import annotations

from typing import Iterable, Mapping


def prize_margin(self_remaining: int, opponent_remaining: int) -> int:
    """The contractual first non-terminal prize component."""

    return opponent_remaining - self_remaining


def deckout_claim_allowed(
    *,
    opponent_deck: int,
    recycler_remaining_upper: int,
    required_draw_pending: bool,
) -> bool:
    return (
        opponent_deck == 0
        and recycler_remaining_upper == 0
        and required_draw_pending
    )


def opponent_best_response(
    responses: Iterable[Mapping[str, int]],
) -> str:
    """Choose the response minimizing our future prize/attack position."""

    rows = tuple(responses)
    if not rows:
        raise ValueError("response population is empty")
    chosen = min(
        rows,
        key=lambda row: (
            int(row.get("our_future_prize_margin", 0)),
            int(row.get("our_attack_licensed", 0)),
            -int(row.get("our_boss_liability", 0)),
            str(row.get("name", "")),
        ),
    )
    return str(chosen.get("name", ""))
