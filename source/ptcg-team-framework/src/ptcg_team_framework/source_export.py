"""Deterministic, privacy-scanned open-source handoff archive."""

from __future__ import annotations

from dataclasses import dataclass
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile


_EXCLUDED_PARTS = frozenset(
    {".git", ".venv", "__pycache__", "build", "dist", "research"}
)
_EXCLUDED_SUFFIXES = frozenset({".pyc", ".pyo"})
_FORBIDDEN_TEXT = re.compile(
    "/" + "Users" + r"/[^/\s]+"
    + "|Developer" + "/" + "Hackathon"
    + "|KGAT" + r"_[A-Za-z0-9_-]+"
    + "|access" + "_token"
)


@dataclass(frozen=True, slots=True)
class SourceArchiveReceipt:
    archive: Path
    sha256: str
    size: int
    files: int
    manifest_sha256: str


def _is_source_root(path: Path) -> bool:
    return (
        (path / "pyproject.toml").is_file()
        and (path / "src" / "ptcg_team_framework").is_dir()
    )


def _discover_source_root() -> Path:
    """Find a checkout root without mistaking an installed wheel for one."""

    candidates = (*Path.cwd().resolve().parents,)
    for candidate in (Path.cwd().resolve(), *candidates):
        if _is_source_root(candidate):
            return candidate
    module_candidate = Path(__file__).resolve().parents[2]
    if _is_source_root(module_candidate):
        return module_candidate
    raise ValueError(
        "cannot locate a ptcg-team-framework source checkout; run from the "
        "project directory or pass source_root explicitly"
    )


def _included(path: Path, root: Path) -> bool:
    relative = path.relative_to(root)
    return (
        path.is_file()
        and relative.as_posix() != "SOURCE_MANIFEST.json"
        and not (_EXCLUDED_PARTS & set(relative.parts))
        and path.suffix not in _EXCLUDED_SUFFIXES
        and not any(part.endswith(".egg-info") for part in relative.parts)
    )


def build_source_archive(
    destination: Path | str,
    *,
    source_root: Path | str | None = None,
) -> SourceArchiveReceipt:
    root = (
        Path(source_root).resolve()
        if source_root is not None
        else _discover_source_root()
    )
    if not _is_source_root(root):
        raise ValueError(f"not a ptcg-team-framework source root: {root}")
    files = tuple(
        sorted(
            (path for path in root.rglob("*") if _included(path, root)),
            key=lambda path: path.relative_to(root).as_posix(),
        )
    )
    if not files:
        raise ValueError(f"source root has no files: {root}")
    hashes: dict[str, str] = {}
    for path in files:
        relative = path.relative_to(root).as_posix()
        data = path.read_bytes()
        if path.suffix in {".py", ".md", ".toml", ".json", ".txt"}:
            text = data.decode("utf-8")
            match = _FORBIDDEN_TEXT.search(text)
            if match:
                raise ValueError(
                    f"privacy scan rejected {relative}: {match.group(0)!r}"
                )
        hashes[relative] = hashlib.sha256(data).hexdigest()
    manifest = {
        "schema": "ptcg-team-source-manifest-v1",
        "project": "ptcg-team-framework",
        "files": hashes,
    }
    manifest_bytes = (
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("wb") as raw:
        with gzip.GzipFile(
            filename="", fileobj=raw, mode="wb", mtime=0
        ) as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as archive:
                for path in files:
                    relative = path.relative_to(root).as_posix()
                    info = archive.gettarinfo(
                        str(path),
                        arcname=f"ptcg-team-framework/{relative}",
                    )
                    info.uid = info.gid = 0
                    info.uname = info.gname = ""
                    info.mtime = 0
                    with path.open("rb") as handle:
                        archive.addfile(info, handle)
                info = tarfile.TarInfo(
                    "ptcg-team-framework/SOURCE_MANIFEST.json"
                )
                info.size = len(manifest_bytes)
                info.mode = 0o644
                info.mtime = 0
                archive.addfile(info, io.BytesIO(manifest_bytes))
    return SourceArchiveReceipt(
        archive=output,
        sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
        size=output.stat().st_size,
        files=len(files),
        manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
    )
