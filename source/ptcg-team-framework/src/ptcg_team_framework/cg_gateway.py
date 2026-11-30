"""Lazy adapter for the competition SDK retained search API.

The open-source project does not redistribute ``cg``. Package or local users
inject the official SDK directory; importing the rest of the framework never
loads a native library.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from typing import Any, Mapping

from .models import HiddenWorld, NodeKind, RetainedState, SemanticAction


def _plain(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: _plain(getattr(value, field.name))
            for field in dataclasses.fields(value)
        }
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    try:
        return int(value) if value.__class__.__module__ == "enum" else value
    except AttributeError:
        return value


class CGSearchGateway:
    """One search_begin/search_end envelope per paired world."""

    chance_contexts = frozenset({46})

    def __init__(self, *, horizon_turns: int = 2) -> None:
        from cg import api

        self.api = api
        self.horizon_turns = max(1, int(horizon_turns))
        self.root_turn = -1
        self.active = False

    def begin(
        self,
        observation: Mapping[str, Any],
        world: HiddenWorld,
    ) -> RetainedState:
        if self.active:
            raise RuntimeError("search_begin called before prior search_end")
        current = observation.get("current") or {}
        self.root_turn = int(current.get("turn", -1))
        payload = world.payload
        root = self.api.search_begin(
            self.api.to_observation_class(dict(observation)),
            list(payload.get("your_deck", ())),
            list(payload.get("your_prize", ())),
            list(payload.get("opponent_deck", ())),
            list(payload.get("opponent_prize", ())),
            list(payload.get("opponent_hand", ())),
            list(payload.get("opponent_active", ())),
            manual_coin=True,
        )
        self.active = True
        return RetainedState(
            int(root.searchId),
            _plain(root.observation),
            world.world_id,
        )

    def step(
        self,
        parent_id: int,
        action: SemanticAction,
    ) -> RetainedState:
        child = self.api.search_step(parent_id, list(action.physical_indices))
        return RetainedState(
            int(child.searchId),
            _plain(child.observation),
        )

    def node_kind(
        self,
        state: RetainedState,
        root_actor: int,
    ) -> NodeKind:
        observation = state.observation
        current = observation.get("current") or {}
        result = current.get("result")
        if isinstance(result, int) and result >= 0:
            return NodeKind.TERMINAL
        select = observation.get("select")
        if not isinstance(select, Mapping):
            return NodeKind.BOUNDARY
        context = select.get("context")
        if context in self.chance_contexts:
            return NodeKind.CHANCE
        actor = current.get("yourIndex")
        turn = current.get("turn")
        if (
            actor == root_actor
            and context == 0
            and isinstance(turn, int)
            and turn >= self.root_turn + self.horizon_turns
        ):
            return NodeKind.BOUNDARY
        return NodeKind.MAX if actor == root_actor else NodeKind.MIN

    def state_key(
        self,
        state: RetainedState,
        root_actor: int,
    ) -> str:
        # Private material may affect simulator transitions, so the opaque key
        # includes it. Only the digest enters DP; no identity is exposed to the
        # public encoder, heuristic, scorer or receipt.
        payload = {
            "observation": state.observation,
            "root_actor": root_actor,
            "root_turn": self.root_turn,
        }
        encoded = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            default=repr,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def release(self, node_id: int) -> None:
        if self.active:
            self.api.search_release(int(node_id))

    def end(self) -> None:
        if self.active:
            self.api.search_end()
            self.active = False
