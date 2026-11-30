"""Leakage and holdout tests using entirely synthetic, non-competition rows.

Run: python -m unittest discover -s tests -p test_training_features.py -v
PyTorch is optional for the rest of the archive; these tests need it installed.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import random
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

try:
    import torch
except ImportError:
    torch = None


def load_trainer():
    path = (Path(__file__).resolve().parents[1] / "source" / "project" /
            "scripts" / "train_arch_replay_curriculum_sample_prior.py")
    spec = importlib.util.spec_from_file_location("public_option_prior", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def synthetic_row(episode, *, event=0, seat=0):
    return {
        "source": f"synthetic/source-{episode}.json",
        "episode_id": episode,
        "event_index": event,
        "game_index": seat,
        "turn": 3,
        "select_context": "MAIN",
        "select_type": "MAIN",
        "record_type": "synthetic_only",
        "features": ["legal_retreat_seen", "my_bench_count:2"],
        "sample_weight": 1.0,
        "board": {"active_id": 101, "opp_active_id": 202,
                  "bench_size": 2, "opp_bench_size": 1, "hand_size": 4},
        "n_options": 2,
        "options": [
            {"idx": 0, "type": "END", "chosen": True},
            {"idx": 1, "type": "PLAY", "card_id": 303, "chosen": False},
        ],
    }


@unittest.skipIf(torch is None, "install torch to run trainer leakage tests")
class TrainingFeatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trainer = load_trainer()
        cls.previous_threads = torch.get_num_threads()
        torch.set_num_threads(1)

    @classmethod
    def tearDownClass(cls):
        torch.set_num_threads(cls.previous_threads)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def args(self, rows, **overrides):
        path = self.directory / f"rows-{len(list(self.directory.iterdir()))}.jsonl"
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        values = dict(data=str(path), hash_dim=128, max_state_tokens=32,
                      max_option_tokens=12, max_options=4, folds=5, val_fold=0,
                      val_frac=0.2, seed=7, device="cpu", epochs=1,
                      batch_size=8, emb_dim=8, hidden=16, lr=1e-3,
                      weight_decay=1e-4, miss_limit=2,
                      out_dir=str(self.directory / "model"))
        values.update(overrides)
        return Namespace(**values)

    def test_outcomes_chosen_tags_provenance_and_weights_do_not_change_inputs(self):
        first = synthetic_row(1)
        second = copy.deepcopy(first)
        first.update(reward=1, result="win", sample_weight=6.0,
                     record_type="win_only", team="winner", opponent="outcome_a")
        first["features"] += ["reward:1", "result:win", "retreat_chosen",
                               "attack_taken", "loss_games", "unknown_future_tag"]
        second.update(reward=0, result="loss", sample_weight=0.5,
                      record_type="loss_only", team="loser", opponent="outcome_b")
        second["features"] += ["reward:0", "result:loss", "end_taken",
                                "future_result:loss", "my_bench_count:invalid"]
        second["options"][0]["chosen"] = False
        second["options"][1]["chosen"] = True
        self.assertEqual(self.trainer._state_tokens(first), self.trainer._state_tokens(second))
        self.assertEqual(self.trainer._state_num(first, 4), self.trainer._state_num(second, 4))
        for before, after in zip(first["options"], second["options"]):
            self.assertEqual(self.trainer._option_tokens(before), self.trainer._option_tokens(after))
            self.assertEqual(self.trainer._option_num(before, 4), self.trainer._option_num(after, 4))

    def test_loss_weight_changes_loss_tensor_only(self):
        rows = [synthetic_row(episode) for episode in range(6)]
        weighted = copy.deepcopy(rows)
        for row in weighted:
            row["sample_weight"] = 5.0
        first = self.trainer.load_dataset(self.args(rows), torch.device("cpu"))
        second = self.trainer.load_dataset(self.args(weighted), torch.device("cpu"))
        for key in ("state_ids", "state_num", "opt_ids", "opt_num", "mask", "pick", "val_mask"):
            self.assertTrue(torch.equal(first[key], second[key]), key)
        self.assertFalse(torch.equal(first["weight"], second["weight"]))

    def test_episode_is_whole_across_seats_events_copies_and_row_order(self):
        rows = [synthetic_row(episode, event=event, seat=seat)
                for episode in range(8) for event in range(3) for seat in range(2)]
        duplicate = copy.deepcopy(rows[0])
        duplicate["source"] = "synthetic/a-copy-of-the-same-replay.json"
        rows.append(duplicate)
        assignments = []
        for order in (list(rows), list(reversed(rows))):
            data = self.trainer.load_dataset(self.args(order), torch.device("cpu"))
            by_episode = {}
            for row, is_validation in zip(order, data["val_mask"].tolist()):
                by_episode.setdefault(row["episode_id"], set()).add(is_validation)
            self.assertTrue(all(len(sides) == 1 for sides in by_episode.values()))
            self.assertGreater(data["meta"]["split"]["train_groups"], 0)
            self.assertGreater(data["meta"]["split"]["val_groups"], 0)
            self.assertEqual(data["meta"]["split"]["groups"], 8)
            assignments.append(by_episode)
        self.assertEqual(*assignments)

    def test_missing_episode_id_groups_whole_source_and_never_row_fallback(self):
        rows = [synthetic_row(episode, event=event, seat=seat)
                for episode in (1, 2) for event in range(4) for seat in range(2)]
        for row in rows:
            del row["episode_id"]
        data = self.trainer.load_dataset(self.args(rows, folds=2), torch.device("cpu"))
        sides = {}
        for row, is_validation in zip(rows, data["val_mask"].tolist()):
            sides.setdefault(row["source"], set()).add(is_validation)
        self.assertTrue(all(len(values) == 1 for values in sides.values()))
        self.assertEqual({next(iter(values)) for values in sides.values()}, {False, True})

        for row in rows:
            row["source"] = "synthetic/single-source.jsonl"
        with self.assertRaisesRegex(ValueError, "at least two independent"):
            self.trainer.load_dataset(self.args(rows), torch.device("cpu"))

    def test_missing_all_group_identity_fails_closed(self):
        rows = [synthetic_row(1), synthetic_row(2)]
        del rows[0]["source"]
        del rows[0]["episode_id"]
        with self.assertRaisesRegex(ValueError, "no stable episode_id or source"):
            self.trainer.load_dataset(self.args(rows), torch.device("cpu"))

    def test_nonfinite_or_nonpositive_weights_fail(self):
        for value in (0.0, -1.0, float("nan"), float("inf")):
            with self.subTest(weight=value):
                rows = [synthetic_row(1), synthetic_row(2)]
                rows[0]["sample_weight"] = value
                with self.assertRaisesRegex(ValueError, "sample_weight"):
                    self.trainer.load_dataset(self.args(rows), torch.device("cpu"))

    def test_one_epoch_uses_grouped_holdout_and_emits_new_schema(self):
        rows = [synthetic_row(episode, event=event)
                for episode in range(8) for event in range(2)]
        random.Random(42).shuffle(rows)
        result = self.trainer.train(self.args(rows))
        self.assertEqual(result["feature_schema"], "actor-public-option-prior-v2")
        self.assertGreater(result["train_rows"], 0)
        self.assertGreater(result["val_rows"], 0)
        self.assertEqual(result["train_rows"] + result["val_rows"], len(rows))
        self.assertEqual(result["split"]["groups"], 8)
        self.assertEqual(result["final_val"]["rows"], result["val_rows"])
        self.assertTrue((self.directory / "model" / "arch_replay_curriculum_sample_prior.pt").is_file())


if __name__ == "__main__":
    unittest.main()
