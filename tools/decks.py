# SPDX-License-Identifier: MIT
"""Retrieve exact 60-card configurations and exercise a local training pipeline.

Public downloads contain deck IDs only, never the official engine/card database.
Run --help. Official restores require the reader's own Kaggle access and rules.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DIR = ROOT / "docs/downloads/decks"
DEFAULT_BASE = "https://kingkazmax.github.io/ptcg-ai-battle-lab/"
CSV_SOURCES = (
    ("archaludon", "archaludon", "Archaludon ex / Cinderace", "archaludon_ex_cinderace.csv", "agent/archaludon_agent.py"),
    ("dragapult", "dragapult", "Dragapult ex local research variant", "real_dragapult_ex.csv", None),
    ("alakazam", "alakazam", "Alakazam historical best5 configuration", "ryotasueyoshi_alakazam_best5.csv", "agent/alakazam_agent.py"),
    ("lucario", "lucario", "Mega Lucario ex local research variant", "real_mega_lucario_ex.csv", "agent/lucario_policy.py"),
    ("grimmsnarl", "grimmsnarl", "Marnie's Grimmsnarl ex historical flg configuration", "top_lb_01_flg.csv", None),
    ("starmie", "starmie", "Mega Starmie ex / Mega Froslass ex", "starmie_froslass_ashleysandlin.csv", "agent/starmie_agent.py"),
    ("abomasnow", "abomasnow", "Mega Abomasnow ex local research variant", "real_mega_abomasnow_ex.csv", None),
)
ADAPTER_SOURCES = (
    ("crustle", "crustle", "Crustle / Articuno framework c385", "c385"),
    ("mega-lopunny", "mega-lopunny", "Mega Lopunny / Dudunsparce framework", "mega_lopunny"),
    ("raging-bolt", "raging-bolt", "Raging Bolt / Ogerpon framework", "raging_bolt"),
    ("dragapult-framework", "dragapult", "Dragapult framework adapter", "dragapult"),
)
OFFICIAL_IDS = {
    "kiyotah/iono-deck": ("iono", "iono"),
    "kiyotah/dragapult-ex-deck": ("dragapult-official", "dragapult"),
    "kiyotah/mega-lucario-ex-deck": ("lucario-official", "lucario"),
    "kiyotah/mega-abomasnow-ex-deck": ("abomasnow-official", "abomasnow"),
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_deck(data: bytes) -> list[int]:
    lines = data.decode("utf-8-sig").splitlines()
    if len(lines) != 60 or any(not re.fullmatch(r"[1-9][0-9]*", s.strip()) for s in lines):
        raise ValueError("deck must contain exactly 60 nonempty positive integer-ID lines")
    return [int(line.strip()) for line in lines]


def card_bytes(cards: list[int]) -> bytes:
    return ("\n".join(map(str, cards)) + "\n").encode("utf-8")


def adapter_deck(path: Path) -> list[int]:
    """Read the MIT adapter's literal tuple without executing its source."""
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "StaticDeckAdapter":
            for keyword in node.keywords:
                if keyword.arg == "deck":
                    cards = list(ast.literal_eval(keyword.value))
                    read_deck(card_bytes(cards))
                    return cards
    raise ValueError(f"no literal adapter deck in {path.name}")


def public_specs(root: Path = ROOT) -> list[tuple[dict, bytes]]:
    entries = []
    for ident, deck_id, name, filename, agent in CSV_SOURCES:
        path = root / "source/project/agent_decks" / filename
        entries.append((dict(id=ident, deck_id=deck_id, name=name,
                             source_path=path.relative_to(root).as_posix(),
                             agent_path="source/project/" + agent if agent else None,
                             variant="project_research_configuration",
                             rights="Already-public project configuration; retain repository notices."), path.read_bytes()))
    for ident, deck_id, name, module in ADAPTER_SOURCES:
        path = root / "source/ptcg-team-framework/src/ptcg_team_framework/adapters" / (module + ".py")
        entries.append((dict(id=ident, deck_id=deck_id, name=name,
                             source_path=path.relative_to(root).as_posix(),
                             agent_path=path.relative_to(root).as_posix(),
                             variant="framework_adapter", rights="MIT framework deck configuration."),
                        card_bytes(adapter_deck(path))))
    return entries


def deck_entry(spec: dict, data: bytes) -> dict:
    cards = read_deck(data)
    counts = Counter(cards)
    return {**spec, "access": "public_bundle", "card_count": 60,
            "sha256": sha(data), "ordered_ids_sha256": sha(card_bytes(cards)),
            "multiset_sha256": sha(card_bytes(sorted(cards))),
            "csv_path": f"downloads/decks/{spec['id']}.csv",
            "bundle_path": "downloads/decks/all-public-decks.json",
            "composition": [{"id": n, "count": counts[n]} for n in sorted(counts)],
            "validation": "exact_60_integer_ids_and_sha256; engine legality requires local SDK"}


def official_specs(root: Path = ROOT) -> list[dict]:
    recipes = json.loads((root / "catalogs/sources/official-deck-restore.json").read_text(encoding="utf-8"))["entries"]
    entries = []
    for recipe in recipes:
        ident, deck_id = OFFICIAL_IDS[recipe["dataset"]]
        entries.append({"id": ident, "deck_id": deck_id, "name": recipe["dataset"],
                        "access": "official_local", "variant": "official_original",
                        "card_count": 60, "sha256": recipe["sha256"], "csv_path": None,
                        "bundle_path": None, "source_path": None, "agent_path": None,
                        "source_url": recipe["source_url"], "dataset": recipe["dataset"],
                        "target": recipe["target"], "rights": "Official access and competition-use terms; not mirrored."})
    return entries


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_public() -> dict:
    entries, bundled = [], []
    for spec, data in public_specs():
        entry = deck_entry(spec, data)
        entries.append(entry)
        PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
        (PUBLIC_DIR / (spec["id"] + ".csv")).write_bytes(data)
        bundled.append({"id": spec["id"], "cards": read_deck(data),
                        "csv_utf8": data.decode("utf-8"), "sha256": sha(data)})
    all_items = entries + official_specs()
    manifest = {"schema_version": 1, "bundle_type": "exact_60_card_ids_only",
                "manifest_path": "downloads/decks/manifest.json",
                "batch_path": "downloads/decks/all-public-decks.json",
                "items": all_items, "public_count": len(entries),
                "official_local_count": len(all_items) - len(entries),
                "excludes": ["engine", "full card database", "replays", "weights", "private pilot code"]}
    write_json(PUBLIC_DIR / "manifest.json", manifest)
    write_json(PUBLIC_DIR / "all-public-decks.json", {"schema_version": 1, "decks": bundled})
    ui_items = []
    for entry in all_items:
        ident = entry["id"]
        verb = "restore" if entry["access"] == "official_local" else "fetch"
        command = f"python tools/decks.py {verb} --deck {ident} --out data/local/decks"
        if verb == "restore":
            command += " --rules-accepted"
        ui_items.append({**entry, "cli": {
            "export": f"python tools/decks.py export --deck {ident} --out data/local/decks" if verb == "fetch" else None,
            "fetch": command,
            "smoke": f"python tools/decks.py smoke --deck-file data/local/decks/{ident}.csv --sdk source/project/data/sim/sample_submission" + (" --pilot archaludon" if ident == "archaludon" else " --pilot legal-random"),
            "collect": f"python tools/decks.py collect --deck-file data/local/decks/{ident}.csv --sdk source/project/data/sim/sample_submission --games 4 --steps 200 --out data/local/curriculum/{ident}.jsonl" + (" --pilot archaludon" if ident == "archaludon" else " --pilot legal-random"),
            "train": f"python tools/decks.py train --data data/local/curriculum/{ident}.jsonl --out data/local/models/{ident} --epochs 3"
        }, "notes": ["Full 60-card ordered configuration, not a single cover card.",
                     "Framework adapter and local research variants are separate; a deck list does not include a private pilot.",
                     "Collection is a plumbing check, not competitive RL; legal-random examples teach a random policy unless a suitable pilot is explicitly selected."]})
    write_json(ROOT / "docs/data/deck-downloads.json", {**manifest, "updated_date": "2026-12-01", "items": ui_items})
    return manifest


def selected(entries: list[dict], ident: str, access: str) -> list[dict]:
    if ident == "all":
        result = [entry for entry in entries if entry["access"] == access]
    else:
        result = [entry for entry in entries if entry["id"] == ident]
    if not result:
        raise ValueError("unknown deck id; use list")
    if any(entry["access"] != access for entry in result):
        raise ValueError("this deck requires official local restore, not a public download")
    return result


def save_decks(out: Path, pairs: list[tuple[dict, bytes]], origin: str) -> dict:
    # Validate every candidate before touching any deck. A directory lock serializes
    # retrievals; the receipt is merged and replaced atomically, never truncated.
    incoming_ids = set()
    for entry, data in pairs:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", entry["id"]):
            raise ValueError("unsafe deck identifier")
        if entry["id"] in incoming_ids:
            raise ValueError("duplicate deck id in requested bundle")
        incoming_ids.add(entry["id"])
        if sha(data) != entry["sha256"]:
            raise ValueError(f"checksum mismatch for {entry['id']}")
        read_deck(data)
    out.mkdir(parents=True, exist_ok=True)
    lock = out / ".deck-retrieval.lock"
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as error:
        raise ValueError("another retrieval holds this output directory lock; retry after it finishes") from error
    temporary = None
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(str(os.getpid()))
        manifest_path = out / "manifest.json"
        old = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {"items": []}
        merged = {}
        for entry in old["items"]:
            ident = entry["id"]
            if (not re.fullmatch(r"[a-z0-9][a-z0-9-]*", ident)
                    or entry["file"] != ident + ".csv" or ident in merged):
                raise ValueError("unsafe or duplicate entry in existing receipt")
            data = (out / entry["file"]).read_bytes()
            if sha(data) != entry["sha256"] or len(read_deck(data)) != entry["card_count"]:
                raise ValueError(f"existing receipt no longer matches local deck: {ident}")
            merged[ident] = {**entry, "origin": entry.get("origin", old.get("origin", "legacy receipt"))}
        for entry, data in pairs:
            ident = entry["id"]
            path = out / (ident + ".csv")
            if path.exists() and path.read_bytes() != data:
                raise ValueError(f"refusing to overwrite different local deck: {ident}")
            if ident in merged and (merged[ident]["sha256"] != entry["sha256"]
                                    or merged[ident]["access"] != entry["access"]):
                raise ValueError(f"conflicting retrieval receipt for {ident}")
        for entry, data in pairs:
            ident = entry["id"]
            path = out / (ident + ".csv")
            if not path.exists():
                with path.open("xb") as stream:
                    stream.write(data)
            if ident not in merged:
                merged[ident] = {"id": ident, "file": ident + ".csv", "sha256": sha(data),
                                 "card_count": 60, "access": entry["access"], "origin": origin}
        sources = sorted({entry["origin"] for entry in merged.values()})
        receipt = {"schema_version": 1, "origin": sources[0] if len(sources) == 1 else "mixed",
                   "sources": sources, "items": [merged[key] for key in sorted(merged)]}
        with tempfile.NamedTemporaryFile(dir=out, prefix=".manifest-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write((json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, manifest_path)
        return receipt
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
        lock.unlink()


def fetch_bytes(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read(2**20 + 1)
    if len(data) > 2**20:
        raise ValueError("deck response exceeds 1 MiB limit")
    return data


def public_url(base: str, relative: str) -> str:
    parsed = urllib.parse.urlparse(base)
    if parsed.scheme not in {"http", "https"} or parsed.username or parsed.password:
        raise ValueError("base URL must be HTTP(S), without credentials")
    if relative.startswith("/") or ".." in Path(relative).parts or urllib.parse.urlparse(relative).scheme:
        raise ValueError("unsafe manifest download path")
    return urllib.parse.urljoin(base.rstrip("/") + "/", relative)


def restore_official(entries: list[dict], out: Path, accepted: bool) -> dict:
    if not accepted:
        raise ValueError("read and accept applicable Kaggle rules, then pass --rules-accepted")
    from official_assets import extract_safe
    pairs = []
    with tempfile.TemporaryDirectory(prefix="ptcg-official-decks-") as temporary:
        cache = Path(temporary)
        for entry in entries:
            folder = cache / entry["id"]
            folder.mkdir()
            sibling = Path(sys.executable).with_name("kaggle.exe" if sys.platform == "win32" else "kaggle")
            executable = str(sibling) if sibling.is_file() else "kaggle"
            subprocess.run([executable, "datasets", "download", "-d", entry["dataset"], "-p", str(folder)], check=True)
            for archive in folder.glob("*.zip"):
                extract_safe(archive, folder / "unpacked")
            matching = [path for path in folder.rglob("deck.csv") if sha(path.read_bytes()) == entry["sha256"]]
            if not matching:
                raise ValueError(f"{entry['id']}: official bytes changed or deck.csv missing; no unverified substitute")
            pairs.append((entry, matching[0].read_bytes()))
        return save_decks(out, pairs, "official Kaggle datasets; local use only")


def sdk_import(sdk: Path):
    sdk = sdk.resolve()
    parent = sdk.parent if sdk.name == "cg" else sdk
    if not (parent / "cg/game.py").is_file():
        raise ValueError("--sdk must point to cg/ or its parent containing cg/game.py")
    sys.path.insert(0, str(parent))
    sys.path.insert(0, str(ROOT / "source/project"))
    from cg import game
    from cg.sim import Battle, lib
    from cg.api import all_card_data
    return game, Battle, lib, {card.cardId for card in all_card_data()}


def checked_choice(obs: dict, policy) -> list[int]:
    selection = obs["select"]
    choice = policy(obs)
    count = len(selection["option"])
    if (not isinstance(choice, list) or any(type(index) is not int or not 0 <= index < count for index in choice)
            or len(set(choice)) != len(choice)
            or not selection["minCount"] <= len(choice) <= selection["maxCount"]):
        raise ValueError("policy violated the official legal-selection contract")
    return choice


def visible_board(current: dict, seat: int) -> dict:
    """Actor-visible summaries only; never read an opponent hand or prize ID."""
    players = current.get("players") or []
    if len(players) != 2:
        return {}
    own, opponent = players[seat], players[1 - seat]
    def active_id(player):
        active = player.get("active") or []
        return active[0].get("cardId") if active and isinstance(active[0], dict) else None
    return {"active_id": active_id(own), "opp_active_id": active_id(opponent),
            "bench_size": len([p for p in own.get("bench", []) if p]),
            "opp_bench_size": len([p for p in opponent.get("bench", []) if p]),
            "hand_size": own.get("handCount", len(own.get("hand") or [])),
            "supporter_played": bool(current.get("supporterPlayed")),
            "energy_attached": bool(current.get("energyAttached"))}


def local_runs(args) -> dict:
    deck_file = args.deck_file.resolve()
    cards = read_deck(deck_file.read_bytes())
    game, Battle, lib, known = sdk_import(args.sdk)
    from cg.api import OptionType, SelectContext, SelectType
    def enum_name(enum, value):
        try:
            return enum(value).name
        except (ValueError, TypeError):
            return str(value)
    if set(cards) - known:
        raise ValueError("deck contains IDs absent from the locally installed official engine")
    rng = random.Random(args.seed)
    def legal_random(obs):
        selection = obs["select"]
        return rng.sample(range(len(selection["option"])), selection["maxCount"])
    policies = [legal_random, legal_random]
    if args.pilot == "archaludon":
        if not {169, 190}.issubset(cards):
            raise ValueError("archaludon pilot requires an Archaludon/Duraludon deck; no automatic deck substitution")
        for seat in range(2):
            path = ROOT / "source/project/agent/archaludon_agent.py"
            spec = importlib.util.spec_from_file_location(f"local_arch_smoke_{seat}", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            policies[seat] = module.agent
    reports, rows = [], []
    for number in range(args.games):
        obs, start = game.battle_start(cards, cards)
        if obs is None:
            raise ValueError(f"official engine rejected deck (errorType={start.errorType})")
        report = {"episode": number, "legal_decisions": 0, "terminal_result": None}
        try:
            for step in range(args.steps):
                current = obs.get("current") or {}
                if current.get("result", -1) != -1:
                    report["terminal_result"] = current["result"]
                    break
                if not obs.get("select"):
                    break
                seat = int(lib.GetBattleData(Battle.battle_ptr).selectPlayer)
                choice = checked_choice(obs, policies[seat])
                report["legal_decisions"] += 1
                options = obs["select"]["option"]
                if args.command == "collect" and len(choice) == 1 and len(options) <= 64:
                    parsed = []
                    for index, option in enumerate(options):
                        option = option if isinstance(option, dict) else {}
                        parsed.append({"idx": index, "type": enum_name(OptionType, option.get("type")),
                                       "card_id": option.get("cardId"), "attack_id": option.get("attackId"),
                                       "chosen": index == choice[0]})
                    rows.append({"schema": "arch_replay_curriculum_sample_v1", "record_type": "local_pipeline_check",
                                 "source": "local-engine/" + sha(deck_file.read_bytes())[:12],
                                 "episode_id": f"local-{args.seed}-{number}", "game_index": seat,
                                 "event_index": step, "turn": current.get("turn", 0),
                                 "select_context": enum_name(SelectContext, obs["select"].get("context")),
                                 "select_type": enum_name(SelectType, obs["select"].get("type")),
                                 "board": visible_board(current, seat), "features": [], "options": parsed,
                                 "n_options": len(parsed), "sample_weight": 1.0})
                obs = game.battle_select(choice)
        finally:
            game.battle_finish()
        reports.append(report)
    result = {"schema_version": 1, "deck_sha256": sha(deck_file.read_bytes()), "card_count": 60,
              "pilot": args.pilot, "games": args.games, "reports": reports, "rows": len(rows),
              "status": "LOCAL_PIPELINE_CHECK_ONLY", "competitive_validation": False,
              "seed_policy": "Python policy RNG only; native engine RNG is not controlled",
              "data_rights": "Generated locally under the installed engine's terms; do not publish automatically"}
    if args.command == "collect":
        if len({row["episode_id"] for row in rows}) < 2:
            raise ValueError("collector needs at least two independent episodes with single-choice rows")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        if args.out.exists():
            raise ValueError("refusing to overwrite an existing curriculum; choose a new --out")
        args.out.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        result["data_sha256"] = sha(args.out.read_bytes())
        result["episode_groups"] = len({row["episode_id"] for row in rows})
        write_json(args.out.with_suffix(".manifest.json"), result)
    elif args.out:
        write_json(args.out, result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build-public", help="regenerate only allowlisted public deck CSV/JSON data")
    sub.add_parser("list", help="list public configurations and official local restores")
    for name in ("export", "fetch", "restore"):
        command = sub.add_parser(name)
        command.add_argument("--deck", required=True, help="exact variant ID, or all within this access class")
        command.add_argument("--out", type=Path, required=True)
        if name == "fetch":
            command.add_argument("--base-url", default=DEFAULT_BASE)
        if name == "restore":
            command.add_argument("--rules-accepted", action="store_true")
    verify = sub.add_parser("verify")
    verify.add_argument("--manifest", type=Path, required=True)
    unpack = sub.add_parser("unpack", help="materialize a downloaded whole-batch JSON file offline")
    unpack.add_argument("--bundle", type=Path, required=True)
    unpack.add_argument("--out", type=Path, required=True)
    for name in ("smoke", "collect"):
        command = sub.add_parser(name)
        command.add_argument("--deck-file", type=Path, required=True)
        command.add_argument("--sdk", type=Path, required=True)
        command.add_argument("--pilot", choices=("legal-random", "archaludon"), default="legal-random")
        command.add_argument("--games", type=int, default=1 if name == "smoke" else 4)
        command.add_argument("--steps", type=int, default=20 if name == "smoke" else 200)
        command.add_argument("--seed", type=int, default=71)
        command.add_argument("--out", type=Path, required=name == "collect")
    train = sub.add_parser("train")
    train.add_argument("--data", type=Path, required=True)
    train.add_argument("--out", type=Path, required=True)
    train.add_argument("--device", choices=("cpu", "cuda", "auto"), default="cpu")
    train.add_argument("--epochs", type=int, default=3)
    args = parser.parse_args()
    if args.command == "build-public":
        result = build_public()
    elif args.command == "train":
        args.out.mkdir(parents=True, exist_ok=True)
        manifest = args.data.with_suffix(".manifest.json")
        data_sha256 = sha(args.data.read_bytes())
        if manifest.is_file():
            supplied = json.loads(manifest.read_text(encoding="utf-8"))
            if supplied.get("data_sha256") != data_sha256:
                raise ValueError("dataset manifest lacks a matching data_sha256; regenerate its receipt")
        if not manifest.is_file():
            manifest = args.out.resolve() / "input-manifest.json"
            write_json(manifest, {"schema_version": 1, "data_sha256": data_sha256,
                                  "input": args.data.name, "rights": "caller-supplied local data"})
        argv = [sys.executable, str(ROOT / "source/project/scripts/train_arch_replay_curriculum_sample_prior.py"),
                "--data", str(args.data.resolve()), "--manifest", str(manifest.resolve()), "--out-dir", str(args.out.resolve()),
                "--out-json", str(args.out.resolve() / "training.json"),
                "--out-md", str(args.out.resolve() / "training.md"),
                "--report", str(args.out.resolve() / "report.md"), "--device", args.device,
                "--epochs", str(args.epochs)]
        subprocess.run(argv, check=True)
        return 0
    elif args.command in {"smoke", "collect"}:
        if args.games < 1 or args.steps < 1:
            raise ValueError("games and steps must be positive")
        result = local_runs(args)
    elif args.command == "unpack":
        bundle = json.loads(args.bundle.read_text(encoding="utf-8"))
        pairs = []
        for entry in bundle["decks"]:
            data = entry["csv_utf8"].encode("utf-8")
            if read_deck(data) != entry["cards"]:
                raise ValueError("batch card array differs from its CSV")
            pairs.append(({**entry, "access": "public_bundle"}, data))
        result = save_decks(args.out, pairs, "public JSON batch")
    elif args.command == "verify":
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        for entry in manifest["items"]:
            path = args.manifest.parent / entry["file"]
            if path.resolve().parent != args.manifest.parent.resolve():
                raise ValueError("unsafe receipt deck path")
            data = path.read_bytes()
            if sha(data) != entry["sha256"] or len(read_deck(data)) != entry["card_count"]:
                raise ValueError("deck verification failed")
        result = {"status": "PASS", "decks": len(manifest["items"])}
    else:
        manifest = json.loads((PUBLIC_DIR / "manifest.json").read_text(encoding="utf-8"))
        if args.command == "list":
            result = manifest
        elif args.command == "restore":
            result = restore_official(selected(manifest["items"], args.deck, "official_local"), args.out, args.rules_accepted)
        elif args.command == "export":
            chosen = selected(manifest["items"], args.deck, "public_bundle")
            result = save_decks(args.out, [(entry, (PUBLIC_DIR / (entry["id"] + ".csv")).read_bytes()) for entry in chosen], "public checkout")
        else:
            remote = json.loads(fetch_bytes(public_url(args.base_url, "downloads/decks/manifest.json")))
            chosen = selected(remote["items"], args.deck, "public_bundle")
            pairs = [(entry, fetch_bytes(public_url(args.base_url, entry["csv_path"]))) for entry in chosen]
            result = save_decks(args.out, pairs, public_url(args.base_url, "downloads/decks/manifest.json"))
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
