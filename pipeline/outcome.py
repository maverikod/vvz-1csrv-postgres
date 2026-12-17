"""The result of one named check."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Tuple

GREEN = "GREEN"
RED = "RED"


@dataclass(frozen=True)
class Outcome:
    """The verdict of one named check with its evidence."""

    name: str
    status: str
    summary: str
    details: Tuple[str, ...] = field(default_factory=tuple)

    @property
    def green(self) -> bool:
        """Return whether the check passed."""
        return self.status == GREEN
