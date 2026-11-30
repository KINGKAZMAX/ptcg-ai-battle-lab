"""Actor-public ledgers shared by every deck adapter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .encoder import PublicStateEncoder
from .models import BeliefSnapshot, LedgerSnapshot, PublicState


ATTACK_OPTION_TYPE = 13


def _option_types(observation: Mapping[str, Any]) -> frozenset[int]:
    result: set[int] = set()
    select = observation.get("select") or {}
    for option in select.get("option") or []:
        if isinstance(option, Mapping) and isinstance(option.get("type"), int):
            result.add(int(option["type"]))
    return frozenset(result)


@dataclass(slots=True)
class PublicLedger:
    """Persist only facts visible to the actor at each callback.

    A turn rollback is treated as a worker-reuse episode boundary. No replay,
    opponent name or hidden-zone identity participates in the state.
    """

    encoder: PublicStateEncoder
    episode_generation: int = 0
    last_turn: int = -1
    last_root_hash: str | None = None
    last_snapshot: LedgerSnapshot | None = None

    def __init__(self, encoder: PublicStateEncoder | None = None) -> None:
        self.encoder = encoder or PublicStateEncoder()
        self.episode_generation = 0
        self.last_turn = -1
        self.last_root_hash = None
        self.last_snapshot = None

    def reset(self) -> None:
        self.episode_generation += 1
        self.last_turn = -1
        self.last_root_hash = None
        self.last_snapshot = None

    def observe(
        self,
        observation: Mapping[str, Any],
        belief: BeliefSnapshot | None = None,
    ) -> LedgerSnapshot:
        state = self.encoder.encode(observation)
        if self.last_turn >= 0 and state.turn < self.last_turn:
            self.reset()
        snapshot = self.from_state(
            state,
            observation,
            episode_generation=self.episode_generation,
            opponent_archetype=belief.archetype if belief else None,
        )
        self.last_turn = max(self.last_turn, state.turn)
        self.last_root_hash = snapshot.root_hash
        self.last_snapshot = snapshot
        return snapshot

    @staticmethod
    def from_state(
        state: PublicState,
        observation: Mapping[str, Any],
        *,
        episode_generation: int = 0,
        opponent_archetype: str | None = None,
    ) -> LedgerSnapshot:
        me = state.players[state.actor]
        opponent = state.players[1 - state.actor]
        permissions = dict(state.permissions)
        current = observation.get("current") or {}
        explicit_opponent_attack = current.get("opponentCanAttack")
        obligations: list[str] = []
        if me.deck_count <= 1:
            obligations.append("SELF_DECK_CLOCK_CRITICAL")
        if opponent.deck_count <= 1:
            obligations.append("OPPONENT_DECK_CLOCK_CRITICAL")
        if not me.active and me.bench:
            obligations.append("SELF_FORCED_PROMOTION")
        if not opponent.active and opponent.bench:
            obligations.append("OPPONENT_FORCED_PROMOTION")
        if ATTACK_OPTION_TYPE in _option_types(observation):
            obligations.append("ATTACK_AVAILABLE")
        return LedgerSnapshot(
            root_hash=state.digest(),
            episode_generation=episode_generation,
            turn=state.turn,
            actor=state.actor,
            self_prizes=me.prize_count,
            opponent_prizes=opponent.prize_count,
            prize_margin=opponent.prize_count - me.prize_count,
            self_deck=me.deck_count,
            opponent_deck=opponent.deck_count,
            self_board=len(me.active) + len(me.bench),
            opponent_board=len(opponent.active) + len(opponent.bench),
            self_attack_licensed=ATTACK_OPTION_TYPE in _option_types(observation),
            opponent_attack_licensed=bool(explicit_opponent_attack),
            self_retreat_used=bool(permissions.get("retreated")),
            self_energy_count=sum(
                len(card.energies) for card in me.active + me.bench
            ),
            opponent_energy_count=sum(
                len(card.energies) for card in opponent.active + opponent.bench
            ),
            self_statuses=me.conditions,
            opponent_statuses=opponent.conditions,
            control_obligations=tuple(obligations),
            opponent_archetype=opponent_archetype,
        )
