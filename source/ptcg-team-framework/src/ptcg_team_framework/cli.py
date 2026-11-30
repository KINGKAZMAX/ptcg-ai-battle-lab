"""Human- and Codex-friendly project, gate and bundle commands."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
from typing import Sequence

from .accounts import AccountManifest, TeamLadderRegistry
from .kaggle_client import KaggleClient, harvest_submission, sha256_file
from .packager import audit_exact_tar, build_bundle
from .registry import get_adapter, list_adapters
from .release import GateLevel, ReleaseEvidence, ReleaseGate
from .source_export import build_source_archive


def _write_new(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(text)


def initialize_workspace(destination: Path, deck_slug: str) -> tuple[Path, ...]:
    adapter = get_adapter(deck_slug)
    destination.mkdir(parents=True, exist_ok=True)
    files = {
        destination / "deck.csv": "".join(f"{card}\n" for card in adapter.deck),
        destination / "adapter.json": json.dumps(
            {
                "deck_slug": adapter.slug,
                "display_name": adapter.display_name,
                "motifs": adapter.motifs,
                "fixture_requirements": adapter.fixture_requirements,
            },
            indent=2,
            sort_keys=True,
        ) + "\n",
        destination / "AGENTS.md": (
            "# Codex entry\n\n"
            f"Selected deck: `{adapter.slug}`. Read `adapter.json`, then add "
            "only deck-specific roles, priors and fixtures. Do not copy or "
            "fork planner, terminal, hidden-info, release or packaging code.\n"
        ),
        destination / "fixtures" / "README.md": (
            "# Contract fixtures\n\n"
            "Add actor-public roots and expected semantic invariants here. "
            "A checkpoint is diagnostic; recovery requires a changed "
            "continuation to terminal under paired worlds.\n"
        ),
        destination / "README.md": (
            f"# {adapter.display_name} integration\n\n"
            "Run `ptcg-team doctor`, implement engine/fallback integration, "
            "then exercise Minor/Data Gate before any owner-authorized submit.\n"
        ),
    }
    for path, text in files.items():
        _write_new(path, text)
    return tuple(files)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ptcg-team")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("decks", help="list built-in deck adapters")
    doctor = sub.add_parser("doctor", help="validate all built-in adapters")
    doctor.add_argument("--deck")
    init = sub.add_parser("init", help="create a deck integration workspace")
    init.add_argument("--deck", required=True)
    init.add_argument("--dest", type=Path, required=True)
    init.add_argument("--account")
    init.add_argument("--owner", default="unassigned")
    package = sub.add_parser("package", help="build and exact-tar audit a starter")
    package.add_argument("--deck", required=True)
    package.add_argument("--framework-id", required=True)
    package.add_argument("--out", type=Path, required=True)
    package.add_argument("--sdk-cg", type=Path)
    account_package = sub.add_parser(
        "package-account",
        help="build from an account manifest and record the candidate",
    )
    account_package.add_argument("--root", type=Path, required=True)
    account_package.add_argument("--account", required=True)
    account_package.add_argument("--framework-id", required=True)
    account_package.add_argument("--out", type=Path, required=True)
    account_package.add_argument("--sdk-cg", type=Path)
    gate = sub.add_parser("gate", help="evaluate a release evidence JSON")
    gate.add_argument("--level", choices=[row.value for row in GateLevel], required=True)
    gate.add_argument("--evidence", type=Path, required=True)
    account = sub.add_parser("account-init", help="create an isolated account registry")
    account.add_argument("--root", type=Path, required=True)
    account.add_argument("--account", required=True)
    account.add_argument("--owner", required=True)
    account.add_argument("--deck", required=True)
    limits = sub.add_parser("limits", help="read current account quota usage")
    limits.add_argument("--root", type=Path, required=True)
    limits.add_argument("--account", required=True)
    harvest = sub.add_parser("harvest", help="fetch one submission's episodes/replays")
    harvest.add_argument("--root", type=Path, required=True)
    harvest.add_argument("--account", required=True)
    harvest.add_argument("--submission-id", type=int, required=True)
    harvest.add_argument("--logs", action="store_true")
    submit = sub.add_parser("submit", help="owner-authorized, gate-bound Kaggle submit")
    submit.add_argument("--root", type=Path, required=True)
    submit.add_argument("--account", required=True)
    submit.add_argument("--owner", required=True)
    submit.add_argument("--bundle", type=Path, required=True)
    submit.add_argument("--expected-sha256", required=True)
    submit.add_argument("--gate-report", type=Path, required=True)
    submit.add_argument("--message", required=True)
    submit.add_argument("--confirm", choices=("SUBMIT",), required=True)
    export = sub.add_parser(
        "export-source", help="privacy-scan and build a deterministic handoff archive"
    )
    export.add_argument("--out", type=Path, required=True)
    export.add_argument(
        "--source-root",
        type=Path,
        help="project checkout root (normally discovered from the working directory)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "decks":
        for adapter in list_adapters():
            print(f"{adapter.slug}\t{adapter.display_name}")
        return 0
    if args.command == "doctor":
        adapters = (get_adapter(args.deck),) if args.deck else list_adapters()
        failures = 0
        for adapter in adapters:
            errors = adapter.validate()
            print(f"{adapter.slug}: {'OK' if not errors else '; '.join(errors)}")
            failures += bool(errors)
        return 1 if failures else 0
    if args.command == "init":
        created = initialize_workspace(args.dest, args.deck)
        if args.account:
            registry = TeamLadderRegistry(args.dest / "research" / "team-ladder")
            created += (
                registry.create_account(
                    AccountManifest(args.account, args.owner, args.deck)
                ),
            )
        for path in created:
            print(path)
        return 0
    if args.command == "package":
        receipt = build_bundle(
            args.out,
            deck_slug=args.deck,
            framework_id=args.framework_id,
            sdk_cg_dir=args.sdk_cg,
        )
        print(json.dumps(asdict(receipt), default=str, indent=2, sort_keys=True))
        return 0
    if args.command == "package-account":
        registry = TeamLadderRegistry(args.root)
        manifest = registry.manifest(args.account)
        receipt = build_bundle(
            args.out,
            deck_slug=manifest.deck_slug,
            framework_id=args.framework_id,
            sdk_cg_dir=args.sdk_cg,
        )
        registry.append_unique(
            args.account,
            "candidates",
            {
                "candidateHash": receipt.sha256,
                "bundle": str(receipt.bundle),
                "deckSlug": receipt.deck_slug,
                "frameworkId": receipt.framework_id,
                "manifestSha256": receipt.manifest_sha256,
                "size": receipt.size,
            },
            key="candidateHash",
        )
        print(json.dumps(asdict(receipt), default=str, indent=2, sort_keys=True))
        return 0
    if args.command == "gate":
        evidence = ReleaseEvidence(**json.loads(args.evidence.read_text(encoding="utf-8")))
        report = ReleaseGate().evaluate(evidence, GateLevel(args.level))
        payload = asdict(report)
        payload["level"] = report.level.value
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0 if report.passed else 1
    if args.command == "account-init":
        get_adapter(args.deck)
        registry = TeamLadderRegistry(args.root)
        path = registry.create_account(
            AccountManifest(args.account, args.owner, args.deck)
        )
        print(path)
        return 0
    if args.command == "limits":
        registry = TeamLadderRegistry(args.root)
        manifest = registry.manifest(args.account)
        usage = KaggleClient().submission_limits(manifest.competition)
        payload = {
            **usage,
            "dailyQuota": manifest.daily_quota,
            "remainingToday": max(
                0, manifest.daily_quota - int(usage.get("numToday", 0))
            ),
        }
        registry.append(args.account, "quota", payload)
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0
    if args.command == "harvest":
        registry = TeamLadderRegistry(args.root)
        registry.manifest(args.account)
        receipt = harvest_submission(
            KaggleClient(),
            registry,
            account=args.account,
            submission_id=args.submission_id,
            include_logs=args.logs,
        )
        print(json.dumps(asdict(receipt), indent=2, sort_keys=True))
        return 1 if receipt.replay_failures else 0
    if args.command == "submit":
        registry = TeamLadderRegistry(args.root)
        manifest = registry.manifest(args.account)
        if args.owner != manifest.owner:
            raise PermissionError("--owner does not match account manifest")
        gate_report = json.loads(args.gate_report.read_text(encoding="utf-8"))
        if gate_report.get("passed") is not True:
            raise PermissionError("release gate report did not pass")
        actual_hash = sha256_file(args.bundle)
        if actual_hash != args.expected_sha256:
            raise ValueError("bundle SHA256 differs from authorized hash")
        audit = audit_exact_tar(args.bundle)
        if audit.get("deck_slug") != manifest.deck_slug:
            raise ValueError("exact-tar deck does not match account manifest")
        if not all(
            audit.get(key) is True
            for key in (
                "last_callable_is_agent",
                "no_file_exec",
                "reset_smoke",
                "thin_surface",
                "deck_matches",
                "manifest_verified",
            )
        ):
            raise RuntimeError(f"exact-tar audit failed: {audit}")
        client = KaggleClient()
        usage = client.submission_limits(manifest.competition)
        if int(usage.get("numToday", 0)) >= manifest.daily_quota:
            raise RuntimeError("daily submission quota is exhausted")
        output = client.submit(
            manifest.competition,
            args.bundle,
            args.message,
            authorized=args.confirm == "SUBMIT",
        )
        registry.append(
            args.account,
            "submissions",
            {
                "bundleSha256": actual_hash,
                "gateLevel": gate_report.get("level"),
                "message": args.message,
                "owner": args.owner,
                "cliOutput": output,
            },
        )
        print(output)
        return 0
    if args.command == "export-source":
        receipt = build_source_archive(args.out, source_root=args.source_root)
        print(json.dumps(asdict(receipt), default=str, indent=2, sort_keys=True))
        return 0
    raise AssertionError(args.command)


if __name__ == "__main__":
    raise SystemExit(main())
