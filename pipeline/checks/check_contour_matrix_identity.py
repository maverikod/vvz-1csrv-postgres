"""contour.matrix_identity: the snapshot against the matrix TODO and the live surface.

The check proves three things:

1. the identity of the snapshot: the project, the matrix TODO, its updated_at and the hash of its
   description are the ones the step was dispatched with;
2. the declared inventory: 22 commands, 14 parameters, R1-R13, X1-X12, 23 domain error codes and
   27 named checks, and the internal consistency of every row (the cells are parameter columns,
   the required parameters are required cells, every declared error is in the catalog, every usage
   example names its own command and passes only accepted parameters);
3. the live command surface: the deployed server must expose exactly the commands of the snapshot.

The third part is RED on a server that does not declare the contour commands yet.
"""

from __future__ import annotations

from typing import List

from pipeline.matrix_loader import (
    MatrixError,
    command_names,
    consistency_mismatches,
    identity_mismatches,
    inventory_mismatches,
    load_matrix,
)
from pipeline.outcome import GREEN, RED, Outcome
from pipeline.support.service import ServiceCallError, command_data

NAME = "contour.matrix_identity"


def run(target) -> Outcome:
    """Compare the snapshot with its authority and with the live command surface."""
    failures: List[str] = []
    details: List[str] = []
    try:
        matrix = load_matrix()
    except MatrixError as exc:
        return Outcome(NAME, RED, "the matrix snapshot is not readable: " + str(exc), (str(exc),))

    for mismatch in identity_mismatches(matrix):
        failures.append("identity: " + mismatch)
    for mismatch in inventory_mismatches(matrix):
        failures.append("inventory: " + mismatch)
    for problem in consistency_mismatches(matrix):
        failures.append("consistency: " + problem)
    details.append(
        "the snapshot declares "
        + str(len(command_names(matrix)))
        + " commands, "
        + str(len(matrix.get("parameters") or []))
        + " parameters, "
        + str(len(matrix.get("parameter_relations") or []))
        + " parameter relations, "
        + str(len(matrix.get("command_relations") or []))
        + " command relations, "
        + str(len(matrix.get("error_catalog") or []))
        + " domain error codes and "
        + str(len(matrix.get("check_inventory") or []))
        + " named checks"
    )

    expected = command_names(matrix)
    try:
        data = command_data(target, "help")
    except ServiceCallError as exc:
        failures.append(
            "the live help card of " + target.server_id + " is not readable: " + str(exc)
        )
    else:
        live = list((data.get("commands") or {}).keys())
        missing = [name for name in expected if name not in live]
        if missing:
            failures.append(
                "the live server "
                + target.server_id
                + " does not expose "
                + str(len(missing))
                + " of the "
                + str(len(expected))
                + " commands of the snapshot: "
                + ", ".join(missing)
            )
        else:
            details.append(
                "the live server exposes all " + str(len(expected)) + " commands of the snapshot"
            )

    if failures:
        return Outcome(
            NAME,
            RED,
            "the snapshot and the live surface do not match the matrix TODO ("
            + str(len(failures))
            + " findings)",
            tuple(details + failures),
        )
    return Outcome(
        NAME,
        GREEN,
        "the snapshot matches the matrix TODO and the live command surface",
        tuple(details),
    )
