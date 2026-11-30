"""Deterministic actor-public archetype recognition and paired worlds."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import random
from typing import Any, Iterable, Mapping, Sequence

from .encoder import PublicStateEncoder
from .models import BeliefSnapshot, HiddenWorld


def _card_id(card: Any) -> int | None:
    if not isinstance(card, Mapping):
        return None
    value = card.get("id")
    return int(value) if isinstance(value, int) and value > 0 else None


def _opponent_public_cards(observation: Mapping[str, Any]) -> Counter[int]:
    current = observation.get("current") or {}
    side = current.get("yourIndex")
    players = current.get("players") or []
    if side not in (0, 1) or len(players) != 2:
        return Counter()
    opponent = players[1 - int(side)]
    if not isinstance(opponent, Mapping):
        return Counter()
    cards: list[int] = []
    for zone in ("active", "bench", "discard", "lostZone"):
        for card in opponent.get(zone) or []:
            if (value := _card_id(card)) is not None:
                cards.append(value)
            if isinstance(card, Mapping):
                for nested in (
                    list(card.get("energies") or [])
                    + list(card.get("energyCards") or [])
                    + list(card.get("tools") or [])
                    + list(card.get("preEvolution") or [])
                ):
                    if (value := _card_id(nested)) is not None:
                        cards.append(value)
    for card in current.get("stadium") or []:
        if (
            isinstance(card, Mapping)
            and card.get("playerIndex") == 1 - int(side)
            and (value := _card_id(card)) is not None
        ):
            cards.append(value)
    for card in current.get("looking") or []:
        if (
            isinstance(card, Mapping)
            and card.get("playerIndex") == 1 - int(side)
            and (value := _card_id(card)) is not None
        ):
            cards.append(value)
    return Counter(cards)


@dataclass(frozen=True, slots=True)
class ArchetypeProfile:
    name: str
    deck: tuple[int, ...]
    signature: frozenset[int]

    def validate(self) -> tuple[str, ...]:
        errors: list[str] = []
        if len(self.deck) != 60:
            errors.append(f"{self.name}: deck has {len(self.deck)} cards")
        if not self.signature:
            errors.append(f"{self.name}: empty signature")
        return tuple(errors)


class FixedCountBeliefModel:
    """Recognize a profile from public cards and sample stable paired worlds."""

    version = "fixed-count-public-v1"

    def __init__(
        self,
        profiles: Iterable[ArchetypeProfile] = (),
        *,
        own_deck: Sequence[int] = (),
        unlimited_cards: Sequence[int] = (),
    ) -> None:
        self._profiles = tuple(profiles)
        self._own_deck = tuple(int(card_id) for card_id in own_deck)
        self._unlimited_cards = frozenset(int(card_id) for card_id in unlimited_cards)
        self._observed: Counter[int] = Counter()
        self._scores: tuple[tuple[str, float], ...] = ()
        self._archetype: str | None = None
        self._last_observation: Mapping[str, Any] | None = None

    def reset(self) -> None:
        self._observed.clear()
        self._scores = ()
        self._archetype = None
        self._last_observation = None

    def observe(self, observation: Mapping[str, Any]) -> None:
        public = _opponent_public_cards(observation)
        self._observed |= public
        scores: list[tuple[str, float]] = []
        for profile in self._profiles:
            deck_counts = Counter(profile.deck)
            contradiction = any(
                count > deck_counts.get(card_id, 0)
                for card_id, count in self._observed.items()
            )
            signature_seen = sum(
                min(self._observed[card_id], deck_counts[card_id])
                for card_id in profile.signature
            )
            public_explained = sum(
                min(count, deck_counts.get(card_id, 0))
                for card_id, count in self._observed.items()
            )
            score = -1.0 if contradiction else (
                4.0 * signature_seen + public_explained
            ) / max(1, sum(self._observed.values()))
            scores.append((profile.name, score))
        self._scores = tuple(sorted(scores, key=lambda row: (-row[1], row[0])))
        observed_total = sum(self._observed.values())
        viable = tuple(row for row in self._scores if row[1] >= 0)
        uniquely_best = bool(
            viable
            and (
                len(viable) == 1
                or viable[0][1] > viable[1][1] + 1e-9
            )
        )
        self._archetype = (
            viable[0][0] if observed_total > 0 and uniquely_best else None
        )
        self._last_observation = observation

    def snapshot(self) -> BeliefSnapshot:
        profiles = self._compatible_profiles()
        counters = tuple(Counter(profile.deck) for profile in profiles)
        card_ids = sorted({card_id for counts in counters for card_id in counts})
        bounds = tuple(
            (
                card_id,
                min(
                    max(0, counts.get(card_id, 0) - self._observed.get(card_id, 0))
                    for counts in counters
                ),
                max(
                    max(0, counts.get(card_id, 0) - self._observed.get(card_id, 0))
                    for counts in counters
                ),
            )
            for card_id in card_ids
        )
        return BeliefSnapshot(
            version=self.version,
            archetype=self._archetype,
            archetype_scores=self._scores,
            observed_opponent_cards=tuple(sorted(self._observed.items())),
            remaining_bounds=bounds,
        )

    def paired_worlds(
        self,
        observation: Mapping[str, Any],
        count: int,
    ) -> Sequence[HiddenWorld]:
        if count <= 0:
            return ()
        deck_count, hand_count, prize_count = self._opponent_zone_counts(observation)
        encoder = PublicStateEncoder()
        seed_bytes = hashlib.sha256(
            (encoder.encode(observation).digest() + self.version).encode("utf-8")
        ).digest()
        base_seed = int.from_bytes(seed_bytes[:8], "big")
        worlds: list[HiddenWorld] = []
        compatible = self._compatible_profiles()
        if not compatible:
            compatible = (self._flex_profile(),)
        for index in range(count):
            profile = compatible[index % len(compatible)] if compatible else None
            remaining = Counter(profile.deck) if profile else Counter()
            remaining.subtract(self._observed)
            population = [
                card_id
                for card_id, copies in sorted(remaining.items())
                for _ in range(max(0, copies))
            ]
            cards = list(population)
            random.Random(base_seed + 1_000_003 * index).shuffle(cards)
            required = hand_count + prize_count + deck_count
            excess = len(cards) - required
            if excess < 0:
                raise ValueError(
                    f"opponent hidden pool {len(cards)} != required {required}"
                )
            outside_hidden_zones = cards[:excess]
            cards = cards[excess:]
            hand = tuple(cards[:hand_count])
            prizes = tuple(cards[hand_count : hand_count + prize_count])
            deck = tuple(cards[hand_count + prize_count : hand_count + prize_count + deck_count])
            own_deck, own_prize = self._own_hidden_zones(
                observation,
                random.Random(base_seed + 9_999_991 * index),
            )
            payload = {
                "your_deck": own_deck,
                "your_prize": own_prize,
                "opponent_hand": hand,
                "opponent_prize": prizes,
                "opponent_deck": deck,
                "opponent_active": self._face_down_active(
                    observation,
                    outside_hidden_zones,
                    profile,
                ),
                "opponent_unknown": tuple(cards),
                "archetype": (profile.name,) if profile else (),
            }
            world_hash = hashlib.sha256(repr(payload).encode("utf-8")).hexdigest()[:16]
            worlds.append(
                HiddenWorld(
                    world_id=f"{index:03d}-{world_hash}",
                    payload=payload,
                    posterior_version=self.version,
                    weight=1.0 / count,
                )
            )
        return tuple(worlds)

    def _profile(self, name: str | None) -> ArchetypeProfile | None:
        return next((row for row in self._profiles if row.name == name), None)

    def _compatible_profiles(self) -> tuple[ArchetypeProfile, ...]:
        compatible = tuple(
            profile
            for profile in self._profiles
            if all(
                count <= Counter(profile.deck).get(card_id, 0)
                for card_id, count in self._observed.items()
            )
        )
        if self._archetype is not None:
            locked = self._profile(self._archetype)
            if locked in compatible:
                return (locked,)
        return compatible

    def _flex_profile(self) -> ArchetypeProfile:
        """Create an engine-legal envelope without erasing public evidence."""

        counts = Counter(self._observed)
        if sum(counts.values()) > 60:
            raise ValueError("opponent public cards exceed one deck")
        vocabulary = self._own_deck or tuple(
            card_id for profile in self._profiles for card_id in profile.deck
        )
        for card_id in vocabulary:
            if sum(counts.values()) >= 60:
                break
            limit = 60 if card_id in self._unlimited_cards else 4
            if counts[card_id] < limit:
                counts[card_id] += 1
        filler = next(
            (card_id for card_id in vocabulary if card_id in self._unlimited_cards),
            next(iter(vocabulary), 1),
        )
        counts[filler] += 60 - sum(counts.values())
        deck = tuple(
            card_id
            for card_id, copies in sorted(counts.items())
            for _ in range(copies)
        )
        return ArchetypeProfile(
            "flex-public-envelope",
            deck,
            frozenset(self._observed) or frozenset({filler}),
        )

    def _own_hidden_zones(
        self,
        observation: Mapping[str, Any],
        rng: random.Random,
    ) -> tuple[tuple[int, ...], tuple[int, ...]]:
        if not self._own_deck:
            return (), ()
        current = observation.get("current") or {}
        side = current.get("yourIndex")
        players = current.get("players") or []
        if side not in (0, 1) or len(players) != 2:
            return (), ()
        own = players[int(side)]
        if not isinstance(own, Mapping):
            return (), ()
        visible = _owned_public_cards(own, current, int(side))
        hidden = Counter(self._own_deck)
        hidden.subtract(visible)
        cards = [
            card_id
            for card_id, copies in sorted(hidden.items())
            for _ in range(max(0, copies))
        ]
        deck_count = int(own.get("deckCount", 0))
        prize_rows = own.get("prize") or []
        prize_count = len(prize_rows)
        required = deck_count + prize_count
        excess = len(cards) - required
        if excess < 0:
            raise ValueError(
                f"own hidden pool {len(cards)} != required {required}"
            )
        rng.shuffle(cards)
        cards = cards[excess:]
        deck = tuple(cards[:deck_count])
        hidden_prizes = iter(cards[deck_count:])
        prizes = tuple(
            int(row["id"])
            if isinstance(row, Mapping) and isinstance(row.get("id"), int)
            else int(next(hidden_prizes))
            for row in prize_rows
        )
        return deck, prizes

    @staticmethod
    def _face_down_active(
        observation: Mapping[str, Any],
        outside_hidden_zones: Sequence[int],
        profile: ArchetypeProfile | None,
    ) -> tuple[int, ...]:
        current = observation.get("current") or {}
        side = current.get("yourIndex")
        players = current.get("players") or []
        opponent = (
            players[1 - int(side)]
            if side in (0, 1) and len(players) == 2
            else {}
        )
        active = opponent.get("active") if isinstance(opponent, Mapping) else []
        if active == [None]:
            if outside_hidden_zones:
                return (int(outside_hidden_zones[0]),)
            if profile and profile.signature:
                return (min(profile.signature),)
        return ()

    @staticmethod
    def _opponent_zone_counts(
        observation: Mapping[str, Any],
    ) -> tuple[int, int, int]:
        current = observation.get("current") or {}
        side = current.get("yourIndex")
        players = current.get("players") or []
        if side not in (0, 1) or len(players) != 2:
            return 0, 0, 0
        opponent = players[1 - int(side)]
        if not isinstance(opponent, Mapping):
            return 0, 0, 0
        deck_count = opponent.get("deckCount", 0)
        hand_count = opponent.get("handCount", len(opponent.get("hand") or []))
        prizes = opponent.get("prize") or []
        return (
            max(0, int(deck_count)) if isinstance(deck_count, int) else 0,
            max(0, int(hand_count)) if isinstance(hand_count, int) else 0,
            len(prizes),
        )


def _owned_public_cards(
    player: Mapping[str, Any],
    current: Mapping[str, Any],
    side: int,
) -> Counter[int]:
    """Count actor-visible owned cards once by serial when available."""

    serials: dict[int, int] = {}
    fallback: Counter[int] = Counter()

    def add(card: Any) -> None:
        card_id = _card_id(card)
        if card_id is None:
            return
        serial = card.get("serial") if isinstance(card, Mapping) else None
        if isinstance(serial, int) and serial >= 0:
            serials[serial] = card_id
        else:
            fallback[card_id] += 1

    for zone in ("hand", "discard", "lostZone"):
        for card in player.get(zone) or []:
            add(card)
    for zone in ("active", "bench"):
        for card in player.get(zone) or []:
            add(card)
            if isinstance(card, Mapping):
                for nested_zone in ("energyCards", "tools", "preEvolution"):
                    for nested in card.get(nested_zone) or []:
                        add(nested)
    for card in current.get("stadium") or []:
        if isinstance(card, Mapping) and card.get("playerIndex") == side:
            add(card)
    for card in current.get("looking") or []:
        if isinstance(card, Mapping) and card.get("playerIndex") == side:
            add(card)
    return Counter(serials.values()) + fallback
