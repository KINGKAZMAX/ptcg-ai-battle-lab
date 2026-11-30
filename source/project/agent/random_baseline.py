"""Dependency-free random opponent for the historical evaluation instrument.

This baseline samples legal option indices and always takes ``maxCount`` choices,
matching the old random opponent. It is not a competent pilot: win rates against
it must not be treated as evidence of competitive playing strength.
"""

from __future__ import annotations

import random


def random_agent(obs_dict: dict) -> list[int]:
    """Select ``maxCount`` distinct indices from an engine-provided legal menu.

    The match harness calls this only during selection, with the engine ensuring
    ``0 <= minCount <= maxCount <= len(option)``. Sampling uses Python's shared
    RNG so existing seeded evaluations keep the same random-sample behavior.
    """
    selection = obs_dict["select"]
    return random.sample(list(range(len(selection["option"]))), selection["maxCount"])
