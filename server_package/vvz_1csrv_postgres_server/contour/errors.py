"""Domain error data schemas of the contour (matrix, common provisions 3).

Every domain error of a command answers with `error.data` of the common shape;
BACKUP_FAILED and RESTORE_FAILED additionally carry the exit code and the tail of the
standard error stream of the failed command. The adapter writes -32602 and -32603 itself,
so they are not repeated in the error cases of a command.
"""

from __future__ import annotations

from typing import Any, Dict

DOMAIN_ERROR_DATA_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "domain_code": {
            "type": "string",
        },
        "field": {
            "type": "string",
        },
        "value": {},
        "store": {
            "type": "string",
        },
        "when": {
            "type": "string",
        },
    },
    "required": ["domain_code", "field", "store"],
}

DOMAIN_ERROR_DATA_SCHEMA_EXTENDED: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "domain_code": {
            "type": "string",
        },
        "field": {
            "type": "string",
        },
        "value": {},
        "store": {
            "type": "string",
        },
        "when": {
            "type": "string",
        },
        "exit_code": {
            "type": "integer",
        },
        "stderr_tail": {
            "type": "string",
        },
    },
    "required": ["domain_code", "field", "store"],
}
