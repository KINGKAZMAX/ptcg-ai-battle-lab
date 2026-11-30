"""Dragapult distributed-damage adapter."""

from .base import AttackRule, StaticDeckAdapter


ADAPTER = StaticDeckAdapter(
    slug="dragapult",
    display_name="Dragapult ex",
    deck=(
        119, 119, 119, 119, 120, 120, 120, 120, 121, 121, 121,
        112, 112, 305, 66, 235, 140, 1071,
        1227, 1227, 1227, 1227, 1182, 1182, 1182, 1198, 1198,
        1240, 1086, 1086, 1086, 1086, 1152, 1152, 1152, 1152,
        1121, 1121, 1121, 1121, 1120, 1120, 1120, 1120,
        1097, 1097, 1097, 1080, 1260, 1260,
        5, 5, 5, 5, 2, 2, 2, 2, 7, 7,
    ),
    roles={
        "pokemon": frozenset({119, 120, 121, 112, 305, 66, 235, 140, 1071}),
        "basic_pokemon": frozenset({119, 112, 305, 235, 140, 1071}),
        "two_prize": frozenset({121}),
        "three_prize": frozenset(),
        "control": frozenset({121, 66}),
        "recycler": frozenset({66}),
        "energy": frozenset({2, 5, 7}),
        "basic_energy": frozenset({2, 5, 7}),
        "gust": frozenset({1182}),
    },
    motifs=(
        "evolution timing",
        "distributed damage-counter placement",
        "multi-target prize mapping",
        "promotion and gust response",
    ),
    evolution_lines=((119, 120, 121), (305, 66)),
    fixture_requirements=(
        "distributed counters produce two prize routes",
        "opponent best promotion",
        "gust response",
        "weakness and retreat interaction",
    ),
    attack_rules={
        "Phantom Dive": AttackRule(
            "Phantom Dive",
            required_energy=2,
            base_damage=200,
            distributed_damage_counters=6,
        ),
        "Jet Headbutt": AttackRule(
            "Jet Headbutt", required_energy=1, base_damage=70
        ),
    },
)
