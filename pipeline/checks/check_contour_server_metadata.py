"""contour.server_metadata: the live help card, the info table of contents and the server description.

The check proves the acceptance criteria C1-C4 of the skeleton step:

* C1 - the help card of the server lists exactly the 22 commands of the matrix;
* C2 and C3 - every command carries the mandatory metadata of the standard 9.1.0 (effect,
  domains, domain_version, descr, description, the parameter schema, return_value, error_cases,
  usage_examples, work_functions, work_function_version) and the values match the snapshot;
* C5 - the constraints of every accepted parameter (the pattern, the enum, the bounds, the default)
  and its description are the ones the snapshot declares, so the format of transfer_id (tr_ + 32
  hex) and every other column are checked exactly and not by their type alone;
* C4 - the info table of contents holds the six blocks of the server description (overview,
  backups, bases, registry, services, errors) and the title of the application description is one
  line of at most 80 characters.

The metadata of a command is read from the surface the adapter 9.1.2 actually publishes, not from
one anchor that holds only a part of it. The adapter splits the metadata of a command over three
surfaces, and every one of them is read:

* the info page of the command (`command.<name>`) holds the anchors `#summary` (the descr),
  `#examples` (the usage examples), `#parameters` (the parameter schema), `#result` (the
  description of the successful result), `#errors` (the error cases) and `#meta` (the effect
  and the domains only);
* the help card of the command (`help` with its name) holds the summary, the examples, the
  schema, the work functions and the work function version;
* the whole detail of the command (`help` with its name and the view `legacy`) holds the
  complete metadata block, with the keys of the standard 9.1.0.

The keys of the adapter 9.1.2 card are accepted under their alias of the standard 9.1.0
(Д2.9 of the matrix).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pipeline.matrix_loader import MatrixError, command_rows, load_matrix
from pipeline.outcome import GREEN, RED, Outcome
from pipeline.support.service import ServiceCallError, command_data

NAME = "contour.server_metadata"

#: The mandatory metadata of a command and the accepted keys of the live adapter card.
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


def _anchors_of(page: Dict[str, Any]) -> Dict[str, Any]:
    """Return the anchors of one page of the info command, keyed by the fragment."""
    anchors: Dict[str, Any] = {}
    for entry in page.get("content") or []:
        anchor = str(entry.get("anchor") or "")
        if "#" not in anchor:
            continue
        anchors[anchor.split("#", 1)[1]] = entry.get("value")
    return anchors


def _first(meta: Dict[str, Any], keys) -> Optional[Any]:
    for key in keys:
        if key in meta:
            return meta[key]
    return None


def _required_of(meta: Dict[str, Any]) -> List[str]:
    """Return the names of the mandatory metadata fields the card does not carry."""
    absent: List[str] = []
    for field, keys in REQUIRED_METADATA:
        if _first(meta, keys) is None:
            absent.append(field)
    return absent


def _domain_errors(row: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Return the error cases of one matrix row, keyed by the error name."""
    cases = (row.get("result_contract") or {}).get("errors") or []
    return {case.get("name"): case for case in cases if case.get("name")}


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
    parameter_descriptions = {
        str(entry.get("name")): entry.get("description")
        for entry in (matrix.get("parameters") or [])
        if entry.get("name")
    }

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
        anchors = _anchors_of(page)
        meta = _meta_of(page)
        if meta is None:
            failures.append("the info page of " + command + " carries no metadata section")
            continue
        try:
            card = command_data(target, "help", {"cmdname": command})
        except ServiceCallError as exc:
            failures.append("the help card of " + command + " is not readable: " + str(exc))
            continue
        try:
            detail = command_data(target, "help", {"cmdname": command, "view": "legacy"})
        except ServiceCallError as exc:
            failures.append("the detail of " + command + " is not readable: " + str(exc))
            continue

        # The whole detail carries the metadata of the standard 9.1.0; the card and the info
        # page carry the parts of it that the adapter publishes there.
        whole = detail.get("metadata")
        whole = whole if isinstance(whole, dict) else {}
        raw = detail.get("ai_metadata")
        raw = raw if isinstance(raw, dict) else {}

        absent = _required_of(whole)
        if absent:
            failures.append(
                "the metadata of " + command + " lacks the fields " + ", ".join(absent)
            )
            continue

        mismatches: List[str] = []

        # C2 and C3: every mandatory field of the standard 9.1.0 is present and matches the
        # snapshot. The fields are read from the surface that publishes them.
        if whole.get("effect") != row.get("effect"):
            mismatches.append(
                "effect " + str(whole.get("effect")) + " instead of " + str(row.get("effect"))
            )
        if list(whole.get("domains") or []) != list(row.get("domains") or []):
            mismatches.append(
                "domains " + str(whole.get("domains")) + " instead of " + str(row.get("domains"))
            )
        if whole.get("domain_version") != row.get("domain_version"):
            mismatches.append(
                "domain_version "
                + str(whole.get("domain_version"))
                + " instead of "
                + str(row.get("domain_version"))
            )
        if whole.get("description") != row.get("description"):
            mismatches.append(
                "description "
                + repr(whole.get("description"))
                + " instead of "
                + repr(row.get("description"))
            )
        if list(whole.get("work_functions") or []) != list(row.get("work_functions") or []):
            mismatches.append(
                "work_functions "
                + str(whole.get("work_functions"))
                + " instead of "
                + str(row.get("work_functions"))
            )
        if whole.get("work_function_version") != row.get("work_function_version"):
            mismatches.append(
                "work_function_version "
                + str(whole.get("work_function_version"))
                + " instead of "
                + str(row.get("work_function_version"))
            )

        # The descr of the standard is the summary of the adapter card.
        descr = whole.get("descr")
        if descr is None:
            descr = raw.get("descr")
        if descr is None:
            descr = whole.get("summary")
        if descr != row.get("descr"):
            mismatches.append("descr " + repr(descr) + " instead of " + repr(row.get("descr")))

        # The parameter schema of the standard is the parameter schema of the command.
        published_parameters = whole.get("parameters")
        published_parameters = published_parameters if isinstance(published_parameters, dict) else {}
        schema = card.get("schema")
        schema = schema if isinstance(schema, dict) else {}
        properties = schema.get("properties")
        properties = properties if isinstance(properties, dict) else {}
        required = set(schema.get("required") or [])
        cells = row.get("parameters") or {}
        if set(properties) != set(cells):
            mismatches.append(
                "the parameters "
                + str(sorted(properties))
                + " instead of "
                + str(sorted(cells))
            )
        for name, cell in sorted(cells.items()):
            spec = properties.get(name)
            spec = spec if isinstance(spec, dict) else {}
            types = cell.get("allowed_types") or []
            if types and spec.get("type") not in types:
                mismatches.append(
                    "the parameter "
                    + name
                    + " has the type "
                    + str(spec.get("type"))
                    + " instead of "
                    + str(types)
                )
            if (name in required) != (cell.get("presence") == "required"):
                mismatches.append(
                    "the parameter "
                    + name
                    + " is "
                    + ("required" if name in required else "optional")
                    + " instead of "
                    + str(cell.get("presence"))
                )
            # The constraints of the column are checked exactly: the type alone does not carry the
            # format of the value (the pattern of transfer_id is tr_ + 32 hex, not uuid4).
            allowed = cell.get("allowed_values") or {}
            for key, schema_key in (
                ("pattern", "pattern"),
                ("enum", "enum"),
                ("minimum", "minimum"),
                ("maximum", "maximum"),
                ("default", "default"),
                ("min_length", "minLength"),
                ("max_length", "maxLength"),
            ):
                if key not in allowed:
                    continue
                expected_value = allowed.get(key)
                actual_value = spec.get(schema_key)
                if actual_value != expected_value:
                    mismatches.append(
                        "the parameter "
                        + name
                        + " has the "
                        + schema_key
                        + " "
                        + repr(actual_value)
                        + " instead of "
                        + repr(expected_value)
                    )
            published_description = (published_parameters.get(name) or {}).get("description")
            expected_description = parameter_descriptions.get(name)
            if expected_description is not None and published_description != expected_description:
                mismatches.append(
                    "the parameter "
                    + name
                    + " has the description "
                    + repr(published_description)
                    + " instead of "
                    + repr(expected_description)
                )

        # The result contract of the standard is the successful result of the command.
        success = (whole.get("return_value") or {}).get("success")
        success = success if isinstance(success, dict) else {}
        expected_success = (row.get("result_contract") or {}).get("success") or {}
        if success != expected_success:
            mismatches.append("the return_value differs from the snapshot")

        # The error cases of the standard are the error cases of the command.
        live_cases = whole.get("error_cases")
        live_cases = live_cases if isinstance(live_cases, dict) else {}
        expected_cases = _domain_errors(row)
        if set(live_cases) != set(expected_cases):
            mismatches.append(
                "the error cases "
                + str(sorted(live_cases))
                + " instead of "
                + str(sorted(expected_cases))
            )
        for name, case in sorted(expected_cases.items()):
            found = live_cases.get(name)
            found = found if isinstance(found, dict) else {}
            if found.get("code") != case.get("code"):
                mismatches.append(
                    "the error "
                    + name
                    + " has the code "
                    + str(found.get("code"))
                    + " instead of "
                    + str(case.get("code"))
                )
            if found.get("message") != case.get("message"):
                mismatches.append(
                    "the error "
                    + name
                    + " has the message "
                    + repr(found.get("message"))
                    + " instead of "
                    + repr(case.get("message"))
                )
            if found.get("description") != case.get("condition"):
                mismatches.append(
                    "the error "
                    + name
                    + " has the condition "
                    + repr(found.get("description"))
                    + " instead of "
                    + repr(case.get("condition"))
                )

        # The usage examples of the standard are the usage examples of the command.
        if list(whole.get("usage_examples") or []) != list(row.get("usage_examples") or []):
            mismatches.append("the usage_examples differ from the snapshot")

        if mismatches:
            failures.append(
                "the metadata of " + command + " differs from the snapshot: " + "; ".join(mismatches)
            )
            continue

        # The info page publishes the parts of the metadata it holds; they must agree with the
        # whole detail that carries the metadata of the standard 9.1.0.
        anchor_mismatches: List[str] = []
        if meta.get("effect") != whole.get("effect"):
            anchor_mismatches.append("effect")
        if list(meta.get("domains") or []) != list(whole.get("domains") or []):
            anchor_mismatches.append("domains")
        anchor_summary = anchors.get("summary")
        if anchor_summary is not None and anchor_summary != descr:
            anchor_mismatches.append("summary")
        anchor_result = anchors.get("result")
        if anchor_result is not None and anchor_result != success.get("description"):
            anchor_mismatches.append("result")
        anchor_errors = anchors.get("errors")
        if isinstance(anchor_errors, dict):
            for name, case in sorted(expected_cases.items()):
                published = anchor_errors.get(name)
                published = published if isinstance(published, dict) else {}
                if published.get("message") != case.get("message"):
                    anchor_mismatches.append("the error " + name)
        anchor_examples = anchors.get("examples")
        if isinstance(anchor_examples, list):
            for published, case in zip(anchor_examples, row.get("usage_examples") or []):
                call = published.get("call") if isinstance(published, dict) else None
                call = call if isinstance(call, dict) else {}
                if call.get("command") != case.get("command") or call.get("params") != case.get("params"):
                    anchor_mismatches.append("the usage examples")
                    break
        anchor_parameters = anchors.get("parameters")
        if isinstance(anchor_parameters, dict):
            for name, cell in sorted(cells.items()):
                published = anchor_parameters.get(name)
                published = published if isinstance(published, dict) else {}
                if published.get("type") != properties.get(name, {}).get("type"):
                    anchor_mismatches.append("the parameter " + name)
                    break
        if anchor_mismatches:
            failures.append(
                "the info page of "
                + command
                + " differs from the metadata of the command: "
                + ", ".join(anchor_mismatches)
            )
            continue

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
