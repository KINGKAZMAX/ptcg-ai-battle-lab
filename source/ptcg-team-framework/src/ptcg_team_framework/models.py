"""Stable, SDK-neutral value objects shared by every deck adapter."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import hashlib
import json
from typing import Any, Mapping


class Outcome(str, Enum):
    WIN = "WIN"
    LOSS = "LOSS"
    DRAW = "DRAW"
    NONTERMINAL = "NONTERMINAL"
    FAILURE = "FAILURE"


class ProofStatus(str, Enum):
    PROVED = "PROVED"
    HEURISTIC_COMPLETE = "HEURISTIC_COMPLETE"
    PARTIAL = "PARTIAL"
    OPEN = "OPEN"
    FAILED = "FAILED"


class NodeKind(str, Enum):
    MAX = "MAX"
    MIN = "MIN"
    CHANCE = "CHANCE"
    BOUNDARY = "BOUNDARY"
    TERMINAL = "TERMINAL"


class CutoffKind(str, Enum):
    DEADLINE = "DEADLINE"
    UNIQUE_STATES = "UNIQUE_STATES"
    DEPTH = "DEPTH"
    ACTION_SET = "ACTION_SET"
    WORLD_SET = "WORLD_SET"
    RESPONSE_SET = "RESPONSE_SET"
    RUNTIME = "RUNTIME"


@dataclass(frozen=True, slots=True)
class PublicPokemon:
    card_id: int
    hp: int
    max_hp: int
    appeared_this_turn: bool
    energies: tuple[int, ...] = ()
    tools: tuple[int, ...] = ()
    evolution: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class PublicPlayerState:
    deck_count: int
    hand_count: int
    prize_count: int
    hand_cards: tuple[int, ...]
    active: tuple[PublicPokemon, ...]
    bench: tuple[PublicPokemon, ...]
    discard: tuple[int, ...]
    conditions: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PublicState:
    turn: int
    actor: int
    controller: int
    result: int
    players: tuple[PublicPlayerState, PublicPlayerState]
    select_context: int
    select_type: int
    min_count: int
    max_count: int
    permissions: tuple[tuple[str, bool], ...]
    stadium: tuple[int, ...] = ()

    def canonical_payload(self) -> Mapping[str, Any]:
        def pokemon(row: PublicPokemon) -> tuple[Any, ...]:
            return (
                row.card_id,
                row.hp,
                row.max_hp,
                row.appeared_this_turn,
                row.energies,
                row.tools,
                row.evolution,
            )

        def player(row: PublicPlayerState) -> tuple[Any, ...]:
            return (
                row.deck_count,
                row.hand_count,
                row.prize_count,
                row.hand_cards,
                tuple(pokemon(card) for card in row.active),
                tuple(pokemon(card) for card in row.bench),
                row.discard,
                row.conditions,
            )

        return {
            "turn": self.turn,
            "actor": self.actor,
            "controller": self.controller,
            "result": self.result,
            "players": tuple(player(row) for row in self.players),
            "select": (
                self.select_context,
                self.select_type,
                self.min_count,
                self.max_count,
            ),
            "permissions": self.permissions,
            "stadium": self.stadium,
        }

    def digest(self) -> str:
        encoded = json.dumps(
            self.canonical_payload(),
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class SemanticAction:
    physical_indices: tuple[int, ...]
    semantic_key: tuple[Any, ...]
    label: str


@dataclass(frozen=True, slots=True)
class HiddenWorld:
    world_id: str
    payload: Mapping[str, tuple[int, ...]]
    posterior_version: str = "unversioned"
    weight: float = 1.0


@dataclass(frozen=True, slots=True)
class RetainedState:
    node_id: int
    observation: Mapping[str, Any]
    world_id: str = ""


@dataclass(frozen=True, slots=True)
class TerminalCertificate:
    outcome: Outcome
    reason: str
    forced: bool
    path: tuple[str, ...] = ()
    evidence: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CandidateResult:
    action: SemanticAction
    score: tuple[int, ...]
    status: ProofStatus
    worst_world: str | None
    path: tuple[str, ...] = ()
    world_scores: tuple[tuple[str, tuple[int, ...]], ...] = ()
    cutoffs: tuple[CutoffKind, ...] = ()


@dataclass(frozen=True, slots=True)
class PlannerDecision:
    selected: tuple[int, ...]
    ranked: tuple[CandidateResult, ...]
    status: ProofStatus
    used_fallback: bool
    receipt: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class LedgerSnapshot:
    root_hash: str
    episode_generation: int
    turn: int
    actor: int
    self_prizes: int
    opponent_prizes: int
    prize_margin: int
    self_deck: int
    opponent_deck: int
    self_board: int
    opponent_board: int
    self_attack_licensed: bool
    opponent_attack_licensed: bool
    self_retreat_used: bool
    self_energy_count: int = 0
    opponent_energy_count: int = 0
    self_statuses: tuple[str, ...] = ()
    opponent_statuses: tuple[str, ...] = ()
    control_obligations: tuple[str, ...] = ()
    opponent_archetype: str | None = None


@dataclass(frozen=True, slots=True)
class BeliefSnapshot:
    version: str
    archetype: str | None
    archetype_scores: tuple[tuple[str, float], ...]
    observed_opponent_cards: tuple[tuple[int, int], ...]
    remaining_bounds: tuple[tuple[int, int, int], ...]


@dataclass(frozen=True, slots=True)
class SearchEvaluation:
    score: tuple[int, ...]
    status: ProofStatus
    path: tuple[str, ...] = ()
    cutoffs: tuple[CutoffKind, ...] = ()
    terminal: TerminalCertificate | None = None
