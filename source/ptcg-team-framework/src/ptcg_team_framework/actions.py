"""Complete physical-to-semantic action enumeration."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .models import SemanticAction


def _integer(value: Any, default: int = -1) -> int:
    return int(value) if isinstance(value, (int, bool)) else default


def _option_key(option: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        _integer(option.get("type")),
        _integer(option.get("cardId")),
        _integer(option.get("attackId")),
        _integer(option.get("number")),
        _integer(option.get("count")),
        _integer(option.get("specialConditionType")),
        _integer(option.get("playerIndex")),
        _integer(option.get("area")),
        _integer(option.get("inPlayArea")),
        _integer(option.get("inPlayIndex")),
        _integer(option.get("toolIndex")),
        _integer(option.get("energyIndex")),
        _integer(option.get("index")),
    )


def enumerate_semantic_actions(
    observation: Mapping[str, Any],
    *,
    ordered_contexts: frozenset[int] | None = None,
    limit: int | None = None,
) -> tuple[SemanticAction, ...]:
    """Enumerate the complete legal semantic population.

    Selection order is preserved only for contexts declared order-sensitive.
    In other contexts, permutations of the same selected semantic multiset are
    equivalent and collapse to one representative. Physical twins collapse
    only when every semantic option field matches exactly.
    """

    select = observation.get("select") or {}
    raw_options = select.get("option") or []
    options = [option if isinstance(option, Mapping) else {} for option in raw_options]
    minimum = max(0, _integer(select.get("minCount"), 0))
    maximum = min(len(options), max(minimum, _integer(select.get("maxCount"), minimum)))
    context = _integer(select.get("context"))
    order_matters = context in (ordered_contexts or frozenset())
    groups: dict[tuple[Any, ...], list[int]] = {}
    for index, option in enumerate(options):
        groups.setdefault(_option_key(option), []).append(index)
    ordered_groups = tuple(sorted(groups.items(), key=lambda row: repr(row[0])))
    capacities = tuple(len(indices) for _, indices in ordered_groups)
    result: list[SemanticAction] = []
    for counts in _multiset_count_vectors(capacities, minimum, maximum):
        if order_matters:
            orders = _unique_group_orders(counts)
        else:
            orders = (
                tuple(
                    group_index
                    for group_index, count in enumerate(counts)
                    for _ in range(count)
                ),
            )
        for order in orders:
            offsets = [0] * len(ordered_groups)
            physical: list[int] = []
            semantic: list[tuple[Any, ...]] = []
            for group_index in order:
                key, indices = ordered_groups[group_index]
                physical.append(indices[offsets[group_index]])
                semantic.append(key)
                offsets[group_index] += 1
            semantic_key = tuple(semantic)
            label = "|".join(
                f"type={part[0]}:card={part[1]}:attack={part[2]}:target={part[8]}/{part[9]}"
                for part in semantic_key
            ) or "PASS"
            result.append(
                SemanticAction(tuple(physical), semantic_key, label)
            )
            if limit is not None and len(result) > limit:
                raise ActionPopulationLimitError(limit, tuple(result[:limit]))
    return tuple(result)


def _multiset_count_vectors(
    capacities: Sequence[int],
    minimum: int,
    maximum: int,
):
    counts = [0] * len(capacities)

    def visit(index: int, total: int):
        if index == len(capacities):
            if minimum <= total <= maximum:
                yield tuple(counts)
            return
        upper = min(capacities[index], maximum - total)
        for count in range(upper + 1):
            counts[index] = count
            yield from visit(index + 1, total + count)
        counts[index] = 0

    yield from visit(0, 0)


def _unique_group_orders(counts: Sequence[int]):
    remaining = list(counts)
    path: list[int] = []
    total = sum(counts)

    def visit():
        if len(path) == total:
            yield tuple(path)
            return
        for index, count in enumerate(remaining):
            if count <= 0:
                continue
            remaining[index] -= 1
            path.append(index)
            yield from visit()
            path.pop()
            remaining[index] += 1

    yield from visit()


class ActionPopulationLimitError(RuntimeError):
    def __init__(
        self,
        limit: int,
        partial: tuple[SemanticAction, ...],
    ) -> None:
        super().__init__(f"semantic action population exceeds {limit}")
        self.limit = limit
        self.partial = partial


def first_legal_physical_action(
    observation: Mapping[str, Any],
) -> tuple[int, ...]:
    select = observation.get("select") or {}
    options = select.get("option") or []
    minimum = max(0, _integer(select.get("minCount"), 0))
    maximum = min(len(options), max(minimum, _integer(select.get("maxCount"), minimum)))
    if minimum > maximum:
        return ()
    return tuple(range(minimum))


def action_space_digest(actions: Sequence[SemanticAction]) -> str:
    import hashlib

    payload = repr(tuple(sorted(action.semantic_key for action in actions)))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def has_meaningful_agency(
    actions: Sequence[SemanticAction],
    *,
    end_option_types: frozenset[int] = frozenset({14}),
) -> bool:
    non_end = [
        action
        for action in actions
        if any(option[0] not in end_option_types for option in action.semantic_key)
    ]
    return len(non_end) >= 2 or (len(non_end) == 1 and len(actions) >= 2)
