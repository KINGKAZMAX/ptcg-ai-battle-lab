"""Named public interfaces used by Codex integrations."""

from __future__ import annotations

from typing import Any, Mapping

from .actions import enumerate_semantic_actions
from .contracts import DeckAdapter, OptionalScorer
from .encoder import PublicStateEncoder
from .models import PublicState, SemanticAction, TerminalCertificate
from .scoring import rank_with_optional_prior
from .terminal import EngineTerminalSemantics


def encode_public_state(
    observation: Mapping[str, Any],
    *,
    perspective: int | None = None,
) -> PublicState:
    return PublicStateEncoder().encode(observation, perspective=perspective)


def enumerate_semantic_roots(
    observation: Mapping[str, Any],
) -> tuple[SemanticAction, ...]:
    return enumerate_semantic_actions(observation)


def score_terminal_or_forced(
    observation: Mapping[str, Any],
    root_actor: int,
) -> TerminalCertificate | None:
    return EngineTerminalSemantics().score_terminal_or_forced(
        observation, root_actor
    )


def extract_candidate_features(
    adapter: DeckAdapter,
    root: PublicState,
    action: SemanticAction,
    post_state: PublicState,
    root_actor: int,
) -> Mapping[str, float]:
    return adapter.extract_candidate_features(
        root, action, post_state, root_actor
    )


__all__ = (
    "encode_public_state",
    "enumerate_semantic_roots",
    "extract_candidate_features",
    "rank_with_optional_prior",
    "score_terminal_or_forced",
)
