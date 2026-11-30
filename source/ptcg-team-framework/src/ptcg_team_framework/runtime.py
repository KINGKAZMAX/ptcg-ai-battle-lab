"""SDK-neutral runtime composition and safe starter fallback."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import math
import time
from typing import Any, Callable, Mapping, MutableMapping, Sequence

from .actions import (
    ActionPopulationLimitError,
    enumerate_semantic_actions,
    first_legal_physical_action,
    has_meaningful_agency,
)
from .belief import ArchetypeProfile, FixedCountBeliefModel
from .contracts import SimulatorGateway
from .ledger import PublicLedger
from .planner import FutureStatePlanner, PlannerLimits
from .registry import get_adapter, list_adapters


GatewayFactory = Callable[[], SimulatorGateway]
FallbackPolicy = Callable[[Mapping[str, Any], Sequence[Any]], Sequence[int]]
OBSERVE_ONLY_CONTEXTS = frozenset({1, 2, 41, 42, 46})


def conservative_fallback(
    observation: Mapping[str, Any],
    actions: Sequence[Any],
) -> Sequence[int]:
    """Legal deterministic starter policy, deliberately without deck hacks."""

    del observation
    if not actions:
        return ()
    # Prefer an atomic option over a multi-selection and keep stable physical
    # order. This is a scaffold fallback, not a claim of ladder strength.
    chosen = min(
        actions,
        key=lambda row: (len(row.physical_indices), row.physical_indices),
    )
    return chosen.physical_indices


@dataclass(slots=True)
class FrameworkAgent:
    deck_slug: str
    report: MutableMapping[str, Any]
    fallback_policy: FallbackPolicy = conservative_fallback
    gateway_factory: GatewayFactory | None = None
    limits: PlannerLimits | None = None
    adapter: Any = field(init=False)
    belief: FixedCountBeliefModel = field(init=False)
    ledger: PublicLedger = field(init=False)
    planner: FutureStatePlanner | None = field(init=False, default=None)
    planning_spent_seconds: float = field(init=False, default=0.0)
    planning_cap_seconds: float = field(init=False, default=540.0)
    clock_reserve_seconds: float = field(init=False, default=45.0)

    def __post_init__(self) -> None:
        self.adapter = get_adapter(self.deck_slug)
        profiles = tuple(
            ArchetypeProfile(
                row.slug,
                row.deck,
                frozenset().union(*row.archetype_signatures.values())
                if row.archetype_signatures
                else row.roles.get("pokemon", frozenset()),
            )
            for row in list_adapters()
        )
        self.belief = FixedCountBeliefModel(
            profiles,
            own_deck=self.adapter.deck,
            unlimited_cards=self.adapter.roles.get("basic_energy", frozenset()),
        )
        self.ledger = PublicLedger()
        self.planner: FutureStatePlanner | None = None
        if self.gateway_factory is not None:
            self.planner = FutureStatePlanner(
                self.adapter,
                self.gateway_factory(),
                self.belief,
                limits=self.limits,
            )

    def reset(self) -> None:
        self.belief.reset()
        self.ledger.reset()
        self.planning_spent_seconds = 0.0
        self.report.clear()
        self.report.update({"reason": "reset", "deck_slug": self.deck_slug})

    def __call__(self, observation: Mapping[str, Any]) -> list[int]:
        if not observation or not observation.get("current"):
            self.reset()
            return list(self.adapter.deck)
        current_turn = (observation.get("current") or {}).get("turn")
        if (
            isinstance(current_turn, int)
            and self.ledger.last_turn >= 0
            and current_turn < self.ledger.last_turn
        ):
            self.belief.reset()
            self.ledger.reset()
            self.planning_spent_seconds = 0.0
        action_limit = (
            self.planner.limits.max_actions_per_node
            if self.planner is not None
            else 4_096
        )
        try:
            actions = enumerate_semantic_actions(
                observation,
                ordered_contexts=(
                    self.planner.limits.ordered_contexts
                    if self.planner is not None
                    else frozenset({10, 34})
                ),
                limit=action_limit,
            )
        except ActionPopulationLimitError:
            fallback = first_legal_physical_action(observation)
            self.report.clear()
            self.report.update(
                {
                    "reason": "runtime_action_population_exceeds_limit",
                    "deck_slug": self.deck_slug,
                    "searched": False,
                    "fail_closed": True,
                }
            )
            return list(fallback)
        fallback = tuple(self.fallback_policy(observation, actions))
        self.belief.observe(observation)
        belief_snapshot = self.belief.snapshot()
        ledger = self.ledger.observe(observation, belief_snapshot)
        if not actions:
            self.report.clear()
            self.report.update(
                {
                    "reason": "no_legal_actions",
                    "deck_slug": self.deck_slug,
                    "root_hash": ledger.root_hash,
                    "fail_closed": True,
                }
            )
            return []
        if not has_meaningful_agency(actions):
            self.report.clear()
            self.report.update(
                {
                    "reason": "observe_only_no_meaningful_agency",
                    "deck_slug": self.deck_slug,
                    "root_hash": ledger.root_hash,
                    "searched": False,
                }
            )
            return list(fallback)
        context = (observation.get("select") or {}).get("context")
        if context in OBSERVE_ONLY_CONTEXTS:
            self.report.clear()
            self.report.update(
                {
                    "reason": "setup_or_random_context_observe_only",
                    "deck_slug": self.deck_slug,
                    "root_hash": ledger.root_hash,
                    "searched": False,
                }
            )
            return list(fallback)
        if self.planner is None:
            self.report.clear()
            self.report.update(
                {
                    "reason": "planner_gateway_not_integrated",
                    "deck_slug": self.deck_slug,
                    "root_hash": ledger.root_hash,
                    "searched": False,
                    "fail_closed": True,
                }
            )
            return list(fallback)
        allocation = min(
            self.planner.limits.deadline_seconds,
            max(0.0, self.planning_cap_seconds - self.planning_spent_seconds),
        )
        raw_remaining = observation.get("remainingOverageTime")
        if isinstance(raw_remaining, (int, float)) and math.isfinite(raw_remaining):
            allocation = min(
                allocation,
                max(0.0, float(raw_remaining) - self.clock_reserve_seconds),
            )
        if allocation <= 0:
            self.report.clear()
            self.report.update(
                {
                    "reason": "clock_reserve_fallback",
                    "deck_slug": self.deck_slug,
                    "root_hash": ledger.root_hash,
                    "searched": False,
                    "planning_spent_seconds": self.planning_spent_seconds,
                    "fail_closed": True,
                }
            )
            return list(fallback)
        original_limits = self.planner.limits
        self.planner.limits = replace(original_limits, deadline_seconds=allocation)
        started = time.monotonic()
        try:
            decision = self.planner.plan(observation, fallback)
        finally:
            self.planner.limits = original_limits
            self.planning_spent_seconds += time.monotonic() - started
        self.report.clear()
        self.report.update(decision.receipt)
        self.report.update(
            {
                "searched": True,
                "allocated_seconds": allocation,
                "planning_spent_seconds": self.planning_spent_seconds,
            }
        )
        return list(decision.selected)


def create_agent(
    deck_slug: str,
    deck: Sequence[int],
    report: MutableMapping[str, Any],
    *,
    gateway_factory: GatewayFactory | None = None,
    fallback_policy: FallbackPolicy = conservative_fallback,
    limits: PlannerLimits | None = None,
) -> FrameworkAgent:
    adapter = get_adapter(deck_slug)
    if tuple(deck) != adapter.deck:
        raise ValueError("thin-shell DECK differs from selected adapter")
    return FrameworkAgent(
        deck_slug,
        report,
        fallback_policy=fallback_policy,
        gateway_factory=gateway_factory,
        limits=limits,
    )


def create_cg_agent(
    deck_slug: str,
    deck: Sequence[int],
    report: MutableMapping[str, Any],
    *,
    limits: PlannerLimits | None = None,
    fallback_policy: FallbackPolicy = conservative_fallback,
) -> FrameworkAgent:
    from .cg_gateway import CGSearchGateway

    active_limits = limits or PlannerLimits(
        worlds=4,
        max_unique_states=20_000,
        max_depth=64,
        max_actions_per_node=4_096,
        deadline_seconds=30.0,
        ordered_contexts=frozenset({10, 34}),
    )
    return create_agent(
        deck_slug,
        deck,
        report,
        gateway_factory=lambda: CGSearchGateway(horizon_turns=2),
        fallback_policy=fallback_policy,
        limits=active_limits,
    )
