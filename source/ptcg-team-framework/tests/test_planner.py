from __future__ import annotations

import unittest

from ptcg_team_framework.models import NodeKind, ProofStatus
from ptcg_team_framework.planner import FutureStatePlanner, PlannerLimits
from ptcg_team_framework.registry import get_adapter
from ptcg_team_framework.receipts import validate_training_receipt
from ptcg_team_framework.scoring import rank_with_optional_prior

from helpers import GraphGateway, GraphNode, TwoWorldBelief, observation


def terminal(result: int):
    return GraphNode(observation(result=result), NodeKind.TERMINAL, {})


def boundary(*, self_prizes: int = 6, opponent_prizes: int = 6):
    return GraphNode(
        observation(self_prizes=self_prizes, opponent_prizes=opponent_prizes),
        NodeKind.BOUNDARY,
        {},
    )


class PlannerTests(unittest.TestCase):
    def planner(self, graphs, *, depth=16, heuristic=False):
        return FutureStatePlanner(
            get_adapter("c385"),
            GraphGateway(graphs),
            TwoWorldBelief(),
            limits=PlannerLimits(
                worlds=2,
                max_depth=depth,
                max_unique_states=100,
                deadline_seconds=5,
                allow_heuristic_divergence=heuristic,
            ),
        )

    def test_proved_win_selected_in_every_paired_world(self) -> None:
        root = observation(options=(10, 20))
        graphs = {
            world: {
                "root": GraphNode(root, NodeKind.MAX, {10: "loss", 20: "win"}),
                "loss": terminal(1),
                "win": terminal(0),
            }
            for world in ("w0", "w1")
        }
        decision = self.planner(graphs).plan(root, [0])
        self.assertEqual(decision.selected, (1,))
        self.assertFalse(decision.used_fallback)
        self.assertEqual(decision.status, ProofStatus.PROVED)
        self.assertTrue(decision.receipt["paired_denominator_complete"])
        training = FutureStatePlanner.emit_training_receipt(
            decision,
            candidate_hash="candidate",
            deck_hash="deck",
            engine_hash="engine",
            bundle_hash="bundle",
        )
        self.assertTrue(validate_training_receipt(training).exact_eligible)

    def test_chance_is_adversarial_for_proof(self) -> None:
        root = observation(options=(10, 20))
        chance_obs = observation(options=(30, 31), context=99)
        graphs = {
            world: {
                "root": GraphNode(root, NodeKind.MAX, {10: "safe", 20: "coin"}),
                "safe": boundary(),
                "coin": GraphNode(chance_obs, NodeKind.CHANCE, {30: "win", 31: "loss"}),
                "win": terminal(0),
                "loss": terminal(1),
            }
            for world in ("w0", "w1")
        }
        decision = self.planner(graphs).plan(root, [0])
        self.assertEqual(decision.selected, (0,))
        risky = next(
            row for row in decision.ranked if row.action.physical_indices == (1,)
        )
        self.assertTrue(any(part.startswith("chance:") for part in risky.path))
        self.assertNotIn("card=30", repr(risky.path))
        self.assertNotIn("card=31", repr(risky.path))
        risky = next(row for row in decision.ranked if row.action.physical_indices == (1,))
        self.assertEqual(risky.score[0], 0)

    def test_opponent_min_node_uses_best_response(self) -> None:
        root = observation(options=(10, 20))
        response = observation(actor=1, options=(30, 31))
        graphs = {
            world: {
                "root": GraphNode(root, NodeKind.MAX, {10: "safe", 20: "reply"}),
                "safe": boundary(),
                "reply": GraphNode(response, NodeKind.MIN, {30: "win", 31: "loss"}),
                "win": terminal(0),
                "loss": terminal(1),
            }
            for world in ("w0", "w1")
        }
        decision = self.planner(graphs).plan(root, [0])
        self.assertEqual(decision.selected, (0,))

    def test_depth_cutoff_fails_closed_and_denominator_is_incomplete(self) -> None:
        root = observation(options=(10, 20))
        chain1 = observation(options=(30,))
        chain2 = observation(options=(40,))
        graphs = {
            world: {
                "root": GraphNode(root, NodeKind.MAX, {10: "safe", 20: "a"}),
                "safe": boundary(self_prizes=6, opponent_prizes=5),
                "a": GraphNode(chain1, NodeKind.MAX, {30: "b"}),
                "b": GraphNode(chain2, NodeKind.MAX, {40: "win"}),
                "win": terminal(0),
            }
            for world in ("w0", "w1")
        }
        decision = self.planner(graphs, depth=2).plan(root, [0])
        self.assertEqual(decision.selected, (0,))
        self.assertTrue(decision.used_fallback)
        self.assertFalse(decision.receipt["paired_denominator_complete"])
        self.assertIsNone(decision.receipt["runtime_error"])

    def test_transposition_is_counted_by_opaque_state_key(self) -> None:
        root = observation(options=(10, 20))
        fork = observation(options=(30, 31))
        shared = observation(options=(40,))
        graphs = {
            world: {
                "root": GraphNode(root, NodeKind.MAX, {10: "fork", 20: "safe"}),
                "fork": GraphNode(fork, NodeKind.MAX, {30: "shared", 31: "shared"}),
                "shared": GraphNode(shared, NodeKind.MAX, {40: "leaf"}),
                "leaf": boundary(),
                "safe": boundary(),
            }
            for world in ("w0", "w1")
        }
        decision = self.planner(graphs).plan(root, [1])
        hits = sum(row["transposition_hits"] for row in decision.receipt["searches"])
        self.assertGreater(hits, 0)

    def test_optional_scorer_orders_but_never_removes_candidate(self) -> None:
        class Scorer:
            version = "test"

            def score(self, features):
                return features["value"]

        rows = rank_with_optional_prior(
            (("a", {"value": 1.0}), ("b", {"value": 3.0})),
            Scorer(),
        )
        self.assertEqual([row.candidate for row in rows], ["b", "a"])
        self.assertEqual(len(rows), 2)


if __name__ == "__main__":
    unittest.main()
