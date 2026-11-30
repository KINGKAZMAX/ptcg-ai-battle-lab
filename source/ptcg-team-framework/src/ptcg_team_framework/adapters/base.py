"""Declarative deck adapter implementation used by the starter registry."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Mapping

from ..models import PublicState, SemanticAction
from ..terminal import base_nonterminal_score


@dataclass(frozen=True, slots=True)
class AttackRule:
    name: str
    required_energy: int
    base_damage: int = 0
    per_discarded_basic_energy: int = 0
    moved_to_active_bonus: int = 0
    per_energy_both_active: int = 0
    per_self_damage_counter: int = 0
    evolution_target_bonus: int = 0
    distributed_damage_counters: int = 0
    ignores_defender_effects: bool = False
    ignores_weakness_resistance: bool = False
    discard_all_attached: bool = False

    def resolve(
        self,
        *,
        attached_energy: int,
        discarded_basic_energy: int = 0,
        available_basic_energy: int | None = None,
        moved_to_active: bool = False,
        both_active_energy: int = 0,
        self_damage_counters: int = 0,
        target_is_evolution: bool = False,
        target_is_weak: bool = False,
    ) -> "AttackResolution":
        if attached_energy < self.required_energy:
            return AttackResolution(False, 0, 0, 0, ())
        if (
            available_basic_energy is not None
            and discarded_basic_energy > available_basic_energy
        ):
            return AttackResolution(False, 0, 0, 0, ())
        damage = self.base_damage
        damage += max(0, discarded_basic_energy) * self.per_discarded_basic_energy
        damage += self.moved_to_active_bonus if moved_to_active else 0
        damage += max(0, both_active_energy) * self.per_energy_both_active
        damage += max(0, self_damage_counters) * self.per_self_damage_counter
        damage += self.evolution_target_bonus if target_is_evolution else 0
        if target_is_weak and not self.ignores_weakness_resistance:
            damage *= 2
        effects = tuple(
            name
            for name, enabled in (
                ("ignore_defender_effects", self.ignores_defender_effects),
                ("ignore_weakness_resistance", self.ignores_weakness_resistance),
                ("discard_all_attached", self.discard_all_attached),
            )
            if enabled
        )
        return AttackResolution(
            True,
            damage,
            self.distributed_damage_counters,
            max(0, discarded_basic_energy),
            effects,
        )


@dataclass(frozen=True, slots=True)
class AttackResolution:
    legal: bool
    active_damage: int
    distributed_damage_counters: int
    discarded_basic_energy: int
    effects: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class StaticDeckAdapter:
    slug: str
    display_name: str
    deck: tuple[int, ...]
    roles: Mapping[str, frozenset[int]]
    motifs: tuple[str, ...]
    evolution_lines: tuple[tuple[int, ...], ...] = ()
    fixture_requirements: tuple[str, ...] = ()
    archetype_signatures: Mapping[str, frozenset[int]] = field(default_factory=dict)
    attack_rules: Mapping[str, AttackRule] = field(default_factory=dict)

    def validate(self) -> tuple[str, ...]:
        errors: list[str] = []
        counts = Counter(self.deck)
        if len(self.deck) != 60:
            errors.append(f"deck has {len(self.deck)} cards, expected 60")
        for card_id, count in sorted(counts.items()):
            if not 1 <= card_id:
                errors.append(f"invalid card id {card_id}")
            if (
                card_id not in self.roles.get("basic_energy", frozenset())
                and count > 4
            ):
                errors.append(f"card {card_id} appears {count} times")
        if not self.roles.get("basic_pokemon"):
            errors.append("adapter declares no basic_pokemon")
        declared = set().union(*self.roles.values()) if self.roles else set()
        missing = sorted(declared - set(self.deck))
        if missing:
            errors.append(f"declared role cards absent from deck: {missing}")
        for line in self.evolution_lines:
            if len(line) < 2 or any(card not in self.deck for card in line):
                errors.append(f"invalid evolution line {line}")
        if len(set(self.attack_rules)) != len(self.attack_rules):
            errors.append("duplicate attack rule name")
        return tuple(errors)

    def can_evolve(
        self,
        source_card_id: int,
        target_card_id: int,
        *,
        appeared_this_turn: bool,
        effect_evolution: bool = False,
    ) -> bool:
        adjacent = any(
            (source_card_id, target_card_id) in tuple(zip(line, line[1:]))
            for line in self.evolution_lines
        )
        return adjacent and (effect_evolution or not appeared_this_turn)

    def resolve_attack(self, name: str, **kwargs: object) -> AttackResolution:
        try:
            rule = self.attack_rules[name]
        except KeyError as exc:
            raise KeyError(f"{self.slug} has no attack rule {name!r}") from exc
        return rule.resolve(**kwargs)  # type: ignore[arg-type]

    def prize_transfer(self, knocked_out_card_ids: tuple[int, ...]) -> int:
        return sum(self.prize_value(card_id) for card_id in knocked_out_card_ids)

    def prize_value(self, card_id: int) -> int:
        if card_id in self.roles.get("three_prize", frozenset()):
            return 3
        if card_id in self.roles.get("two_prize", frozenset()):
            return 2
        if card_id in self.roles.get("pokemon", frozenset()):
            return 1
        return 0

    def score_nonterminal(
        self,
        state: PublicState,
        root_actor: int,
    ) -> tuple[int, ...]:
        base = base_nonterminal_score(state, root_actor)
        me = state.players[root_actor]
        opponent = state.players[1 - root_actor]
        own_liability = sum(
            max(0, self.prize_value(card.card_id) - 1)
            for card in me.bench
        )
        control_bodies = sum(
            card.card_id in self.roles.get("control", frozenset())
            for card in me.active + me.bench
        )
        opponent_pressure = sum(
            max(0, self.prize_value(card.card_id) - 1)
            for card in opponent.active + opponent.bench
        )
        return base + (-own_liability, control_bodies + opponent_pressure)

    def admissible_upper_bound(
        self,
        state: PublicState,
        root_actor: int,
    ) -> tuple[int, ...]:
        del state, root_actor
        return (3,) + (10**6,) * 9

    def extract_candidate_features(
        self,
        root: PublicState,
        action: SemanticAction,
        post_state: PublicState,
        root_actor: int,
    ) -> Mapping[str, float]:
        before = root.players[root_actor]
        after = post_state.players[root_actor]
        opponent_after = post_state.players[1 - root_actor]
        return {
            "action_size": float(len(action.physical_indices)),
            "prize_margin": float(
                opponent_after.prize_count - after.prize_count
            ),
            "self_deck_delta": float(after.deck_count - before.deck_count),
            "self_board_delta": float(
                len(after.active) + len(after.bench)
                - len(before.active) - len(before.bench)
            ),
            "self_hand_delta": float(after.hand_count - before.hand_count),
        }

    # Backward-compatible spelling for early adopters of 0.1.0-dev.
    candidate_features = extract_candidate_features
