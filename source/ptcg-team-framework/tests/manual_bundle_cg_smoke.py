"""Execute the exact tar's selected callable against its bundled SDK."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    bundle = args.bundle.resolve()
    with tempfile.TemporaryDirectory(prefix="ptcg-team-exact-runtime-") as raw:
        root = Path(raw)
        with tarfile.open(bundle, "r:gz") as archive:
            archive.extractall(root, filter="data")
        source = (root / "main.py").read_text(encoding="utf-8")
        previous_cwd = Path.cwd()
        sys.path.insert(0, str(root))
        os.chdir(root)
        namespace: dict[str, object] = {}
        try:
            exec(compile(source, "main.py", "exec"), namespace)
            callables = [value for value in namespace.values() if callable(value)]
            agent = namespace.get("agent")
            if not callables or callables[-1] is not agent:
                raise RuntimeError("exact tar's last callable is not agent")
            from cg.game import battle_finish, battle_select, battle_start
            from ptcg_team_framework.actions import enumerate_semantic_actions

            deck = list(namespace["DECK"])
            observation, start = battle_start(deck, deck)
            if start.errorType:
                raise RuntimeError(f"battle_start: {start}")
            callbacks = 0
            try:
                for _ in range(120):
                    current = observation.get("current") or {}
                    if current.get("result", -1) != -1 or not observation.get("select"):
                        break
                    actions = enumerate_semantic_actions(observation)
                    fallback = list(actions[0].physical_indices) if actions else []
                    if current.get("yourIndex") == 0:
                        action = agent(observation)
                        callbacks += 1
                    else:
                        action = fallback
                    observation = battle_select(action)
                    report = namespace["LAST_RUNTIME_REPORT"]
                    if report.get("searched") and report.get("searches"):
                        break
            finally:
                battle_finish()
            report = namespace["LAST_RUNTIME_REPORT"]
            payload = {
                "bundle": str(bundle),
                "callbacks": callbacks,
                "framework_id": namespace["FRAMEWORK_ID"],
                "last_callable_is_agent": True,
                "report": report,
            }
            print(json.dumps(payload, sort_keys=True, default=str))
            if callbacks <= 0:
                raise RuntimeError("exact-tar agent never received a callback")
            if not report.get("searched") or not report.get("searches"):
                raise RuntimeError("exact-tar agent did not enter retained search")
            if report.get("runtime_error"):
                raise RuntimeError(
                    f"exact-tar retained search failed: {report['runtime_error']}"
                )
        finally:
            os.chdir(previous_cwd)
            sys.path.pop(0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
