"""Strict actor-public observation canonicalization."""

from __future__ import annotations

from collections import Counter
from typing import Any, Mapping

from .models import PublicPlayerState, PublicPokemon, PublicState


def _integer(value: Any, default: int = -1) -> int:
    return int(value) if isinstance(value, (int, bool)) else default


def _card_id(card: Any) -> int:
    return _integer(card.get("id"), -1) if isinstance(card, Mapping) else -1


def _pokemon(card: Any) -> PublicPokemon | None:
    if not isinstance(card, Mapping):
        return None
    card_id = _card_id(card)
    if card_id < 0:
        return None
    return PublicPokemon(
        card_id=card_id,
        hp=_integer(card.get("hp"), 0),
        max_hp=_integer(card.get("maxHp"), 0),
        appeared_this_turn=bool(card.get("appearThisTurn")),
        energies=tuple(sorted(_integer(value) for value in card.get("energies") or [])),
        tools=tuple(sorted(_card_id(value) for value in card.get("tools") or [])),
        evolution=tuple(
            _card_id(value) for value in card.get("preEvolution") or []
        ),
    )


class PublicStateEncoder:
    """Remove simulator-private identities before hashing or feature extraction.

    Own hand identities are actor-public.  Opponent hand identities and both
    prize identities are never encoded, even if a determinized simulator has
    materialized them in an internal child observation.
    """

    version = "actor-public-v1"

    def encode(
        self,
        observation: Mapping[str, Any],
        *,
        perspective: int | None = None,
    ) -> PublicState:
        current = observation.get("current") or {}
        select = observation.get("select") or {}
        controller = _integer(current.get("yourIndex"), 0)
        actor = controller if perspective is None else int(perspective)
        if actor not in (0, 1):
            actor = controller if controller in (0, 1) else 0
        raw_players = current.get("players") or []
        if len(raw_players) != 2:
            raw_players = ({}, {})
        players = tuple(
            self._player(raw_players[index], own=index == actor)
            for index in (0, 1)
        )
        permissions = tuple(
            (name, bool(current.get(name)))
            for name in (
                "energyAttached",
                "retreated",
                "stadiumPlayed",
                "supporterPlayed",
            )
        )
        return PublicState(
            turn=_integer(current.get("turn")),
            actor=actor,
            controller=controller,
            result=_integer(current.get("result")),
            players=(players[0], players[1]),
            select_context=_integer(select.get("context")),
            select_type=_integer(select.get("type")),
            min_count=max(0, _integer(select.get("minCount"), 0)),
            max_count=max(0, _integer(select.get("maxCount"), 0)),
            permissions=permissions,
            stadium=tuple(
                sorted(
                    card_id
                    for card in current.get("stadium") or []
                    if (card_id := _card_id(card)) >= 0
                )
            ),
        )

    def _player(self, raw: Any, *, own: bool) -> PublicPlayerState:
        row = raw if isinstance(raw, Mapping) else {}
        hand = Counter(
            card_id
            for card in row.get("hand") or []
            if (card_id := _card_id(card)) >= 0
        )
        hand_cards = tuple(
            card_id
            for card_id, count in sorted(hand.items())
            for _ in range(count)
        ) if own else ()
        active = tuple(
            card for value in row.get("active") or [] if (card := _pokemon(value))
        )
        bench = tuple(
            sorted(
                (card for value in row.get("bench") or [] if (card := _pokemon(value))),
                key=lambda card: (
                    card.card_id,
                    card.hp,
                    card.energies,
                    card.tools,
                    card.evolution,
                ),
            )
        )
        discard = tuple(
            sorted(
                card_id
                for card in row.get("discard") or []
                if (card_id := _card_id(card)) >= 0
            )
        )
        conditions = tuple(
            name
            for name in ("asleep", "burned", "confused", "paralyzed", "poisoned")
            if row.get(name)
        )
        return PublicPlayerState(
            deck_count=_integer(row.get("deckCount"), 0),
            hand_count=_integer(row.get("handCount"), len(row.get("hand") or [])),
            prize_count=len(row.get("prize") or []),
            hand_cards=hand_cards,
            active=active,
            bench=bench,
            discard=discard,
            conditions=conditions,
        )
