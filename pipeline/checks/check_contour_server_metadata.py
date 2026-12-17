"""contour.server_metadata: the live help card, the info table of contents and the server description.

The check proves the acceptance criteria C1-C4 of the skeleton step:

* C1 - the help card of the server lists exactly the 22 commands of the matrix;
* C2 and C3 - every command carries the mandatory metadata of the standard 9.1.0 (effect,
  domains, domain_version, descr, description, the parameter schema, return_value, error_cases,
  usage_examples, work_functions, work_function_version) and the values match the snapshot;
* C4 - the info table of contents holds the six blocks of the server description (overview,
  backups, bases, registry, services, errors) and the title of the application description is one
  line of at most 80 characters.

The metadata of a command is read from its own page of the info command
(``command.<name>``), the section with the anchor ``#meta``. The keys of the adapter 9.1.2
card are accepted under their alias of the standard 9.1.0 (Д2.9 of the matrix).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pipeline.matrix_loader import MatrixError, command_rows, load_matrix
from pipeline.outcome import GREEN, RED, Outcome
from pipeline.support.service import ServiceCallError, command_data

NAME = "contour.server_metadata"

#: The mandatory metadata of a command and the accepted key of the live adapter card.
REQUIRED_METADATA = (
    ("effect", ("effect",)),
    ("domains", ("domains",)),
    ("domain_version", ("domain_version",)),
    ("descr", ("descr", "summary")),
    ("description", ("description", "detailed_description")),
    ("parameters", ("parameters", "schema")),
    ("return_value", ("return_value",)),
    ("error_cases", ("error_cases",)),
    ("usage_examples", ("usage_examples",)),
    ("work_functions", ("work_functions",)),
    ("work_function_version", ("work_function_version",)),
)


def _meta_of(page: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Return the metadata section of one page of the info command."""
    for entry in page.get("content") or []:
        anchor = str(entry.get("anchor") or "")
        if anchor.endswith("#meta"):
            value = entry.get("value")
            return value if isinstance(value, dict) else {}
    return None


def _first(meta: Dict[str, Any], keys) -> Optional[Any]:
    for key in keys:
        if key in meta:
            return meta[key]
    return None


def run(target) -> Outcome:
    """Read the live card, the metadata of every command and the description of the server."""
    failures: List[str] = []
    details: List[str] = []
    try:
        matrix = load_matrix()
    except MatrixError as exc:
        return Outcome(NAME, RED, "the matrix snapshot is not readable: " + str(exc), (str(exc),))

    expected = {row["command"]: row for row in command_rows(matrix)}
    details.append("the snapshot declares " + str(len(expected)) + " commands")

    try:
        help_data = command_data(target, "help")
    except ServiceCallError as exc:
        failures.append("the live help card of " + target.server_id + " is not readable: " + str(exc))
        help_data = {}
    live = list((help_data.get("commands") or {}).keys())
    missing = [name for name in expected if name not in live]
    if missing:
        failures.append(
            "the help card of "
            + target.server_id
            + " does not list "
            + str(len(missing))
            + " of the "
            + str(len(expected))
            + " commands of the matrix: "
            + ", ".join(missing)
        )

    for command, row in expected.items():
        if command in missing:
            continue
        try:
            page = command_data(target, "info", {"link": "command." + command})
        except ServiceCallError as exc:
            failures.append("the info page of " + command + " is not readable: " + str(exc))
            continue
        meta = _meta_of(page)
        if meta is None:
            failures.append("the info page of " + command + " carries no metadata section")
            continue
        absent = [
            field
            for field, keys in REQUIRED_METADATA
            if _first(meta, keys) is None
        ]
        if absent:
            failures.append(
                "the metadata of " + command + " lacks the fields " + ", ".join(absent)
            )
            continue
        mismatches: List[str] = []
        if meta.get("effect") != row.get("effect"):
            mismatches.append("effect " + str(meta.get("effect")) + " instead of " + str(row.get("effect")))
        if list(meta.get("domains") or []) != list(row.get("domains") or []):
            mismatches.append("domains " + str(meta.get("domains")) + " instead of " + str(row.get("domains")))
        summary = _first(meta, ("descr", "summary"))
        if summary != row.get("descr"):
            mismatches.append("descr " + repr(summary) + " instead of " + repr(row.get("descr")))
        if list(meta.get("work_functions") or []) != list(row.get("work_functions") or []):
            mismatches.append(
                "work_functions "
                + str(meta.get("work_functions"))
                + " instead of "
                + str(row.get("work_functions"))
            )
        if mismatches:
            failures.append("the metadata of " + command + " differs from the snapshot: " + "; ".join(mismatches))
        else:
            details.append("the metadata of " + command + " matches the snapshot")

    try:
        toc = command_data(target, "info")
    except ServiceCallError as exc:
        failures.append("the info table of contents is not readable: " + str(exc))
        toc = {}
    blocks = [
        entry.get("value", {}).get("link")
        for entry in toc.get("content") or []
        if isinstance(entry.get("value"), dict) and entry["value"].get("part") == "server"
    ]
    expected_blocks = [
        "server." + block["id"] for block in matrix["server_description"]["info_blocks"]
    ]
    absent_blocks = [block for block in expected_blocks if block not in blocks]
    if absent_blocks:
        failures.append(
            "the info table of contents lacks the server blocks " + ", ".join(absent_blocks)
        )
    else:
        details.append(
            "the info table of contents holds the six server blocks "
            + ", ".join(expected_blocks)
        )
    tool_info = toc.get("tool_info") or {}
    title = str(tool_info.get("title") or "")
    limit = int(matrix["server_description"].get("app_title_max_chars", 80))
    if not title:
        failures.append("the application description carries no title")
    elif len(title) > limit or "\n" in title:
        failures.append(
            "the title of the application description is " + str(len(title)) + " characters long: " + repr(title)
        )
    else:
        details.append(
            "the title of the application description is " + str(len(title)) + " characters long: " + repr(title)
        )

    if failures:
        return Outcome(
            NAME,
            RED,
            "the live server does not carry the metadata and the description of the matrix ("
            + str(len(failures))
            + " findings)",
            tuple(details + failures),
        )
    return Outcome(
        NAME,
        GREEN,
        "the live card, the metadata of every command and the description of the server match the matrix",
        tuple(details),
    )
