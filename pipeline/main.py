"""The single entry point of the project pipeline: ``python -m pipeline``.

One argument runs ONE named check; ``--list`` enumerates the named checks. A run without a
check argument would run every check: it is refused, because a full run needs the explicit
permission of the user for that run and that target (laws.full_pipeline_user_permission).

With PIPELINE_ENV=dev the run takes the lease of the own DEV service before its first check and
releases it at once after its last check, in a finally.
"""

from __future__ import annotations

import argparse
import importlib
import pkgutil
import sys
from typing import Callable, Dict, List

from pipeline.endpoints import resolve_target
from pipeline.leases import LeaseScope
from pipeline.matrix_loader import MatrixError, check_names, load_matrix
from pipeline.outcome import GREEN, RED


def _discover_checks() -> Dict[str, Callable]:
    """Return the named checks of the package, keyed by their declared name."""
    import pipeline.checks

    found: Dict[str, Callable] = {}
    for module in pkgutil.iter_modules(pipeline.checks.__path__):
        if not module.name.startswith("check_"):
            continue
        imported = importlib.import_module("pipeline.checks." + module.name)
        name = getattr(imported, "NAME", None)
        run = getattr(imported, "run", None)
        if not isinstance(name, str) or not name:
            raise RuntimeError(module.name + " declares no NAME")
        if not callable(run):
            raise RuntimeError(module.name + " exposes no callable run()")
        found[name] = run
    return found


def _print_outcome(outcome) -> None:
    print(outcome.status + " " + outcome.name + ": " + outcome.summary)
    for detail in outcome.details:
        print("  - " + detail)


def main(argv: List[str] = None) -> int:
    """Run one named check of the project pipeline."""
    parser = argparse.ArgumentParser(
        prog="python -m pipeline",
        description="The named checks of the 1csrv-postgres project.",
    )
    parser.add_argument("check", nargs="?", help="the name of one named check")
    parser.add_argument(
        "--check",
        dest="check_option",
        help="the name of one named check",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="list the named checks of the matrix inventory",
    )
    arguments = parser.parse_args(argv)

    try:
        matrix = load_matrix()
        declared = check_names(matrix)
    except MatrixError as exc:
        print("the matrix snapshot is not usable: " + str(exc), file=sys.stderr)
        return 2

    if arguments.list:
        implemented = sorted(_discover_checks())
        for name in declared:
            print(name + (" [implemented]" if name in implemented else " [not implemented yet]"))
        return 0

    name = arguments.check_option or arguments.check
    if not name:
        print(
            "a run without a check argument would run every check; a full run needs the explicit "
            "permission of the user for that run and that target",
            file=sys.stderr,
        )
        print(
            "run one named check: python -m pipeline <check-name>; list the names: python -m pipeline --list",
            file=sys.stderr,
        )
        return 2

    checks = _discover_checks()
    undeclared = sorted(set(checks) - set(declared))
    if undeclared:
        print(
            "the checks of the code are not declared in the matrix inventory: " + ", ".join(undeclared),
            file=sys.stderr,
        )
        return 2
    if name not in checks:
        print(
            "unknown named check: " + name + "; the implemented checks are " + ", ".join(sorted(checks)),
            file=sys.stderr,
        )
        return 2

    target = resolve_target()
    print(
        "[target] profile "
        + target.profile
        + ", proxy "
        + target.proxy_url
        + ", server_id "
        + target.server_id
        + ", copy "
        + str(target.server_copy),
        flush=True,
    )
    with LeaseScope(target) as scope:
        outcome = checks[name](target)
        if scope.acquired:
            print("[lease] the run holds the lease " + scope.holder, flush=True)
    _print_outcome(outcome)
    return 0 if outcome.status == GREEN else 1


if __name__ == "__main__":
    raise SystemExit(main())
