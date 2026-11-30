"""Protocols which isolate deck knowledge, simulation and learned priors."""

from __future__ import annotations

from typing import Any, Mapping, Protocol, Sequence, runtime_checkable

from .models import (
    HiddenWorld,
    PublicState,
    RetainedState,
    NodeKind,
    SemanticAction,
    TerminalCertificate,
)


@runtime_checkable
class DeckAdapter(Protocol):
    slug: str
    display_name: str
    deck: tuple[int, ...]
    roles: Mapping[str, frozenset[int]]
    motifs: tuple[str, ...]

    def validate(self) -> tuple[str, ...]: ...

    def prize_value(self, card_id: int) -> int: ...

    def score_nonterminal(
        self,
        state: PublicState,
        root_actor: int,
    ) -> tuple[int, ...]: ...

    def admissible_upper_bound(
        self,
        state: PublicState,
        root_actor: int,
    ) -> tuple[int, ...]: ...

    def extract_candidate_features(
        self,
        root: PublicState,
        action: SemanticAction,
        post_state: PublicState,
        root_actor: int,
    ) -> Mapping[str, float]: ...


@runtime_checkable
class BeliefModel(Protocol):
    version: str

    def observe(self, observation: Mapping[str, Any]) -> None: ...

    def paired_worlds(
        self,
        observation: Mapping[str, Any],
        count: int,
    ) -> Sequence[HiddenWorld]: ...


@runtime_checkable
class SimulatorGateway(Protocol):
    """Adapter over the competition SDK's retained search-state API."""

    chance_contexts: frozenset[int]

    def begin(
        self,
        observation: Mapping[str, Any],
        world: HiddenWorld,
    ) -> RetainedState: ...

    def step(
        self,
        parent_id: int,
        action: SemanticAction,
    ) -> RetainedState: ...

    def node_kind(
        self,
        state: RetainedState,
        root_actor: int,
    ) -> NodeKind: ...

    def state_key(
        self,
        state: RetainedState,
        root_actor: int,
    ) -> str:
        """Return an opaque within-world semantic simulator-state hash."""
        ...

    def release(self, node_id: int) -> None: ...

    def end(self) -> None: ...


@runtime_checkable
class OptionalScorer(Protocol):
    version: str

    def score(self, features: Mapping[str, float]) -> float: ...


@runtime_checkable
class TerminalSemantics(Protocol):
    def score_terminal_or_forced(
        self,
        observation: Mapping[str, Any],
        root_actor: int,
    ) -> TerminalCertificate | None: ...
