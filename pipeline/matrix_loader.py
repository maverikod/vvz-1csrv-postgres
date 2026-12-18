"""Load the pipeline matrix: the machine-readable snapshot of the matrix TODO.

`pipeline/matrix.yaml` is a JSON document, which is a valid YAML 1.2 document. The JSON form
is the house pattern of the sibling services of the fleet and keeps the project environment free
of a YAML parser dependency.

The loader validates the identity of the snapshot (project, matrix TODO, updated_at and the
description hash) and the declared inventory (22 commands, 14 parameters, R1-R13, X1-X12, 23
domain error codes and 27 named checks).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

PIPELINE_ROOT = Path(__file__).resolve().parent
MATRIX_PATH = PIPELINE_ROOT / "matrix.yaml"

EXPECTED_IDENTITY = {
    "project_id": "cc05ed61-69c1-4293-8ef8-f7e3c24a59d4",
    "matrix_todo_id": "3c71a756-8fbc-4f6c-9885-eb2ab152897d",
    "matrix_todo_updated_at": "2026-12-18T05:05:00.367994+00:00",
    "matrix_todo_description_hash": "f709a6d5e2b10b1fb462742fc62f3298cbac2527035878221353089822a81c8f",
}

EXPECTED_INVENTORY = {
    "commands": 22,
    "parameters": 14,
    "parameter_relations": 13,
    "command_relations": 12,
    "domain_errors": 23,
    "named_checks": 27,
}


class MatrixError(RuntimeError):
    """The matrix snapshot does not match its authority."""


def load_matrix(path: Path = MATRIX_PATH) -> Dict[str, Any]:
    """Read the matrix snapshot and return it as a mapping."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise MatrixError(f"cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise MatrixError(f"{path} is not a valid matrix document: {exc}") from exc
    if not isinstance(payload, dict):
        raise MatrixError(f"{path} must hold a mapping")
    return payload


def command_rows(matrix: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return the command rows of the matrix."""
    rows = matrix.get("rows")
    if not isinstance(rows, list) or not rows:
        raise MatrixError("pipeline/matrix.yaml must contain the command rows")
    return rows


def command_names(matrix: Dict[str, Any]) -> List[str]:
    """Return the command names of the matrix in the order of the rows."""
    names = [row.get("command") for row in command_rows(matrix)]
    if len(names) != len(set(names)) or not all(names):
        raise MatrixError("the matrix command rows must be unique and named")
    return list(names)


def parameter_names(matrix: Dict[str, Any]) -> List[str]:
    """Return the parameter columns of the matrix."""
    parameters = matrix.get("parameters")
    if not isinstance(parameters, list) or not parameters:
        raise MatrixError("pipeline/matrix.yaml must contain the parameter table")
    return [entry["name"] for entry in parameters]


def check_names(matrix: Dict[str, Any]) -> List[str]:
    """Return the named checks of the matrix inventory."""
    inventory = matrix.get("check_inventory")
    if not isinstance(inventory, list) or not inventory:
        raise MatrixError("pipeline/matrix.yaml must contain the check inventory")
    names = [entry["named_check"] for entry in inventory]
    if len(names) != len(set(names)):
        raise MatrixError("the matrix named checks must be unique")
    return list(names)


def identity_of(matrix: Dict[str, Any]) -> Dict[str, str]:
    """Return the identity of the authority the snapshot was taken from."""
    project = matrix.get("project") or {}
    authority = matrix.get("authority") or {}
    return {
        "project_id": str(project.get("id", "")),
        "matrix_todo_id": str(authority.get("matrix_todo_id", "")),
        "matrix_todo_updated_at": str(authority.get("matrix_todo_updated_at", "")),
        "matrix_todo_description_hash": str(authority.get("matrix_todo_description_hash", "")),
    }


def inventory_of(matrix: Dict[str, Any]) -> Dict[str, int]:
    """Return the counts of the declared inventory of the snapshot."""
    return {
        "commands": len(command_rows(matrix)),
        "parameters": len(matrix.get("parameters") or []),
        "parameter_relations": len(matrix.get("parameter_relations") or []),
        "command_relations": len(matrix.get("command_relations") or []),
        "domain_errors": len(matrix.get("error_catalog") or []),
        "named_checks": len(matrix.get("check_inventory") or []),
    }


def identity_mismatches(matrix: Dict[str, Any]) -> List[str]:
    """Return the identity fields of the snapshot that differ from the authority."""
    actual = identity_of(matrix)
    return [
        f"{name}: expected {expected!r}, snapshot holds {actual.get(name)!r}"
        for name, expected in EXPECTED_IDENTITY.items()
        if actual.get(name) != expected
    ]


def inventory_mismatches(matrix: Dict[str, Any]) -> List[str]:
    """Return the inventory counts of the snapshot that differ from the authority."""
    actual = inventory_of(matrix)
    return [
        f"{name}: expected {expected}, snapshot holds {actual.get(name)}"
        for name, expected in EXPECTED_INVENTORY.items()
        if actual.get(name) != expected
    ]


def consistency_mismatches(matrix: Dict[str, Any]) -> List[str]:
    """Return the internal inconsistencies of the snapshot."""
    problems: List[str] = []
    columns = set(parameter_names(matrix))
    catalog = {entry["code"]: entry for entry in matrix.get("error_catalog") or []}
    relations = {entry["id"] for entry in matrix.get("parameter_relations") or []}
    if relations != {f"R{index}" for index in range(1, 14)}:
        problems.append(f"the parameter relations are {sorted(relations)} instead of R1-R13")
    command_relations = {entry["id"] for entry in matrix.get("command_relations") or []}
    if command_relations != {f"X{index}" for index in range(1, 13)}:
        problems.append(f"the command relations are {sorted(command_relations)} instead of X1-X12")
    for row in command_rows(matrix):
        command = row.get("command")
        cells = row.get("parameters") or {}
        unknown = sorted(set(cells) - columns)
        if unknown:
            problems.append(f"{command}: the cells {unknown} are not parameter columns")
        required = list(row.get("required") or [])
        absent = sorted(set(required) - set(cells))
        if absent:
            problems.append(f"{command}: the required parameters {absent} have no cell")
        optional_in_required = sorted(
            name for name in required if cells[name].get("presence") != "required"
        )
        if optional_in_required:
            problems.append(f"{command}: the required parameters {optional_in_required} are not required cells")
        for error in (row.get("result_contract") or {}).get("errors") or []:
            code = error.get("code")
            if code not in catalog:
                problems.append(f"{command}: the error code {code} is not in the error catalog")
            elif catalog[code].get("name") != error.get("name"):
                problems.append(f"{command}: the error {code} is named {error.get('name')} instead of {catalog[code].get('name')}")
        examples = row.get("usage_examples") or []
        if not examples:
            problems.append(f"{command}: no usage example")
        for example in examples:
            if example.get("command") != command:
                problems.append(f"{command}: a usage example names {example.get('command')}")
            extra = sorted(set(example.get("params") or {}) - set(cells))
            if extra:
                problems.append(f"{command}: the usage example passes {extra}, which the row does not accept")
            missing = sorted(set(required) - set(example.get("params") or {}))
            if missing:
                problems.append(f"{command}: the usage example omits the required parameters {missing}")
    return problems
