"""C385 / Articuno control reference adapter."""

from .base import AttackRule, StaticDeckAdapter


ADAPTER = StaticDeckAdapter(
    slug="c385",
    display_name="C385 / Articuno Control",
    deck=(
        1, 1, 1, 3, 6, 7, 7, 7, 16, 16, 16, 16, 18, 18,
        112, 112, 112, 112, 117, 117, 344, 344, 344, 344,
        345, 345, 345, 345, 414, 414, 1086, 1086, 1086, 1086,
        1120, 1147, 1147, 1147, 1147, 1152, 1152, 1152, 1152,
        1159, 1198, 1198, 1198, 1198, 1210, 1210, 1210, 1210,
        1227, 1227, 1227, 1227, 1236, 1236, 1236, 1236,
    ),
    roles={
        "pokemon": frozenset({112, 117, 344, 345, 414}),
        "basic_pokemon": frozenset({112, 117, 344, 414}),
        "two_prize": frozenset({117}),
        "three_prize": frozenset(),
        "control": frozenset({345, 414}),
        "recycler": frozenset(),
        "energy": frozenset({1, 3, 6, 7, 16, 18}),
        "basic_energy": frozenset({1, 3, 6, 7}),
        "gust": frozenset(),
    },
    motifs=(
        "anti-ex wall",
        "Articuno deck-out clock",
        "single-prize sacrifice and forced promotion",
        "energy denial and retreat pressure",
    ),
    evolution_lines=((344, 345),),
    fixture_requirements=(
        "deck-out versus recycler",
        "weakness x2 restraint",
        "Boss liability",
        "no-out self-deck stop-draw",
    ),
    attack_rules={
        "Dark Frost": AttackRule("Dark Frost", required_energy=3, base_damage=60),
        "Dark Frost powered": AttackRule(
            "Dark Frost powered", required_energy=3, base_damage=120
        ),
        "Superb Scissors": AttackRule(
            "Superb Scissors",
            required_energy=3,
            base_damage=120,
            ignores_defender_effects=True,
        ),
    },
)
