from __future__ import annotations

import json
from pathlib import Path
import tempfile
import tarfile
import unittest
from unittest.mock import patch

from ptcg_team_framework.accounts import AccountManifest, TeamLadderRegistry
from ptcg_team_framework.cli import initialize_workspace, main as cli_main
from ptcg_team_framework.packager import audit_exact_tar, build_bundle
from ptcg_team_framework.kaggle_client import KaggleClient, harvest_submission
from ptcg_team_framework.receipts import ReceiptStore, validate_training_receipt
from ptcg_team_framework.release import (
    GateLevel,
    ReleaseEvidence,
    ReleaseGate,
    validate_append_only_manifest_chain,
)
from ptcg_team_framework.source_export import build_source_archive


def minor_evidence(**changes):
    values = {
        "deck_valid": True,
        "changed_loss_checkpoints": 2,
        "improved_loss_checkpoints": 1,
        "representative_wins": 5,
        "regressed_wins": 0,
        "entry_smoke": True,
        "reset_smoke": True,
        "exact_tar_smoke": True,
        "runtime_errors": 0,
        "bundle_hash": "abc",
    }
    values.update(changes)
    return ReleaseEvidence(**values)


class WorkflowTests(unittest.TestCase):
    def test_minor_and_major_gates_are_separate(self) -> None:
        gate = ReleaseGate()
        evidence = minor_evidence()
        self.assertTrue(gate.evaluate(evidence, GateLevel.MINOR_DATA).passed)
        major = gate.evaluate(evidence, GateLevel.MAJOR_PROOF)
        self.assertFalse(major.passed)
        self.assertIn("empty_frozen_loss_universe", major.failures)

    def test_major_gate_passes_only_complete_proof(self) -> None:
        evidence = minor_evidence(
            frozen_losses=4,
            recovered_losses=4,
            open_losses=0,
            paired_worlds_complete=True,
            terminal_continuations_complete=True,
            full_win_guard=True,
            draw_guard=True,
            holdout_guard=True,
            exact_labels=4,
        )
        self.assertTrue(ReleaseGate().evaluate(evidence, GateLevel.MAJOR_PROOF).passed)

    def test_manifest_chain_rejects_rewrite(self) -> None:
        manifests = [
            {"members": [{"id": "a", "hash": "1"}]},
            {"members": [{"id": "a", "hash": "2"}]},
        ]
        self.assertTrue(validate_append_only_manifest_chain(manifests))

    def test_receipt_store_is_content_addressed_and_validates_proof(self) -> None:
        receipt = {
            "root_hash": "r",
            "encoder_version": "e",
            "candidate_population": [],
            "paired_world_ids": ["w"],
            "transitions": [],
            "chance": [],
            "cutoffs": [],
            "terminal": {"result": "WIN"},
            "proof_status": "PROVED",
            "candidate_hash": "c",
            "deck_hash": "d",
            "engine_hash": "e",
            "bundle_hash": "b",
            "paired_denominator_complete": True,
        }
        self.assertTrue(validate_training_receipt(receipt).exact_eligible)
        with tempfile.TemporaryDirectory() as raw:
            store = ReceiptStore(raw)
            first = store.append(receipt)
            second = store.append(receipt)
            self.assertEqual(first, second)
            self.assertEqual(len((Path(raw) / "receipt-index.jsonl").read_text().splitlines()), 1)

    def test_accounts_are_isolated_append_only_streams(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            registry = TeamLadderRegistry(raw)
            registry.create_account(AccountManifest("a", "alice", "c385"))
            registry.create_account(AccountManifest("b", "bob", "dragapult"))
            registry.append("a", "submissions", {"id": 1})
            registry.append("b", "submissions", {"id": 2})
            self.assertEqual(registry.read("a", "submissions"), ({"id": 1},))
            self.assertEqual(registry.read("b", "submissions"), ({"id": 2},))

    def test_limits_records_an_account_quota_receipt(self) -> None:
        class FakeClient:
            def submission_limits(self, competition):
                self.competition = competition
                return {"numToday": 2, "dailyLimit": 5}

        with tempfile.TemporaryDirectory() as raw:
            registry = TeamLadderRegistry(raw)
            registry.create_account(AccountManifest("a", "alice", "c385"))
            with patch(
                "ptcg_team_framework.cli.KaggleClient",
                return_value=FakeClient(),
            ):
                self.assertEqual(
                    cli_main(["limits", "--root", raw, "--account", "a"]),
                    0,
                )
            self.assertEqual(
                registry.read("a", "quota"),
                ({
                    "dailyLimit": 5,
                    "dailyQuota": 5,
                    "numToday": 2,
                    "remainingToday": 3,
                },),
            )

    def test_account_package_uses_manifest_deck_and_records_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw) / "ladder"
            registry = TeamLadderRegistry(root)
            registry.create_account(
                AccountManifest("drag", "owner", "dragapult")
            )
            bundle = Path(raw) / "submission.tar.gz"
            result = cli_main(
                [
                    "package-account",
                    "--root",
                    str(root),
                    "--account",
                    "drag",
                    "--framework-id",
                    "drag-v1",
                    "--out",
                    str(bundle),
                ]
            )
            self.assertEqual(result, 0)
            self.assertEqual(audit_exact_tar(bundle)["deck_slug"], "dragapult")
            candidates = registry.read("drag", "candidates")
            self.assertEqual(len(candidates), 1)
            self.assertEqual(candidates[0]["deckSlug"], "dragapult")

    def test_workspace_init_only_adds_deck_integration_files(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            destination = Path(raw) / "dragapult"
            paths = initialize_workspace(destination, "dragapult")
            self.assertEqual(len(paths), 5)
            self.assertEqual(len((destination / "deck.csv").read_text().splitlines()), 60)
            self.assertFalse(any("planner" in path.name for path in destination.rglob("*")))
            self.assertIn("Selected deck: `dragapult`", (destination / "AGENTS.md").read_text())

    def test_deterministic_exact_tar_thin_surface(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            first = build_bundle(
                Path(raw) / "one.tar.gz",
                deck_slug="c385",
                framework_id="test-v1",
            )
            second = build_bundle(
                Path(raw) / "two.tar.gz",
                deck_slug="c385",
                framework_id="test-v1",
            )
            self.assertEqual(first.sha256, second.sha256)
            audit = audit_exact_tar(first.bundle)
            self.assertTrue(audit["last_callable_is_agent"])
            self.assertTrue(audit["no_file_exec"])
            self.assertTrue(audit["reset_smoke"])
            self.assertTrue(audit["thin_surface"])
            self.assertTrue(audit["deck_matches"])
            self.assertTrue(audit["manifest_verified"])
            self.assertEqual(audit["deck_slug"], "c385")

    def test_kaggle_submit_api_requires_explicit_authorization(self) -> None:
        with self.assertRaises(PermissionError):
            KaggleClient(executable="definitely-not-called").submit(
                "competition", "bundle.tar.gz", "message"
            )

    def test_harvest_is_idempotent_by_episode_id(self) -> None:
        class FakeClient:
            def episodes(self, submission_id):
                return (
                    {"id": 10, "state": "COMPLETED"},
                    {"id": 11, "state": "COMPLETED"},
                )

            def replay(self, episode_id, destination):
                path = Path(destination)
                path.mkdir(parents=True, exist_ok=True)
                (path / "replay.json").write_text(
                    json.dumps({"id": episode_id}), encoding="utf-8"
                )

            def logs(self, episode_id, agent_index, destination):
                raise AssertionError("logs not requested")

        with tempfile.TemporaryDirectory() as raw:
            registry = TeamLadderRegistry(raw)
            registry.create_account(AccountManifest("a", "alice", "c385"))
            first = harvest_submission(
                FakeClient(), registry, account="a", submission_id=99
            )
            second = harvest_submission(
                FakeClient(), registry, account="a", submission_id=99
            )
            self.assertEqual(first.episodes_added, 2)
            self.assertEqual(second.episodes_added, 0)
            self.assertEqual(first.replays_downloaded, 2)
            self.assertEqual(second.replays_downloaded, 0)
            replay_rows = registry.read("a", "replays")
            self.assertEqual(len(replay_rows), 2)
            self.assertEqual(
                {row["episodeId"] for row in replay_rows}, {10, 11}
            )
            self.assertTrue(
                all(len(row["snapshotHash"]) == 64 for row in replay_rows)
            )

    def test_source_export_is_deterministic_and_privacy_scanned(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            first = build_source_archive(Path(raw) / "one.tar.gz")
            second = build_source_archive(Path(raw) / "two.tar.gz")
            self.assertEqual(first.sha256, second.sha256)
            self.assertGreater(first.files, 20)
            with tarfile.open(first.archive, "r:gz") as archive:
                names = archive.getnames()
            self.assertIn(
                "ptcg-team-framework/SOURCE_MANIFEST.json", names
            )
            self.assertFalse(any("__pycache__" in name for name in names))

    def test_source_export_round_trip_is_identical(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            first = build_source_archive(root / "first.tar.gz")
            extracted = root / "extracted"
            extracted.mkdir()
            with tarfile.open(first.archive, "r:gz") as archive:
                archive.extractall(extracted, filter="data")
            second = build_source_archive(
                root / "second.tar.gz",
                source_root=extracted / "ptcg-team-framework",
            )
            self.assertEqual(first.sha256, second.sha256)
            with tarfile.open(second.archive, "r:gz") as archive:
                names = archive.getnames()
            self.assertEqual(
                names.count("ptcg-team-framework/SOURCE_MANIFEST.json"), 1
            )

    def test_source_export_rejects_a_non_project_root(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            with self.assertRaisesRegex(ValueError, "not a .* source root"):
                build_source_archive(
                    Path(raw) / "out.tar.gz", source_root=raw
                )


if __name__ == "__main__":
    unittest.main()
