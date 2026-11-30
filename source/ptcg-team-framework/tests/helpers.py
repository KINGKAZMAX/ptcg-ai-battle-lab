from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from ptcg_team_framework.models import HiddenWorld, NodeKind, RetainedState


def player(
    *,
    deck: int = 30,
    prizes: int = 6,
    hand: tuple[int, ...] = (),
    active: tuple[int, ...] = (1,),
    bench: tuple[int, ...] = (),
) -> dict[str, Any]:
    def pokemon(card_id: int) -> dict[str, Any]:
        return {
            "id": card_id,
            "hp": 100,
            "maxHp": 100,
            "energies": [],
            "tools": [],
            "preEvolution": [],
        }

    return {
        "deckCount": deck,
        "handCount": len(hand),
        "hand": [{"id": value} for value in hand],
        "prize": [None] * prizes,
        "active": [pokemon(value) for value in active],
        "bench": [pokemon(value) for value in bench],
        "discard": [],
    }


def observation(
    *,
    actor: int = 0,
    turn: int = 1,
    result: int = -1,
    options: tuple[int, ...] = (),
    context: int = 0,
    self_prizes: int = 6,
    opponent_prizes: int = 6,
    own_hand: tuple[int, ...] = (),
    opponent_hand: tuple[int, ...] = (),
) -> dict[str, Any]:
    players = [
        player(prizes=self_prizes, hand=own_hand),
        player(prizes=opponent_prizes, hand=opponent_hand),
    ]
    return {
        "current": {
            "turn": turn,
            "yourIndex": actor,
            "result": result,
            "players": players,
            "energyAttached": False,
            "retreated": False,
            "stadiumPlayed": False,
            "supporterPlayed": False,
        },
        "select": {
            "context": context,
            "type": 0,
            "minCount": 1 if options else 0,
            "maxCount": 1 if options else 0,
            "option": [{"type": 7, "cardId": value} for value in options],
        },
    }


@dataclass
class GraphNode:
    observation: Mapping[str, Any]
    kind: NodeKind
    transitions: Mapping[int, str]


class GraphGateway:
    chance_contexts = frozenset({99})

    def __init__(self, worlds: Mapping[str, Mapping[str, GraphNode]], root: str = "root"):
        self.worlds = worlds
        self.root_name = root
        self.active: Mapping[str, GraphNode] = {}
        self.names: dict[int, str] = {}
        self.reverse: dict[str, int] = {}
        self.next_id = 1

    def begin(self, observation: Mapping[str, Any], world: HiddenWorld) -> RetainedState:
        del observation
        self.active = self.worlds[world.world_id]
        self.names.clear()
        self.reverse.clear()
        self.next_id = 1
        return self._retain(self.root_name, world.world_id)

    def _retain(self, name: str, world_id: str) -> RetainedState:
        node_id = self.next_id
        self.next_id += 1
        self.names[node_id] = name
        return RetainedState(node_id, self.active[name].observation, world_id)

    def step(self, parent_id: int, action: Any) -> RetainedState:
        name = self.names[parent_id]
        card_id = int(action.semantic_key[0][1])
        target = self.active[name].transitions[card_id]
        return self._retain(target, "test")

    def node_kind(self, state: RetainedState, root_actor: int) -> NodeKind:
        del root_actor
        return self.active[self.names[state.node_id]].kind

    def state_key(self, state: RetainedState, root_actor: int) -> str:
        del root_actor
        return self.names[state.node_id]

    def release(self, node_id: int) -> None:
        self.names.pop(node_id, None)

    def end(self) -> None:
        self.active = {}
        self.names.clear()


class TwoWorldBelief:
    version = "test-belief-v1"

    def __init__(self, world_ids: tuple[str, ...] = ("w0", "w1")) -> None:
        self.world_ids = world_ids

    def observe(self, observation: Mapping[str, Any]) -> None:
        del observation

    def paired_worlds(self, observation: Mapping[str, Any], count: int):
        del observation
        assert count == len(self.world_ids)
        return tuple(HiddenWorld(value, {}) for value in self.world_ids)
