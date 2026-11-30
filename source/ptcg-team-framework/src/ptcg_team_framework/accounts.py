"""Per-account append-only ladder registries; no submission side effects."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Any, Mapping

from .receipts import canonical_json


@dataclass(frozen=True, slots=True)
class AccountManifest:
    account: str
    owner: str
    deck_slug: str
    competition: str = "pokemon-tcg-ai-battle"
    daily_quota: int = 5


class TeamLadderRegistry:
    """Keep candidates, submissions and episodes isolated by account."""

    streams = frozenset({"candidates", "submissions", "episodes", "replays", "quota"})

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    def create_account(self, manifest: AccountManifest) -> Path:
        account_dir = self.root / "accounts" / manifest.account
        account_dir.mkdir(parents=True, exist_ok=True)
        path = account_dir / "account.json"
        encoded = json.dumps(asdict(manifest), indent=2, sort_keys=True) + "\n"
        if path.exists() and path.read_text(encoding="utf-8") != encoded:
            raise FileExistsError(f"account manifest already differs: {path}")
        if not path.exists():
            with path.open("x", encoding="utf-8") as handle:
                handle.write(encoded)
        return path

    def append(self, account: str, stream: str, row: Mapping[str, Any]) -> Path:
        if stream not in self.streams:
            raise ValueError(f"unknown stream {stream!r}")
        account_dir = self.root / "accounts" / account
        manifest = account_dir / "account.json"
        if not manifest.exists():
            raise FileNotFoundError(f"unknown account {account!r}")
        destination = account_dir / f"{stream}.jsonl"
        with destination.open("a", encoding="utf-8") as handle:
            handle.write(canonical_json(dict(row)) + "\n")
        return destination

    def append_unique(
        self,
        account: str,
        stream: str,
        row: Mapping[str, Any],
        *,
        key: str,
    ) -> tuple[Path, bool]:
        value = row.get(key)
        if value is None:
            raise ValueError(f"row lacks unique key {key!r}")
        if any(existing.get(key) == value for existing in self.read(account, stream)):
            return self.root / "accounts" / account / f"{stream}.jsonl", False
        return self.append(account, stream, row), True

    def manifest(self, account: str) -> AccountManifest:
        path = self.root / "accounts" / account / "account.json"
        if not path.exists():
            raise FileNotFoundError(f"unknown account {account!r}")
        return AccountManifest(**json.loads(path.read_text(encoding="utf-8")))

    def read(self, account: str, stream: str) -> tuple[Mapping[str, Any], ...]:
        if stream not in self.streams:
            raise ValueError(f"unknown stream {stream!r}")
        path = self.root / "accounts" / account / f"{stream}.jsonl"
        if not path.exists():
            return ()
        return tuple(
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
