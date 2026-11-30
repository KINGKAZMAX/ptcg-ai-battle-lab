"""Deck-agnostic paired-world minimax dynamic programming.

The planner never interprets private zones itself. A SimulatorGateway owns an
opaque within-world state key and the BeliefModel supplies a retained paired
world population. A cutoff can rank a line diagnostically, but cannot grant a
proof or authorize a default policy divergence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Any, Mapping, Sequence

from .actions import (
    ActionPopulationLimitError,
    action_space_digest,
    enumerate_semantic_actions,
    has_meaningful_agency,
)
from .contracts import (
    BeliefModel,
    DeckAdapter,
    OptionalScorer,
    SimulatorGateway,
    TerminalSemantics,
)
from .encoder import PublicStateEncoder
from .models import (
    CandidateResult,
    CutoffKind,
    HiddenWorld,
    NodeKind,
    PlannerDecision,
    ProofStatus,
    RetainedState,
    SearchEvaluation,
    SemanticAction,
)
from .terminal import EngineTerminalSemantics, terminal_score


@dataclass(frozen=True, slots=True)
class PlannerLimits:
    worlds: int = 4
    max_unique_states: int = 20_000
    max_depth: int = 64
    max_actions_per_node: int = 4_096
    deadline_seconds: float = 30.0
    ordered_contexts: frozenset[int] = frozenset()
    allow_heuristic_divergence: bool = False

    def validate(self) -> tuple[str, ...]:
        errors: list[str] = []
        if self.worlds <= 0:
            errors.append("worlds must be positive")
        if self.max_unique_states <= 0:
            errors.append("max_unique_states must be positive")
        if self.max_depth <= 0:
            errors.append("max_depth must be positive")
        if self.max_actions_per_node <= 0:
            errors.append("max_actions_per_node must be positive")
        if self.deadline_seconds <= 0:
            errors.append("deadline_seconds must be positive")
        return tuple(errors)


@dataclass(slots=True)
class _SearchStats:
    unique_states: int = 0
    transitions: int = 0
    transposition_hits: int = 0
    terminal_nodes: int = 0
    chance_nodes: int = 0
    max_nodes: int = 0
    min_nodes: int = 0
    boundary_nodes: int = 0
    cutoffs: set[CutoffKind] = field(default_factory=set)
    scorer_errors: list[str] = field(default_factory=list)

    def receipt(self) -> dict[str, Any]:
        return {
            "unique_states": self.unique_states,
            "transitions": self.transitions,
            "transposition_hits": self.transposition_hits,
            "terminal_nodes": self.terminal_nodes,
            "chance_nodes": self.chance_nodes,
            "max_nodes": self.max_nodes,
            "min_nodes": self.min_nodes,
            "boundary_nodes": self.boundary_nodes,
            "cutoffs": sorted(item.value for item in self.cutoffs),
            "scorer_errors": tuple(self.scorer_errors),
        }


@dataclass(slots=True)
class _SearchContext:
    world: HiddenWorld
    root_actor: int
    deadline: float
    memo: dict[str, SearchEvaluation] = field(default_factory=dict)
    stats: _SearchStats = field(default_factory=_SearchStats)


def _combine_status(children: Sequence[SearchEvaluation]) -> ProofStatus:
    if children and all(child.status is ProofStatus.PROVED for child in children):
        return ProofStatus.PROVED
    if children and all(
        child.status in {ProofStatus.PROVED, ProofStatus.HEURISTIC_COMPLETE}
        and not child.cutoffs
        for child in children
    ):
        return ProofStatus.HEURISTIC_COMPLETE
    if any(child.status is ProofStatus.FAILED for child in children):
        return ProofStatus.FAILED
    if any(child.score for child in children):
        return ProofStatus.PARTIAL
    return ProofStatus.OPEN


def _merge_cutoffs(children: Sequence[SearchEvaluation]) -> tuple[CutoffKind, ...]:
    return tuple(sorted({item for child in children for item in child.cutoffs}, key=lambda x: x.value))


class FutureStatePlanner:
    """Complete semantic sibling comparison over the same paired worlds."""

    version = "future-state-planner-v1"

    def __init__(
        self,
        adapter: DeckAdapter,
        gateway: SimulatorGateway,
        belief: BeliefModel,
        *,
        terminal: TerminalSemantics | None = None,
        encoder: PublicStateEncoder | None = None,
        scorer: OptionalScorer | None = None,
        limits: PlannerLimits | None = None,
    ) -> None:
        self.adapter = adapter
        self.gateway = gateway
        self.belief = belief
        self.terminal = terminal or EngineTerminalSemantics()
        self.encoder = encoder or PublicStateEncoder()
        self.scorer = scorer
        self.limits = limits or PlannerLimits()
        errors = tuple(adapter.validate()) + self.limits.validate()
        if errors:
            raise ValueError("invalid planner configuration: " + "; ".join(errors))

    def plan(
        self,
        observation: Mapping[str, Any],
        fallback: Sequence[int],
    ) -> PlannerDecision:
        started = time.monotonic()
        public_root = self.encoder.encode(observation)
        try:
            root_actions = enumerate_semantic_actions(
                observation,
                ordered_contexts=self.limits.ordered_contexts,
                limit=self.limits.max_actions_per_node,
            )
        except ActionPopulationLimitError as exc:
            receipt = {
                "schema": "ptcg-team-planner-receipt-v1",
                "planner_version": self.version,
                "encoder_version": self.encoder.version,
                "adapter": self.adapter.slug,
                "root_hash": public_root.digest(),
                "candidate_population": [
                    self._action_receipt(row) for row in exc.partial
                ],
                "fallback": list(int(value) for value in fallback),
                "complete_action_population": False,
                "cutoffs": [CutoffKind.ACTION_SET.value],
            }
            return self._fallback_decision(
                tuple(int(value) for value in fallback),
                (),
                receipt,
                "root_action_population_exceeds_limit",
                ProofStatus.OPEN,
                started,
            )
        fallback_tuple = tuple(int(value) for value in fallback)
        fallback_action = next(
            (row for row in root_actions if row.physical_indices == fallback_tuple),
            None,
        )
        base_receipt: dict[str, Any] = {
            "schema": "ptcg-team-planner-receipt-v1",
            "planner_version": self.version,
            "encoder_version": self.encoder.version,
            "adapter": self.adapter.slug,
            "root_hash": public_root.digest(),
            "action_space_hash": action_space_digest(root_actions),
            "candidate_population": [self._action_receipt(row) for row in root_actions],
            "fallback": list(fallback_tuple),
            "paired_world_ids": [],
            "complete_action_population": True,
            "scorer_version": getattr(self.scorer, "version", None),
        }
        if not root_actions:
            return self._fallback_decision(
                fallback_tuple,
                (),
                base_receipt,
                "no_legal_actions",
                ProofStatus.FAILED,
                started,
            )
        if fallback_action is None:
            # An invalid external fallback must never be emitted. Return one
            # legal action, but retain FAILED so no release gate can certify it.
            return self._fallback_decision(
                root_actions[0].physical_indices,
                (),
                base_receipt,
                "invalid_fallback_replaced_by_legal_action",
                ProofStatus.FAILED,
                started,
            )
        if not has_meaningful_agency(root_actions):
            return self._fallback_decision(
                fallback_tuple,
                (),
                base_receipt,
                "observe_only_no_meaningful_agency",
                ProofStatus.HEURISTIC_COMPLETE,
                started,
            )
        if len(root_actions) > self.limits.max_actions_per_node:
            base_receipt["complete_action_population"] = False
            base_receipt["cutoffs"] = [CutoffKind.ACTION_SET.value]
            return self._fallback_decision(
                fallback_tuple,
                (),
                base_receipt,
                "root_action_population_exceeds_limit",
                ProofStatus.OPEN,
                started,
            )

        try:
            self.belief.observe(observation)
            worlds = tuple(
                self.belief.paired_worlds(observation, self.limits.worlds)
            )
        except Exception as exc:
            base_receipt["runtime_error"] = (
                f"belief: {type(exc).__name__}: {exc}"
            )
            base_receipt["cutoffs"] = [CutoffKind.WORLD_SET.value]
            return self._fallback_decision(
                fallback_tuple,
                (),
                base_receipt,
                "belief_world_generation_failed",
                ProofStatus.FAILED,
                started,
            )
        base_receipt["paired_world_ids"] = [world.world_id for world in worlds]
        if len(worlds) != self.limits.worlds or len({w.world_id for w in worlds}) != len(worlds):
            base_receipt["cutoffs"] = [CutoffKind.WORLD_SET.value]
            return self._fallback_decision(
                fallback_tuple,
                (),
                base_receipt,
                "incomplete_or_duplicate_paired_worlds",
                ProofStatus.OPEN,
                started,
            )

        deadline = started + self.limits.deadline_seconds
        per_candidate: dict[tuple[Any, ...], list[tuple[str, SearchEvaluation]]] = {
            action.semantic_key: [] for action in root_actions
        }
        search_receipts: list[dict[str, Any]] = []
        runtime_error: str | None = None
        for world in worlds:
            root: RetainedState | None = None
            try:
                root = self.gateway.begin(observation, world)
                retained_root = self.encoder.encode(
                    root.observation, perspective=public_root.actor
                )
                if retained_root.digest() != public_root.digest():
                    raise ValueError("retained root changed actor-public state")
                retained_actions = enumerate_semantic_actions(
                    root.observation,
                    ordered_contexts=self.limits.ordered_contexts,
                    limit=self.limits.max_actions_per_node,
                )
                by_semantic = {row.semantic_key: row for row in retained_actions}
                if set(by_semantic) != {row.semantic_key for row in root_actions}:
                    raise ValueError("paired world changed root action population")
                for action in root_actions:
                    context = _SearchContext(world, public_root.actor, deadline)
                    retained_action = by_semantic[action.semantic_key]
                    child = self.gateway.step(root.node_id, retained_action)
                    context.stats.transitions += 1
                    try:
                        evaluation = self._solve(child, context, depth=1)
                    finally:
                        self.gateway.release(child.node_id)
                    per_candidate[action.semantic_key].append((world.world_id, evaluation))
                    search_receipts.append(
                        {
                            "world_id": world.world_id,
                            "candidate": action.label,
                            **context.stats.receipt(),
                            "status": evaluation.status.value,
                            "score": list(evaluation.score),
                            "path": list(evaluation.path),
                            "terminal": (
                                {
                                    "outcome": evaluation.terminal.outcome.value,
                                    "reason": evaluation.terminal.reason,
                                    "forced": evaluation.terminal.forced,
                                    "path": list(evaluation.terminal.path),
                                    "evidence": dict(evaluation.terminal.evidence),
                                }
                                if evaluation.terminal is not None
                                else None
                            ),
                        }
                    )
                    if evaluation.cutoffs:
                        # Equal denominators matter more than additional partial
                        # data. Once one sibling/world is incomplete, stop and
                        # preserve the mature fallback.
                        raise _FailClosed("incomplete_candidate_world")
            except _FailClosed:
                break
            except Exception as exc:  # engine boundary: diagnostic, then close
                runtime_error = f"{type(exc).__name__}: {exc}"
                break
            finally:
                try:
                    self.gateway.end()
                except Exception as exc:
                    runtime_error = runtime_error or f"gateway.end: {type(exc).__name__}: {exc}"
            if runtime_error or any(
                len(rows) != worlds.index(world) + 1
                for rows in per_candidate.values()
            ):
                break

        ranked = self._aggregate_candidates(root_actions, per_candidate)
        all_complete = all(
            len(rows) == len(worlds)
            and all(not evaluation.cutoffs for _, evaluation in rows)
            for rows in per_candidate.values()
        )
        base_receipt.update(
            {
                "searches": search_receipts,
                "runtime_error": runtime_error,
                "paired_denominator_complete": all_complete,
                "ranked_candidates": [
                    {
                        "action": self._action_receipt(row.action),
                        "score": list(row.score),
                        "status": row.status.value,
                        "worst_world": row.worst_world,
                        "world_scores": [
                            [world_id, list(score)]
                            for world_id, score in row.world_scores
                        ],
                        "cutoffs": [item.value for item in row.cutoffs],
                    }
                    for row in ranked
                ],
            }
        )
        if runtime_error or not all_complete:
            base_receipt["reason"] = (
                "runtime_error" if runtime_error else "incomplete_paired_denominator"
            )
            return self._fallback_decision(
                fallback_tuple,
                ranked,
                base_receipt,
                base_receipt["reason"],
                ProofStatus.FAILED if runtime_error else ProofStatus.OPEN,
                started,
            )

        selected = self._authorized_selection(ranked, fallback_action)
        used_fallback = selected.action.semantic_key == fallback_action.semantic_key
        status = selected.status
        base_receipt.update(
            {
                "reason": "robust_authorized_divergence" if not used_fallback else "fail_closed_fallback",
                "selected": self._action_receipt(selected.action),
                "used_fallback": used_fallback,
                "elapsed_seconds": time.monotonic() - started,
                "proof_status": status.value,
            }
        )
        return PlannerDecision(
            selected=selected.action.physical_indices,
            ranked=ranked,
            status=status,
            used_fallback=used_fallback,
            receipt=base_receipt,
        )

    @staticmethod
    def emit_training_receipt(
        decision: PlannerDecision,
        *,
        candidate_hash: str,
        deck_hash: str,
        engine_hash: str,
        bundle_hash: str,
    ) -> dict[str, Any]:
        from .receipts import build_training_receipt

        return build_training_receipt(
            decision.receipt,
            candidate_hash=candidate_hash,
            deck_hash=deck_hash,
            engine_hash=engine_hash,
            bundle_hash=bundle_hash,
        )

    def _solve(
        self,
        state: RetainedState,
        context: _SearchContext,
        *,
        depth: int,
    ) -> SearchEvaluation:
        if time.monotonic() >= context.deadline:
            context.stats.cutoffs.add(CutoffKind.DEADLINE)
            return self._cutoff_leaf(state, context, CutoffKind.DEADLINE)
        certificate = self.terminal.score_terminal_or_forced(
            state.observation, context.root_actor
        )
        if certificate is not None:
            context.stats.terminal_nodes += 1
            return SearchEvaluation(
                score=terminal_score(certificate),
                status=ProofStatus.PROVED,
                terminal=certificate,
            )
        if depth >= self.limits.max_depth:
            context.stats.cutoffs.add(CutoffKind.DEPTH)
            return self._cutoff_leaf(state, context, CutoffKind.DEPTH)
        kind = self.gateway.node_kind(state, context.root_actor)
        if kind is NodeKind.BOUNDARY:
            context.stats.boundary_nodes += 1
            public = self.encoder.encode(
                state.observation, perspective=context.root_actor
            )
            return SearchEvaluation(
                self.adapter.score_nonterminal(public, context.root_actor),
                ProofStatus.HEURISTIC_COMPLETE,
            )
        opaque_key = self.gateway.state_key(state, context.root_actor)
        memo_key = f"{context.world.world_id}:{kind.value}:{opaque_key}"
        if memo_key in context.memo:
            context.stats.transposition_hits += 1
            return context.memo[memo_key]
        if context.stats.unique_states >= self.limits.max_unique_states:
            context.stats.cutoffs.add(CutoffKind.UNIQUE_STATES)
            return self._cutoff_leaf(state, context, CutoffKind.UNIQUE_STATES)
        context.stats.unique_states += 1
        if kind is NodeKind.MAX:
            context.stats.max_nodes += 1
        elif kind is NodeKind.MIN:
            context.stats.min_nodes += 1
        elif kind is NodeKind.CHANCE:
            context.stats.chance_nodes += 1
        else:
            context.stats.cutoffs.add(CutoffKind.RESPONSE_SET)
            return self._cutoff_leaf(state, context, CutoffKind.RESPONSE_SET)

        try:
            actions = enumerate_semantic_actions(
                state.observation,
                ordered_contexts=self.limits.ordered_contexts,
                limit=self.limits.max_actions_per_node,
            )
        except ActionPopulationLimitError:
            context.stats.cutoffs.add(CutoffKind.ACTION_SET)
            return self._cutoff_leaf(state, context, CutoffKind.ACTION_SET)
        if not actions:
            context.stats.cutoffs.add(CutoffKind.ACTION_SET)
            return self._cutoff_leaf(state, context, CutoffKind.ACTION_SET)

        children: list[tuple[SemanticAction, RetainedState, float]] = []
        root_public = self.encoder.encode(
            state.observation, perspective=context.root_actor
        )
        for action in actions:
            if time.monotonic() >= context.deadline:
                for _, child, _ in children:
                    self.gateway.release(child.node_id)
                context.stats.cutoffs.add(CutoffKind.DEADLINE)
                return self._cutoff_leaf(state, context, CutoffKind.DEADLINE)
            child = self.gateway.step(state.node_id, action)
            context.stats.transitions += 1
            prior = 0.0
            if self.scorer is not None:
                try:
                    post_public = self.encoder.encode(
                        child.observation, perspective=context.root_actor
                    )
                    scorer_action = self._actor_public_action(
                        action,
                        state.observation,
                        context.root_actor,
                        kind,
                    )
                    prior = float(
                        self.scorer.score(
                            self.adapter.extract_candidate_features(
                                root_public,
                                scorer_action,
                                post_public,
                                context.root_actor,
                            )
                        )
                    )
                except Exception as exc:
                    context.stats.scorer_errors.append(
                        f"{type(exc).__name__}: {exc}"
                    )
                    prior = 0.0
            children.append((action, child, prior))
        # Learned values alter expansion order only. Deterministic semantic key
        # breaks ties and every child remains in the denominator.
        children.sort(key=lambda row: (-row[2], repr(row[0].semantic_key)))
        evaluations: list[tuple[SemanticAction, SearchEvaluation]] = []
        try:
            for action, child, _ in children:
                evaluation = self._solve(child, context, depth=depth + 1)
                evaluations.append((action, evaluation))
                if evaluation.cutoffs:
                    break
        finally:
            for _, child, _ in children:
                self.gateway.release(child.node_id)
        if len(evaluations) != len(children):
            context.stats.cutoffs.add(CutoffKind.RESPONSE_SET)
            return self._cutoff_leaf(state, context, CutoffKind.RESPONSE_SET)

        minimize = kind in {NodeKind.MIN, NodeKind.CHANCE}
        chosen_action, chosen = (min if minimize else max)(
            evaluations,
            key=lambda row: (row[1].score, tuple(-ord(c) for c in row[0].label)),
        )
        all_evaluations = [row[1] for row in evaluations]
        result = SearchEvaluation(
            score=chosen.score,
            status=_combine_status(all_evaluations),
            path=(
                self._actor_public_action(
                    chosen_action,
                    state.observation,
                    context.root_actor,
                    kind,
                ).label,
            )
            + chosen.path,
            cutoffs=_merge_cutoffs(all_evaluations),
            terminal=chosen.terminal,
        )
        context.memo[memo_key] = result
        return result

    @staticmethod
    def _actor_public_action(
        action: SemanticAction,
        observation: Mapping[str, Any],
        root_actor: int,
        kind: NodeKind,
    ) -> SemanticAction:
        controller = (observation.get("current") or {}).get("yourIndex")
        if controller == root_actor and kind is NodeKind.MAX:
            return action
        option_types = tuple(
            int(part[0])
            for part in action.semantic_key
            if isinstance(part, tuple)
            and part
            and isinstance(part[0], int)
        )
        node = "chance" if kind is NodeKind.CHANCE else "opponent"
        label = f"{node}:types={option_types}:count={len(action.physical_indices)}"
        return SemanticAction(
            physical_indices=tuple(-1 for _ in action.physical_indices),
            semantic_key=tuple((value,) for value in option_types),
            label=label,
        )

    def _cutoff_leaf(
        self,
        state: RetainedState,
        context: _SearchContext,
        cutoff: CutoffKind,
    ) -> SearchEvaluation:
        public = self.encoder.encode(
            state.observation, perspective=context.root_actor
        )
        return SearchEvaluation(
            self.adapter.score_nonterminal(public, context.root_actor),
            ProofStatus.OPEN,
            cutoffs=(cutoff,),
        )

    def _aggregate_candidates(
        self,
        actions: Sequence[SemanticAction],
        rows: Mapping[tuple[Any, ...], Sequence[tuple[str, SearchEvaluation]]],
    ) -> tuple[CandidateResult, ...]:
        candidates: list[CandidateResult] = []
        for action in actions:
            world_rows = tuple(rows[action.semantic_key])
            if not world_rows:
                candidates.append(
                    CandidateResult(
                        action,
                        (-1,) + (0,) * 9,
                        ProofStatus.OPEN,
                        None,
                        cutoffs=(CutoffKind.WORLD_SET,),
                    )
                )
                continue
            worst_world, worst = min(world_rows, key=lambda row: row[1].score)
            evaluations = [evaluation for _, evaluation in world_rows]
            candidates.append(
                CandidateResult(
                    action=action,
                    score=worst.score,
                    status=_combine_status(evaluations),
                    worst_world=worst_world,
                    path=worst.path,
                    world_scores=tuple(
                        (world_id, evaluation.score)
                        for world_id, evaluation in world_rows
                    ),
                    cutoffs=_merge_cutoffs(evaluations),
                )
            )
        return tuple(
            sorted(
                candidates,
                key=lambda row: (
                    row.score,
                    tuple(sum(score[i] for _, score in row.world_scores) for i in range(len(row.score)))
                    if row.world_scores else (),
                    repr(row.action.semantic_key),
                ),
                reverse=True,
            )
        )

    def _authorized_selection(
        self,
        ranked: Sequence[CandidateResult],
        fallback: SemanticAction,
    ) -> CandidateResult:
        fallback_result = next(row for row in ranked if row.action.semantic_key == fallback.semantic_key)
        proved_wins = [
            row
            for row in ranked
            if row.status is ProofStatus.PROVED and row.score[0] == 3
        ]
        if proved_wins:
            return proved_wins[0]
        for row in ranked:
            status_authorized = (
                row.status is ProofStatus.PROVED
                and fallback_result.status is ProofStatus.PROVED
            ) or (
                self.limits.allow_heuristic_divergence
                and row.status is ProofStatus.HEURISTIC_COMPLETE
                and fallback_result.status is ProofStatus.HEURISTIC_COMPLETE
            )
            if not status_authorized or row.cutoffs or fallback_result.cutoffs:
                continue
            paired = dict(row.world_scores)
            baseline = dict(fallback_result.world_scores)
            if paired.keys() != baseline.keys():
                continue
            if all(paired[key] >= baseline[key] for key in paired) and any(
                paired[key] > baseline[key] for key in paired
            ):
                return row
        return fallback_result

    @staticmethod
    def _action_receipt(action: SemanticAction) -> dict[str, Any]:
        return {
            "physical_indices": list(action.physical_indices),
            "semantic_key": repr(action.semantic_key),
            "label": action.label,
        }

    def _fallback_decision(
        self,
        selected: tuple[int, ...],
        ranked: Sequence[CandidateResult],
        receipt: dict[str, Any],
        reason: str,
        status: ProofStatus,
        started: float,
    ) -> PlannerDecision:
        receipt.update(
            {
                "reason": reason,
                "used_fallback": True,
                "proof_status": status.value,
                "elapsed_seconds": time.monotonic() - started,
            }
        )
        return PlannerDecision(selected, tuple(ranked), status, True, receipt)


class _FailClosed(RuntimeError):
    pass
