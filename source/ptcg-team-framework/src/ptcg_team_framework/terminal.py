"""One terminal authority shared by every deck."""

from __future__ import annotations

from typing import Any, Mapping

from .models import Outcome, PublicState, TerminalCertificate


class EngineTerminalSemantics:
    """Interpret explicit engine result codes; never infer deck-out too early."""

    version = "engine-result-v1"

    def score_terminal_or_forced(
        self,
        observation: Mapping[str, Any],
        root_actor: int,
    ) -> TerminalCertificate | None:
        current = observation.get("current") or {}
        result = current.get("result")
        if not isinstance(result, int) or result < 0:
            return None
        if result == root_actor:
            outcome = Outcome.WIN
        elif result == 2:
            outcome = Outcome.DRAW
        elif result in (0, 1):
            outcome = Outcome.LOSS
        else:
            return TerminalCertificate(
                Outcome.FAILURE,
                "unknown_engine_result",
                forced=True,
                evidence={"result": result},
            )
        reason_names = {
            1: "prizes_exhausted",
            2: "required_draw_deckout",
            3: "no_active_or_promotion",
            4: "effect_defined_result",
        }
        log_reason = None
        for row in reversed(observation.get("logs") or []):
            if isinstance(row, Mapping) and row.get("result") == result:
                value = row.get("reason")
                if isinstance(value, int):
                    log_reason = reason_names.get(value, f"engine_reason_{value}")
                break
        return TerminalCertificate(
            outcome,
            log_reason or "engine_result",
            forced=True,
            evidence={"result": result},
        )

    classify = score_terminal_or_forced


def terminal_score(
    certificate: TerminalCertificate,
    *,
    width: int = 10,
) -> tuple[int, ...]:
    rank = {
        Outcome.WIN: 3,
        Outcome.DRAW: 1,
        Outcome.LOSS: 0,
        Outcome.FAILURE: -1,
        Outcome.NONTERMINAL: 2,
    }[certificate.outcome]
    return (rank,) + (0,) * (width - 1)


def base_nonterminal_score(
    state: PublicState,
    root_actor: int | None = None,
) -> tuple[int, ...]:
    """Contractual score prefix; larger is always better for the root actor."""

    perspective = state.actor if root_actor is None else root_actor
    me = state.players[perspective]
    opponent = state.players[1 - perspective]
    prize_margin = opponent.prize_count - me.prize_count
    board_margin = (len(me.active) + len(me.bench)) - (
        len(opponent.active) + len(opponent.bench)
    )
    deck_clock_margin = me.deck_count - opponent.deck_count
    return (
        2,
        prize_margin,
        board_margin,
        deck_clock_margin,
        -len(me.conditions),
        len(opponent.conditions),
        me.hand_count - opponent.hand_count,
        me.deck_count,
    )
