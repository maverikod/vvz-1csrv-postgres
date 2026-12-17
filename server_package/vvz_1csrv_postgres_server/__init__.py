"""Server process of the 1csrv-postgres service.

The package holds the embedded server process only: the adapter application
started through `create_and_run_server` and the own HTTPS endpoint that
serves backup download links. No contour command is declared here.
"""

from __future__ import annotations

from ._version import DISTRIBUTION_NAME, __version__

__all__ = ["DISTRIBUTION_NAME", "__version__"]
