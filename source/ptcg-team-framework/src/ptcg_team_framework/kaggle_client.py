"""Explicit Kaggle CLI boundary for quota, episodes, replay and submission."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import subprocess
from typing import Any, Mapping, Sequence

from .accounts import TeamLadderRegistry


@dataclass(frozen=True, slots=True)
class HarvestReceipt:
    account: str
    submission_id: int
    episodes_seen: int
    episodes_added: int
    replays_downloaded: int
    replay_failures: tuple[str, ...]


def _replay_snapshot(
    account_root: Path,
    replay_dir: Path,
    *,
    episode_id: int,
    submission_id: int,
) -> Mapping[str, Any] | None:
    files = {
        path.relative_to(replay_dir).as_posix(): sha256_file(path)
        for path in sorted(replay_dir.rglob("*"), key=lambda item: item.as_posix())
        if path.is_file()
    }
    if not files:
        return None
    content = json.dumps(files, sort_keys=True, separators=(",", ":"))
    return {
        "episodeId": episode_id,
        "submissionId": submission_id,
        "path": replay_dir.relative_to(account_root).as_posix(),
        "files": files,
        "snapshotHash": hashlib.sha256(content.encode("utf-8")).hexdigest(),
    }


class KaggleClient:
    def __init__(self, executable: str = "kaggle") -> None:
        self.executable = executable

    def _run(self, arguments: Sequence[str]) -> str:
        completed = subprocess.run(
            [self.executable, *arguments],
            check=True,
            capture_output=True,
            text=True,
        )
        return completed.stdout.strip()

    def submission_limits(self, competition: str) -> Mapping[str, int]:
        output = self._run(
            ["competitions", "submission-limits", competition, "--json"]
        )
        value = json.loads(output)
        if not isinstance(value, Mapping):
            raise TypeError("submission-limits did not return an object")
        return {str(key): int(item) for key, item in value.items()}

    def episodes(self, submission_id: int) -> tuple[Mapping[str, Any], ...]:
        output = self._run(
            [
                "competitions",
                "episodes",
                str(submission_id),
                "--format",
                "json",
            ]
        )
        if not output or output == "No episodes found":
            return ()
        value, _ = json.JSONDecoder().raw_decode(output)
        if not isinstance(value, list):
            raise TypeError("episodes did not return a list")
        return tuple(row for row in value if isinstance(row, Mapping))

    def replay(self, episode_id: int, destination: Path | str) -> None:
        target = Path(destination)
        target.mkdir(parents=True, exist_ok=True)
        self._run(
            [
                "competitions",
                "replay",
                str(episode_id),
                "--path",
                str(target),
                "--quiet",
            ]
        )

    def logs(
        self,
        episode_id: int,
        agent_index: int,
        destination: Path | str,
    ) -> None:
        target = Path(destination)
        target.mkdir(parents=True, exist_ok=True)
        self._run(
            [
                "competitions",
                "logs",
                str(episode_id),
                str(agent_index),
                "--path",
                str(target),
                "--quiet",
            ]
        )

    def submit(
        self,
        competition: str,
        bundle: Path | str,
        message: str,
        *,
        authorized: bool = False,
    ) -> str:
        if not authorized:
            raise PermissionError("owner authorization is required for submission")
        return self._run(
            [
                "competitions",
                "submit",
                competition,
                "--file",
                str(Path(bundle)),
                "--message",
                message,
            ]
        )


def harvest_submission(
    client: KaggleClient,
    registry: TeamLadderRegistry,
    *,
    account: str,
    submission_id: int,
    include_logs: bool = False,
) -> HarvestReceipt:
    account_root = registry.root / "accounts" / account
    rows = client.episodes(submission_id)
    added = 0
    downloads = 0
    failures: list[str] = []
    for row in rows:
        episode_id = row.get("id")
        if not isinstance(episode_id, int):
            failures.append("episode_without_integer_id")
            continue
        payload = {**row, "submissionId": submission_id}
        _, was_added = registry.append_unique(
            account,
            "episodes",
            payload,
            key="id",
        )
        added += was_added
        replay_dir = account_root / "replays" / str(episode_id)
        if not replay_dir.exists() or not any(replay_dir.iterdir()):
            try:
                client.replay(episode_id, replay_dir)
                downloads += 1
            except Exception as exc:
                failures.append(f"replay {episode_id}: {type(exc).__name__}: {exc}")
        if include_logs:
            for index in (0, 1):
                try:
                    client.logs(episode_id, index, replay_dir / "logs")
                except Exception as exc:
                    failures.append(
                        f"logs {episode_id}/{index}: {type(exc).__name__}: {exc}"
                    )
        snapshot = _replay_snapshot(
            account_root,
            replay_dir,
            episode_id=episode_id,
            submission_id=submission_id,
        )
        if snapshot is not None:
            registry.append_unique(
                account,
                "replays",
                snapshot,
                key="snapshotHash",
            )
    return HarvestReceipt(
        account,
        submission_id,
        len(rows),
        added,
        downloads,
        tuple(failures),
    )


def sha256_file(path: Path | str) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()
