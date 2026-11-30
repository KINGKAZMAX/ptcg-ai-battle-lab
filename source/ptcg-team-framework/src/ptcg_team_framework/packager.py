"""Deterministic thin-shell bundle builder and exact-tar verifier."""

from __future__ import annotations

from dataclasses import dataclass
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
from typing import Any

from .registry import get_adapter


MAX_BUNDLE_BYTES = int(197.7 * 1024 * 1024)


@dataclass(frozen=True, slots=True)
class BundleReceipt:
    bundle: Path
    sha256: str
    size: int
    framework_id: str
    deck_slug: str
    public_symbols: tuple[str, ...]
    last_callable_is_agent: bool
    no_file_exec: bool
    reset_smoke: bool
    manifest_verified: bool
    manifest_sha256: str


def _main_source(
    deck_slug: str,
    framework_id: str,
    deck: tuple[int, ...],
    *,
    with_sdk: bool,
) -> str:
    factory = "create_cg_agent" if with_sdk else "create_agent"
    return (
        "import ptcg_team_framework.runtime as _runtime\n"
        f"DECK = {list(deck)!r}\n"
        f"FRAMEWORK_ID = {framework_id!r}\n"
        "LAST_RUNTIME_REPORT = {}\n"
        f"agent = _runtime.{factory}({deck_slug!r}, DECK, LAST_RUNTIME_REPORT)\n"
        "del _runtime\n"
    )


def build_bundle(
    destination: Path | str,
    *,
    deck_slug: str,
    framework_id: str,
    sdk_cg_dir: Path | str | None = None,
) -> BundleReceipt:
    adapter = get_adapter(deck_slug)
    errors = adapter.validate()
    if errors:
        raise ValueError("invalid deck adapter: " + "; ".join(errors))
    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    package_source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="ptcg-team-bundle-") as raw_dir:
        root = Path(raw_dir)
        (root / "main.py").write_text(
            _main_source(
                deck_slug,
                framework_id,
                adapter.deck,
                with_sdk=sdk_cg_dir is not None,
            ),
            encoding="utf-8",
        )
        (root / "deck.csv").write_text(
            "".join(f"{card_id}\n" for card_id in adapter.deck),
            encoding="utf-8",
        )
        shutil.copytree(
            package_source,
            root / "ptcg_team_framework",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        if sdk_cg_dir is not None:
            sdk = Path(sdk_cg_dir)
            if not sdk.is_dir() or not (sdk / "api.py").is_file():
                raise FileNotFoundError(f"invalid SDK cg directory: {sdk}")
            shutil.copytree(
                sdk,
                root / "cg",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
        file_hashes = {
            path.relative_to(root).as_posix(): hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
            for path in sorted(root.rglob("*"), key=lambda p: p.as_posix())
            if path.is_file()
        }
        manifest = {
            "schema": "ptcg-team-bundle-manifest-v1",
            "deck_slug": deck_slug,
            "framework_id": framework_id,
            "files": file_hashes,
        }
        (root / "MANIFEST.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        with output.open("wb") as raw:
            with gzip.GzipFile(
                filename="", fileobj=raw, mode="wb", mtime=0
            ) as compressed:
                with tarfile.open(fileobj=compressed, mode="w") as archive:
                    for path in sorted(root.rglob("*"), key=lambda p: p.as_posix()):
                        relative = path.relative_to(root).as_posix()
                        info = archive.gettarinfo(str(path), arcname=relative)
                        info.uid = info.gid = 0
                        info.uname = info.gname = ""
                        info.mtime = 0
                        if path.is_file():
                            with path.open("rb") as handle:
                                archive.addfile(info, handle)
                        else:
                            archive.addfile(info)
    audit = audit_exact_tar(output)
    if output.stat().st_size > MAX_BUNDLE_BYTES:
        raise ValueError(
            f"bundle is {output.stat().st_size} bytes; limit is {MAX_BUNDLE_BYTES}"
        )
    if not all(
        audit.get(key) is True
        for key in (
            "last_callable_is_agent",
            "no_file_exec",
            "reset_smoke",
            "deck_matches",
            "thin_surface",
            "manifest_verified",
        )
    ):
        raise RuntimeError(f"exact-tar audit failed: {audit}")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    return BundleReceipt(
        bundle=output,
        sha256=digest,
        size=output.stat().st_size,
        framework_id=framework_id,
        deck_slug=deck_slug,
        public_symbols=audit["public_symbols"],
        last_callable_is_agent=audit["last_callable_is_agent"],
        no_file_exec=audit["no_file_exec"],
        reset_smoke=audit["reset_smoke"],
        manifest_verified=audit["manifest_verified"],
        manifest_sha256=audit["manifest_sha256"],
    )


def audit_exact_tar(bundle: Path | str) -> dict[str, Any]:
    path = Path(bundle)
    with tempfile.TemporaryDirectory(prefix="ptcg-team-audit-") as raw_dir:
        root = Path(raw_dir)
        with tarfile.open(path, "r:gz") as archive:
            archive.extractall(root, filter="data")
        source = (root / "main.py").read_text(encoding="utf-8")
        manifest_path = root / "MANIFEST.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected_files = manifest.get("files") or {}
        actual_files = {
            item.relative_to(root).as_posix(): hashlib.sha256(
                item.read_bytes()
            ).hexdigest()
            for item in root.rglob("*")
            if item.is_file() and item.name != "MANIFEST.json"
        }
        manifest_verified = actual_files == expected_files
        namespace: dict[str, Any] = {}
        previous_cwd = Path.cwd()
        previous_path = list(sys.path)
        cached_modules = {
            name: module
            for name, module in tuple(sys.modules.items())
            if name == "ptcg_team_framework" or name.startswith("ptcg_team_framework.")
        }
        try:
            for name in cached_modules:
                sys.modules.pop(name, None)
            os.chdir(root)
            sys.path.insert(0, str(root))
            exec(compile(source, "main.py", "exec"), namespace)
            callables = [value for value in namespace.values() if callable(value)]
            agent = namespace.get("agent")
            last_callable = bool(callables and callables[-1] is agent)
            first = agent({"select": None, "current": None, "logs": []})
            second = agent({"select": None, "current": None, "logs": []})
        finally:
            for name in tuple(sys.modules):
                if name == "ptcg_team_framework" or name.startswith("ptcg_team_framework."):
                    sys.modules.pop(name, None)
            sys.modules.update(cached_modules)
            os.chdir(previous_cwd)
            sys.path[:] = previous_path
        expected = [
            int(value)
            for value in (root / "deck.csv").read_text(encoding="utf-8").split()
        ]
        public = tuple(
            key for key in namespace if not key.startswith("_")
        )
        return {
            "public_symbols": public,
            "last_callable_is_agent": last_callable,
            "no_file_exec": "__file__" not in namespace,
            "reset_smoke": first == expected == second,
            "deck_matches": namespace.get("DECK") == expected,
            "thin_surface": public
            == ("DECK", "FRAMEWORK_ID", "LAST_RUNTIME_REPORT", "agent"),
            "manifest_verified": manifest_verified,
            "manifest_sha256": hashlib.sha256(
                manifest_path.read_bytes()
            ).hexdigest(),
            "deck_slug": manifest.get("deck_slug"),
            "framework_id": manifest.get("framework_id"),
        }
