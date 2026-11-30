from __future__ import annotations

import unittest

from ptcg_team_framework.actions import (
    ActionPopulationLimitError,
    enumerate_semantic_actions,
)
from ptcg_team_framework.belief import ArchetypeProfile, FixedCountBeliefModel
from ptcg_team_framework.encoder import PublicStateEncoder
from ptcg_team_framework.fixtures import run_adapter_fixture
from ptcg_team_framework.ledger import PublicLedger
from ptcg_team_framework.registry import get_adapter, list_adapters
from ptcg_team_framework.terminal import base_nonterminal_score
from ptcg_team_framework.terminal import EngineTerminalSemantics

from helpers import observation


class ContractTests(unittest.TestCase):
    def test_all_four_adapters_and_fixtures(self) -> None:
        adapters = list_adapters()
        self.assertEqual(
            {row.slug for row in adapters},
            {"c385", "mega-lopunny", "dragapult", "raging-bolt"},
        )
        for adapter in adapters:
            self.assertEqual(adapter.validate(), ())
            self.assertEqual(len(adapter.deck), 60)
            results = run_adapter_fixture(adapter)
            self.assertTrue(results)
            self.assertEqual(
                [row for row in results if not row.passed],
                [],
                msg=f"{adapter.slug}: {results}",
            )

    def test_actor_public_digest_ignores_opponent_hand_and_prize_identity(self) -> None:
        left = observation(own_hand=(10,), opponent_hand=(20, 21))
        right = observation(own_hand=(10,), opponent_hand=(999, 998))
        left["current"]["players"][1]["prize"] = [{"id": 30}] * 6
        right["current"]["players"][1]["prize"] = [{"id": 777}] * 6
        encoder = PublicStateEncoder()
        self.assertEqual(encoder.encode(left).digest(), encoder.encode(right).digest())
        right["current"]["players"][0]["hand"] = [{"id": 11}]
        self.assertNotEqual(encoder.encode(left).digest(), encoder.encode(right).digest())

    def test_root_perspective_stays_private_during_opponent_controller(self) -> None:
        left = observation(actor=1, own_hand=(10,), opponent_hand=(20, 21))
        right = observation(actor=1, own_hand=(10,), opponent_hand=(998, 999))
        encoder = PublicStateEncoder()
        # root perspective 0: player 1 controls this simulated response, but
        # player 1 hand identities remain private to the root policy.
        self.assertEqual(
            encoder.encode(left, perspective=0).digest(),
            encoder.encode(right, perspective=0).digest(),
        )
        state = encoder.encode(left, perspective=0)
        self.assertEqual(state.actor, 0)
        self.assertEqual(state.controller, 1)

    def test_prize_margin_is_root_actor_perspective(self) -> None:
        state = PublicStateEncoder().encode(
            observation(actor=1, self_prizes=5, opponent_prizes=2)
        )
        # players[0] has five prizes, players[1] has two; from root actor 0,
        # opponent - self = 2 - 5 = -3 even though current actor is 1.
        self.assertEqual(base_nonterminal_score(state, 0)[1], -3)
        self.assertEqual(base_nonterminal_score(state, 1)[1], 3)

    def test_order_sensitive_and_unordered_selection(self) -> None:
        root = observation(options=(10, 11), context=42)
        root["select"]["minCount"] = root["select"]["maxCount"] = 2
        self.assertEqual(len(enumerate_semantic_actions(root)), 1)
        self.assertEqual(
            len(enumerate_semantic_actions(root, ordered_contexts=frozenset({42}))),
            2,
        )

    def test_exact_physical_twins_deduplicate(self) -> None:
        root = observation(options=(10, 10))
        self.assertEqual(len(enumerate_semantic_actions(root)), 1)

    def test_large_physical_twin_selection_does_not_expand_permutations(self) -> None:
        root = observation(options=(10,) * 30)
        root["select"]["minCount"] = root["select"]["maxCount"] = 15
        actions = enumerate_semantic_actions(root)
        self.assertEqual(len(actions), 1)
        self.assertEqual(len(actions[0].physical_indices), 15)

    def test_semantic_population_limit_fails_explicitly(self) -> None:
        root = observation(options=tuple(range(10, 20)))
        root["select"]["minCount"] = root["select"]["maxCount"] = 5
        with self.assertRaises(ActionPopulationLimitError):
            enumerate_semantic_actions(root, limit=5)

    def test_belief_is_stable_under_private_hand_identity_change(self) -> None:
        profile = ArchetypeProfile(
            "mirror",
            tuple([1] * 4 + [2] * 4 + list(range(3, 55))),
            frozenset({1, 2}),
        )
        left = observation(opponent_hand=(100, 101))
        right = observation(opponent_hand=(900, 901))
        for root in (left, right):
            root["current"]["players"][1]["active"] = [{"id": 1, "hp": 10, "maxHp": 10}]
            root["current"]["players"][1]["deckCount"] = 51
        first = FixedCountBeliefModel((profile,))
        first.observe(left)
        second = FixedCountBeliefModel((profile,))
        second.observe(right)
        self.assertEqual(first.snapshot(), second.snapshot())
        self.assertEqual(
            first.paired_worlds(left, 2),
            second.paired_worlds(right, 2),
        )

    def test_public_ledger_tracks_energy_status_and_control_obligations(self) -> None:
        root = observation(options=(10,))
        root["current"]["players"][0]["active"][0]["energies"] = [1, 2]
        root["current"]["players"][0]["poisoned"] = True
        root["current"]["players"][0]["deckCount"] = 1
        root["select"]["option"][0]["type"] = 13
        snapshot = PublicLedger().observe(root)
        self.assertEqual(snapshot.self_energy_count, 2)
        self.assertIn("poisoned", snapshot.self_statuses)
        self.assertIn("SELF_DECK_CLOCK_CRITICAL", snapshot.control_obligations)
        self.assertIn("ATTACK_AVAILABLE", snapshot.control_obligations)

    def test_terminal_reason_is_taken_from_public_result_log(self) -> None:
        root = observation(result=0)
        root["logs"] = [{"result": 0, "reason": 2}]
        certificate = EngineTerminalSemantics().score_terminal_or_forced(root, 0)
        self.assertIsNotNone(certificate)
        self.assertEqual(certificate.reason, "required_draw_deckout")


if __name__ == "__main__":
    unittest.main()
