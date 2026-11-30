"""Manual native-SDK bridge smoke; not part of portable unit tests."""

from __future__ import annotations

import argparse
import json

from cg.game import battle_finish, battle_select, battle_start

from ptcg_team_framework.actions import enumerate_semantic_actions
from ptcg_team_framework.planner import PlannerLimits
from ptcg_team_framework.registry import get_adapter
from ptcg_team_framework.runtime import create_cg_agent


def first_legal(observation):
    actions = enumerate_semantic_actions(observation)
    return list(actions[0].physical_indices) if actions else []


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--deck",
        default="c385",
        choices=("c385", "mega-lopunny", "dragapult", "raging-bolt"),
    )
    args = parser.parse_args()
    deck = list(get_adapter(args.deck).deck)
    report = {}
    framework = create_cg_agent(
        args.deck,
        deck,
        report,
        limits=PlannerLimits(
            worlds=1,
            max_unique_states=200,
            max_depth=8,
            max_actions_per_node=512,
            deadline_seconds=0.5,
            ordered_contexts=frozenset({10, 34}),
        ),
    )
    observation, start = battle_start(deck, deck)
    if start.errorType:
        raise RuntimeError(f"battle_start: {start}")
    framework_callbacks = 0
    try:
        for _ in range(120):
            current = observation.get("current") or {}
            if current.get("result", -1) != -1 or not observation.get("select"):
                break
            if current.get("yourIndex") == 0:
                try:
                    action = framework(observation)
                except Exception:
                    print(
                        json.dumps(
                            {
                                "failed_deck": args.deck,
                                "current": observation.get("current"),
                                "select": observation.get("select"),
                            },
                            default=str,
                        )
                    )
                    raise
                framework_callbacks += 1
            else:
                action = first_legal(observation)
            observation = battle_select(action)
            if report.get("searched") is not False and (
                "paired_world_ids" in report or "runtime_error" in report
            ):
                break
    finally:
        battle_finish()
    print(
        json.dumps(
            {
                "framework_callbacks": framework_callbacks,
                "deck_slug": args.deck,
                "report": report,
            },
            sort_keys=True,
            default=str,
        )
    )
    if framework_callbacks <= 0:
        raise RuntimeError("framework never received a callback")
    if report.get("reason") == "planner_gateway_not_integrated":
        raise RuntimeError("cg gateway was not installed")
    if report.get("runtime_error"):
        raise RuntimeError(f"native search runtime error: {report['runtime_error']}")
    if not report.get("searches"):
        raise RuntimeError("native search produced no transition receipt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
