# SPDX-License-Identifier: MIT
"""Deck integrity/receipts and a fresh HTTP fetch of actual public deck data."""
import functools
import copy
import http.server
import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
import types
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("deck_retrieval", ROOT / "tools/decks.py")
decks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(decks)
asset_spec = importlib.util.spec_from_file_location("deck_official_assets", ROOT / "tools/official_assets.py")
assets = importlib.util.module_from_spec(asset_spec)
asset_spec.loader.exec_module(assets)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class DeckRetrievalTests(unittest.TestCase):
    def test_public_bundles_are_exact_whole_decks_and_not_official_mirrors(self):
        manifest = json.loads((decks.PUBLIC_DIR / "manifest.json").read_text(encoding="utf-8"))
        bundle = json.loads((decks.PUBLIC_DIR / "all-public-decks.json").read_text(encoding="utf-8"))
        entries = {entry["id"]: entry for entry in manifest["items"]}
        self.assertEqual(len(entries), len(manifest["items"]))
        self.assertEqual(len(bundle["decks"]), manifest["public_count"])
        for row in bundle["decks"]:
            with self.subTest(deck=row["id"]):
                data = (decks.PUBLIC_DIR / (row["id"] + ".csv")).read_bytes()
                self.assertEqual(len(decks.read_deck(data)), 60)
                self.assertEqual(decks.read_deck(data), row["cards"])
                self.assertEqual(row["csv_utf8"].encode("utf-8"), data)
                self.assertEqual(decks.sha(data), entries[row["id"]]["sha256"])
        self.assertNotIn("iono", {row["id"] for row in bundle["decks"]})
        for ident in ("iono", "dragapult-official", "lucario-official", "abomasnow-official"):
            self.assertEqual(entries[ident]["access"], "official_local")
            self.assertIsNone(entries[ident]["csv_path"])

    def test_sources_and_archetypes_remain_exact(self):
        for source, data in decks.public_specs():
            self.assertEqual(data, (decks.PUBLIC_DIR / (source["id"] + ".csv")).read_bytes())
        crustle = decks.read_deck((decks.PUBLIC_DIR / "crustle.csv").read_bytes())
        grim = decks.read_deck((decks.PUBLIC_DIR / "grimmsnarl.csv").read_bytes())
        raging = decks.read_deck((decks.PUBLIC_DIR / "raging-bolt.csv").read_bytes())
        self.assertTrue({344, 345, 414}.issubset(crustle))
        self.assertNotIn(648, crustle)
        self.assertTrue({646, 647, 648}.issubset(grim))
        self.assertTrue({63, 96}.issubset(raging))

    def test_invalid_whole_decks_are_rejected(self):
        for data in (b"1\n" * 59, b"1\n" * 61, b"1\n" * 59 + b"\n",
                     b"1\n" * 59 + b"0\n", b"1\n" * 59 + b"-2\n"):
            with self.subTest(data_length=len(data)), self.assertRaises(ValueError):
                decks.read_deck(data)

    def test_invalid_batch_does_not_partially_write(self):
        data = decks.card_bytes([1] * 60)  # Entirely synthetic test configuration.
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            good = dict(id="good", sha256=decks.sha(data), access="public_bundle")
            bad = dict(id="bad", sha256="0" * 64, access="public_bundle")
            with self.assertRaisesRegex(ValueError, "checksum"):
                decks.save_decks(out, [(good, data), (bad, data)], "test")
            self.assertFalse(out.exists())

    def test_sequential_export_and_official_restore_preserve_receipts_and_origins(self):
        # The restore payload is synthetic, not redistributed official card data.
        official = decks.card_bytes([2] * 60)
        entry = dict(id="synthetic-official", dataset="example/synthetic", sha256=decks.sha(official), access="official_local")
        source, data = decks.public_specs()[0]
        public = decks.deck_entry(source, data)
        def download(argv, check):
            folder = Path(argv[-1])
            with zipfile.ZipFile(folder / "synthetic.zip", "w") as archive:
                archive.writestr("deck.csv", official)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            decks.save_decks(out, [(public, data)], "public checkout")
            with patch.dict(sys.modules, {"official_assets": assets}), patch.object(decks.subprocess, "run", side_effect=download):
                receipt = decks.restore_official([entry], out, True)
            rows = {row["id"]: row for row in receipt["items"]}
            self.assertEqual(set(rows), {public["id"], entry["id"]})
            self.assertEqual(rows[public["id"]]["origin"], "public checkout")
            self.assertEqual(rows[entry["id"]]["origin"], "official Kaggle datasets; local use only")
            self.assertEqual(receipt["origin"], "mixed")
            # A retry keeps the original provenance and every previous receipt.
            retry = decks.save_decks(out, [(public, data)], "public retry")
            self.assertEqual(retry, receipt)
            self.assertEqual((out / (public["id"] + ".csv")).read_bytes(), data)

    def test_conflicts_corruption_and_concurrent_lock_do_not_replace_data(self):
        first, second = decks.card_bytes([1] * 60), decks.card_bytes([2] * 60)
        entry = dict(id="synthetic", sha256=decks.sha(first), access="public_bundle")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            decks.save_decks(out, [(entry, first)], "test")
            before = (out / "manifest.json").read_bytes()
            changed = {**entry, "sha256": decks.sha(second)}
            with self.assertRaisesRegex(ValueError, "overwrite"):
                decks.save_decks(out, [(changed, second)], "conflict")
            self.assertEqual((out / "manifest.json").read_bytes(), before)
            lock = out / ".deck-retrieval.lock"
            lock.write_text("test owner", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "lock"):
                decks.save_decks(out, [(entry, first)], "concurrent")
            self.assertTrue(lock.exists())
            lock.unlink()
            (out / "synthetic.csv").write_bytes(second)
            with self.assertRaisesRegex(ValueError, "existing receipt"):
                decks.save_decks(out, [(entry, first)], "corrupt")
            self.assertEqual((out / "synthetic.csv").read_bytes(), second)

    def test_fresh_http_fetch_and_batch_unpack_match_every_real_public_file(self):
        handler = functools.partial(QuietHandler, directory=str(ROOT / "docs"))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "clean-fetch"
            subprocess.run([sys.executable, str(ROOT / "tools/decks.py"), "fetch", "--deck", "all",
                            "--base-url", f"http://127.0.0.1:{server.server_port}/", "--out", str(out)],
                           check=True, capture_output=True)
            receipt = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(receipt["items"]), len(decks.public_specs()))
            for entry in receipt["items"]:
                self.assertEqual((out / entry["file"]).read_bytes(), (decks.PUBLIC_DIR / entry["file"]).read_bytes())
            offline = Path(tmp) / "offline-batch"
            subprocess.run([sys.executable, str(ROOT / "tools/decks.py"), "unpack", "--bundle",
                            str(decks.PUBLIC_DIR / "all-public-decks.json"), "--out", str(offline)],
                           check=True, capture_output=True)
            self.assertEqual(sorted(p.name for p in offline.glob("*.csv")), sorted(p.name for p in out.glob("*.csv")))

    def test_official_access_requires_explicit_rule_acceptance(self):
        with self.assertRaisesRegex(ValueError, "rules"):
            decks.restore_official([], Path("not-created"), False)
        for relative in ("../private.csv", "https://elsewhere.invalid/deck.csv", "/absolute.csv"):
            with self.assertRaises(ValueError):
                decks.public_url("https://example.invalid/", relative)

    def test_collector_never_reads_opponent_hand_or_face_down_prize_ids(self):
        current = {"players": [
            {"active": [{"cardId": 101}], "bench": [], "handCount": 3,
             "hand": [1, 2, 3], "prize": [7, 8]},
            {"active": [{"cardId": 202}], "bench": [{"cardId": 303}],
             "hand": [4, 5, 6], "prize": [9, 10]},
        ]}
        changed = copy.deepcopy(current)
        changed["players"][1]["hand"] = [999]
        changed["players"][1]["prize"] = [777]
        changed["players"][0]["prize"] = [555]
        self.assertEqual(decks.visible_board(current, 0), decks.visible_board(changed, 0))
        self.assertEqual(decks.visible_board(current, 0)["hand_size"], 3)


if __name__ == "__main__":
    unittest.main()
