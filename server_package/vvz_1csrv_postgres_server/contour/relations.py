"""Parameter relations of the contour that the schema cannot express.

The matrix fixes the validation order: unknown parameters, then the relations, then the
required parameters, then the types and values of every supplied parameter. The adapter
applies that order itself; this module adds the relations of the matrix that a JSON Schema
cannot state:

* R1 - `onec_instance` is incompatible with `target="postgresql"` (value violation);
* R3 - `archive_record_update` needs at least one of `db_name`, `file_name`, `note`
  (missing violation);
* R4 - `cron_schedule_update` needs at least one of `db_name`, `cron_expression`,
  `enabled`, `note` (missing violation).

The other relations of the matrix are expressed by the declared schema: R9 and R10 by
`required`, R11 by `minimum` and `maximum`, R13 by `additionalProperties: false`, and
the defaults R2, R6, R7 and R12 by the declared `default`. R5 and R8 depend on the state of
the stack and belong to the product logic of their group.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Tuple

from mcp_proxy_adapter.commands.base import ValidationError

#: R1 - the commands that manage one service of the stack.
SERVICE_COMMANDS = frozenset(
    {"service_start", "service_stop", "service_restart", "service_status"}
)
POSTGRESQL_TARGET = "postgresql"
ONEC_INSTANCE_FIELD = "onec_instance"

#: R3 and R4 - the commands that update a record and need at least one changed field.
AT_LEAST_ONE: Dict[str, Tuple[str, ...]] = {
    "archive_record_update": ("db_name", "file_name", "note"),
    "cron_schedule_update": ("db_name", "cron_expression", "enabled", "note"),
}


def validate_relations(command: str, params: Mapping[str, Any]) -> None:
    """Raise ValidationError when the supplied parameters break a relation of the command."""
    if (
        command in SERVICE_COMMANDS
        and params.get("target") == POSTGRESQL_TARGET
        and ONEC_INSTANCE_FIELD in params
    ):
        raise ValidationError(
            f"{command}: parameter {ONEC_INSTANCE_FIELD!r} is not accepted with "
            f"target={POSTGRESQL_TARGET!r}",
            data={
                "field": ONEC_INSTANCE_FIELD,
                "violation": "value",
                "expected": f"absent when target is {POSTGRESQL_TARGET!r}",
                "got": params[ONEC_INSTANCE_FIELD],
            },
        )
    fields = AT_LEAST_ONE.get(command)
    if fields and not any(name in params for name in fields):
        raise ValidationError(
            f"{command}: at least one of {', '.join(fields)} must be supplied",
            data={"missing_parameters": list(fields), "violation": "missing"},
        )
