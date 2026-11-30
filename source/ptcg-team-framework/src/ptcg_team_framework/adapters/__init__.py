"""Built-in reference adapters."""

from .base import AttackResolution, AttackRule, StaticDeckAdapter
from .c385 import ADAPTER as C385
from .dragapult import ADAPTER as DRAGAPULT
from .mega_lopunny import ADAPTER as MEGA_LOPUNNY
from .raging_bolt import ADAPTER as RAGING_BOLT

__all__ = (
    "C385",
    "DRAGAPULT",
    "MEGA_LOPUNNY",
    "RAGING_BOLT",
    "StaticDeckAdapter",
    "AttackResolution",
    "AttackRule",
)
