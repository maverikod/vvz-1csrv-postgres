"""The named checks of the project pipeline.

Every module of this package named ``check_*`` exposes:

* ``NAME`` - the name of the check, exactly as the matrix inventory declares it;
* ``run(target)`` - the callable that executes the check and returns an
  ``pipeline.outcome.Outcome``.

The runner discovers the modules automatically and refuses to start when a check of the code is
not declared in the matrix inventory.
"""

from __future__ import annotations
