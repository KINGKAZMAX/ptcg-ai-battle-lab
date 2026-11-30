"""Raging Bolt variable-damage prize-race adapter."""

from .base import AttackRule, StaticDeckAdapter


ADAPTER = StaticDeckAdapter(
    slug="raging-bolt",
    display_name="Raging Bolt / Teal Mask Ogerpon",
    deck=(
        63, 63, 63, 63, 96, 96, 96, 99, 171, 184, 140, 44,
        1198, 1198, 1198, 1198, 1227, 1227, 1227, 1227,
        1182, 1182, 1121, 1121, 1121, 1121, 1119, 1119, 1119, 1119,
        1094, 1094, 1094, 1127, 1127, 1118, 1118, 1116, 1116, 1116,
        1123, 1123, 1097, 1088, 1250, 1250,
        2, 2, 2, 2, 4, 4, 4, 4, 6, 6, 6, 1, 1, 1,
    ),
    roles={
        "pokemon": frozenset({63, 96, 99, 171, 184, 140, 44}),
        "basic_pokemon": frozenset({63, 96, 99, 171, 184, 140, 44}),
        "two_prize": frozenset({63, 96}),
        "three_prize": frozenset(),
        "control": frozenset(),
        "recycler": frozenset(),
        "energy": frozenset({1, 2, 4, 6}),
        "basic_energy": frozenset({1, 2, 4, 6}),
        "gust": frozenset({1088, 1182}),
    },
    motifs=(
        "energy acceleration and discard accounting",
        "variable attack damage",
        "two-prize tempo",
        "bench liability and prize-race counterline",
    ),
    fixture_requirements=(
        "damage changes with discarded energy",
        "acceleration conservation",
        "two-prize race",
        "opponent best bench target",
    ),
    attack_rules={
        "Bellowing Thunder": AttackRule(
            "Bellowing Thunder",
            required_energy=2,
            per_discarded_basic_energy=70,
        ),
        "Myriad Leaf Shower": AttackRule(
            "Myriad Leaf Shower",
            required_energy=3,
            base_damage=30,
            per_energy_both_active=30,
        ),
        "Dynamic Blaze": AttackRule(
            "Dynamic Blaze",
            required_energy=3,
            base_damage=140,
            evolution_target_bonus=140,
            discard_all_attached=True,
        ),
    },
)
