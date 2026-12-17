"""Contour commands of the 1csrv-postgres server.

The package declares the 22 commands of the external contour with their parameter schemas,
the metadata of the standard 9.1.0 and the parameter relations of the matrix. No command
carries product logic: this is the skeleton step of the contour.
"""

from __future__ import annotations

from .base import ContourCommand
from .commands import CONTOUR_COMMANDS, register_contour_commands

__all__ = ["CONTOUR_COMMANDS", "ContourCommand", "register_contour_commands"]
