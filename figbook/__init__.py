"""figbook: know where every figure came from, and be able to draw it again."""
from __future__ import annotations

from typing import Sequence


class FigError(Exception):
    """A problem to show to the user as is, without a traceback."""


def first_few(names: Sequence[str]) -> str:
    """A list short enough for a message: "a, b, c, and 20 more"."""
    return ", ".join(names[:3]) + (f", and {len(names) - 3} more" if len(names) > 3 else "")
