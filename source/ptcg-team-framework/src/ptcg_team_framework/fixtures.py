"""Executable adapter contract fixtures."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from importlib.resources import files
from typing import Any, Mapping

from .adapters.base import StaticDeckAdapter
from .strategic import deckout_claim_allowed, opponent_best_response, prize_margin


@dataclass(frozen=True, slots=True)
class FixtureResult:
    case: str
    passed: bool
    actual: Any
    expected: Any


def load_fixture(deck_slug: str) -> Mapping[str, Any]:
    resource = files("ptcg_team_framework.fixture_data").joinpath(
        f"{deck_slug}.json"
    )
    return json.loads(resource.read_text(encoding="utf-8"))


def run_adapter_fixture(adapter: StaticDeckAdapter) -> tuple[FixtureResult, ...]:
    document = load_fixture(adapter.slug)
    if document.get("deck_slug") != adapter.slug:
        raise ValueError("fixture deck slug mismatch")
    results: list[FixtureResult] = []
    for case in document.get("cases") or []:
        if not isinstance(case, Mapping):
            raise ValueError("malformed fixture case")
        kind = case.get("kind")
        if kind == "attack":
            resolution = adapter.resolve_attack(
                str(case["attack"]), **dict(case.get("inputs") or {})
            )
            actual: Any = json.loads(json.dumps(asdict(resolution)))
        elif kind == "evolution":
            actual = adapter.can_evolve(
                int(case["source"]),
                int(case["target"]),
                appeared_this_turn=bool(case.get("appeared_this_turn")),
                effect_evolution=bool(case.get("effect_evolution")),
            )
        elif kind == "prize_transfer":
            actual = adapter.prize_transfer(
                tuple(int(value) for value in case.get("knockouts") or [])
            )
        elif kind == "prize_margin":
            actual = prize_margin(
                int(case["self_remaining"]),
                int(case["opponent_remaining"]),
            )
        elif kind == "deckout_claim":
            actual = deckout_claim_allowed(**dict(case.get("inputs") or {}))
        elif kind == "opponent_best_response":
            actual = opponent_best_response(case.get("responses") or [])
        else:
            raise ValueError(f"unknown fixture kind {kind!r}")
        expected = case.get("expected")
        results.append(
            FixtureResult(str(case.get("name", kind)), actual == expected, actual, expected)
        )
    return tuple(results)
