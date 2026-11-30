"""Mega Lopunny tempo/recycle adapter."""

from .base import AttackRule, StaticDeckAdapter


ADAPTER = StaticDeckAdapter(
    slug="mega-lopunny",
    display_name="Mega Lopunny / Dudunsparce",
    deck=(
        848, 848, 848, 848, 849, 849, 849, 174,
        305, 305, 305, 305, 66, 66, 66, 66,
        1225, 1225, 1225, 1225, 1229, 1229, 1229, 1229,
        1182, 1182, 1182, 1182, 1227, 1227, 1227, 1227,
        1122, 1122, 1122, 1122, 1121, 1121, 1121, 1121,
        1152, 1152, 1152, 1152, 1086, 1086, 1086, 1086,
        1174, 1174, 1174, 1174, 11, 11, 11, 11, 14, 14, 14, 13,
    ),
    roles={
        "pokemon": frozenset({848, 849, 174, 305, 66}),
        "basic_pokemon": frozenset({848, 174, 305}),
        "two_prize": frozenset(),
        "three_prize": frozenset({849}),
        "control": frozenset({66}),
        "recycler": frozenset({66}),
        "energy": frozenset({11, 13, 14}),
        "basic_energy": frozenset(),
        "gust": frozenset({1182}),
    },
    motifs=(
        "Bench-to-Active Gale Thrust pivot",
        "Dudunsparce recycle",
        "three-prize Mega liability",
        "Air Balloon promotion flexibility",
    ),
    evolution_lines=((848, 849), (305, 66)),
    fixture_requirements=(
        "pivot flag refresh",
        "recycler versus deck-out",
        "three-prize match point",
        "promotion after Run Away Draw",
    ),
    attack_rules={
        "Gale Thrust": AttackRule(
            "Gale Thrust",
            required_energy=1,
            base_damage=60,
            moved_to_active_bonus=170,
        ),
        "Spiky Hopper": AttackRule(
            "Spiky Hopper",
            required_energy=2,
            base_damage=160,
            ignores_defender_effects=True,
        ),
    },
)
