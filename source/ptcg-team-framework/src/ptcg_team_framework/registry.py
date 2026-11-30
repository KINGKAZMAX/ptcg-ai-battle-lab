"""Deck selection API used by humans, Codex and the CLI."""

from __future__ import annotations

from .adapters import C385, DRAGAPULT, MEGA_LOPUNNY, RAGING_BOLT, StaticDeckAdapter


_REGISTRY: dict[str, StaticDeckAdapter] = {
    adapter.slug: adapter
    for adapter in (C385, MEGA_LOPUNNY, DRAGAPULT, RAGING_BOLT)
}


def list_adapters() -> tuple[StaticDeckAdapter, ...]:
    return tuple(_REGISTRY[name] for name in sorted(_REGISTRY))


def get_adapter(slug: str) -> StaticDeckAdapter:
    try:
        return _REGISTRY[slug]
    except KeyError as exc:
        choices = ", ".join(sorted(_REGISTRY))
        raise KeyError(f"unknown deck {slug!r}; choose one of: {choices}") from exc
