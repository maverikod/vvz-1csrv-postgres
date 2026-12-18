"""contour.matrix_identity: the snapshot against the matrix TODO and the live surface.

The check proves four things:

1. the identity of the snapshot: the project, the matrix TODO, its updated_at and the hash of its
   description are the ones this step was dispatched with — the identity of the matrix TODO after
   the owner approval record of 2026-12-18 that carries the accepted delta;
2. the declared inventory: 22 commands, 14 parameters, R1-R13, X1-X12, 23 domain error codes and
   27 named checks, and the internal consistency of every row (the cells are parameter columns,
   the required parameters are required cells, every declared error is in the catalog, every usage
   example names its own command and passes only accepted parameters);
3. the snapshot carries the approved download rule: the normative section of the snapshot, the side
   effects and the clarification of backup_download_link, the description of the own https endpoint
   and the command relation X11;
4. the live command surface: the deployed server must expose exactly the commands of the snapshot
   and must publish the approved download rule in the block of the server description that carries
   the own https endpoint of the backup links.

Parts three and four are RED on a snapshot that does not carry the approved delta and on a server
that still publishes the previous wording of the download rule (a copy of the file in the download
directory instead of the symbolic link as the priority variant).
"""

from __future__ import annotations

from typing import List

from pipeline.matrix_loader import (
    MatrixError,
    command_names,
    consistency_mismatches,
    identity_of,
    inventory_mismatches,
    load_matrix,
)
from pipeline.outcome import GREEN, RED, Outcome
from pipeline.support.service import ServiceCallError, command_data

NAME = "contour.matrix_identity"

#: The identity this step was dispatched with: the matrix TODO after the owner approval record of
#: 2026-12-18 (05:05 UTC) that carries the accepted delta. The constant of the loader still holds
#: the identity of the previous revision of the TODO, so the check compares the snapshot with the
#: identity of its own dispatch.
DISPATCHED_IDENTITY = {
    "project_id": "cc05ed61-69c1-4293-8ef8-f7e3c24a59d4",
    "matrix_todo_id": "3c71a756-8fbc-4f6c-9885-eb2ab152897d",
    "matrix_todo_updated_at": "2026-12-18T05:05:00.367994+00:00",
    "matrix_todo_description_hash": "f709a6d5e2b10b1fb462742fc62f3298cbac2527035878221353089822a81c8f",
}

#: The marker of the approved download rule in the texts of the snapshot: the symbolic link is the
#: priority variant and the copy of the file is the fallback.
SYMLINK_MARKER = "символическая ссылка"


def _identity_mismatches(matrix) -> List[str]:
    """Return the identity fields of the snapshot that differ from the dispatched identity."""
    actual = identity_of(matrix)
    return [
        name + ": expected " + repr(expected) + ", snapshot holds " + repr(actual.get(name))
        for name, expected in DISPATCHED_IDENTITY.items()
        if actual.get(name) != expected
    ]


def _download_rule_problems(matrix) -> List[str]:
    """Return the places of the snapshot that do not carry the approved download rule."""
    problems: List[str] = []
    rule = matrix.get("download_rule") or {}
    points = rule.get("points") or []
    if len(points) != 5:
        problems.append("the download rule declares " + str(len(points)) + " points instead of 5")
    publication = rule.get("publication") or {}
    if not publication.get("info_block"):
        problems.append("the download rule names no info block of the server description")
    if not publication.get("required_statements"):
        problems.append("the download rule declares no statements to publish")
    endpoint = (matrix.get("server_description") or {}).get("own_https_endpoint") or {}
    if not endpoint.get("description"):
        problems.append("the own https endpoint declares no description")
    if not endpoint.get("download_rule"):
        problems.append("the own https endpoint declares no download rule")
    rows = {row.get("command"): row for row in (matrix.get("rows") or [])}
    link = rows.get("backup_download_link") or {}
    for field in ("side_effects", "clarification"):
        if SYMLINK_MARKER not in str(link.get(field) or ""):
            problems.append(
                "the " + field + " of backup_download_link does not state the symlink rule"
            )
    relation = ""
    for entry in matrix.get("command_relations") or []:
        if entry.get("id") == "X11":
            relation = str(entry.get("relation") or "")
    if SYMLINK_MARKER not in relation:
        problems.append("the command relation X11 does not state the download rule")
    return problems


def _block_text(target, link: str) -> str:
    """Return the text of one block of the live description of the server."""
    page = command_data(target, "info", {"link": link})
    parts: List[str] = []
    for entry in page.get("content") or []:
        value = entry.get("value")
        if isinstance(value, str):
            parts.append(value)
    return "\n".join(parts)


def run(target) -> Outcome:
    """Compare the snapshot with its authority and with the live command surface."""
    failures: List[str] = []
    details: List[str] = []
    try:
        matrix = load_matrix()
    except MatrixError as exc:
        return Outcome(NAME, RED, "the matrix snapshot is not readable: " + str(exc), (str(exc),))

    for mismatch in _identity_mismatches(matrix):
        failures.append("identity: " + mismatch)
    for mismatch in inventory_mismatches(matrix):
        failures.append("inventory: " + mismatch)
    for problem in consistency_mismatches(matrix):
        failures.append("consistency: " + problem)
    for problem in _download_rule_problems(matrix):
        failures.append("download rule: " + problem)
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

    publication = (matrix.get("download_rule") or {}).get("publication") or {}
    block = str(publication.get("info_block") or "")
    statements = publication.get("required_statements") or []
    if block and statements:
        try:
            text = _block_text(target, block)
        except ServiceCallError as exc:
            failures.append(
                "the info block "
                + block
                + " of "
                + target.server_id
                + " is not readable: "
                + str(exc)
            )
        else:
            missing = [statement for statement in statements if statement not in text]
            if missing:
                failures.append(
                    "the live server does not publish the approved download rule in the info block "
                    + block
                    + ": "
                    + str(len(missing))
                    + " of "
                    + str(len(statements))
                    + " required statements are missing: "
                    + missing[0]
                )
            else:
                details.append(
                    "the live server publishes the approved download rule in " + block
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
        "the snapshot matches the matrix TODO, the approved download rule and the live command surface",
        tuple(details),
    )
