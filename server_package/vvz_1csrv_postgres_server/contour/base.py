"""Base class of the contour commands: schema, metadata and relations, no product logic."""

from __future__ import annotations

import copy
from typing import Any, ClassVar, Dict, Tuple

from mcp_proxy_adapter.commands.base import Command
from mcp_proxy_adapter.commands.result import CommandResult

from .parameters import PARAMETER_SCHEMAS
from .relations import validate_relations

#: Version of the domain dictionary of the metadata (matrix D2).
DOMAIN_VERSION = 1
#: Version of the work function dictionary of the metadata (matrix D2.7).
WORK_FUNCTION_VERSION = 1


class ContourCommand(Command):
    """One command of the contour.

    A subclass declares the command name, its summary and description, its effect, its
    domains, its work functions, the parameter columns it accepts, the required ones, the
    result contract, the domain error cases and at least one usage example. The parameter
    schema is assembled from the shared parameter columns, so a column carries the same
    constraints in every command that accepts it.
    """

    name: ClassVar[str] = ""
    descr: ClassVar[str] = ""
    description: ClassVar[str] = ""
    effect: ClassVar[str] = ""
    domains: ClassVar[Tuple[str, ...]] = ()
    work_functions: ClassVar[Tuple[str, ...]] = ()
    parameters: ClassVar[Tuple[str, ...]] = ()
    required: ClassVar[Tuple[str, ...]] = ()
    return_value: ClassVar[Dict[str, Any]] = {}
    error_cases: ClassVar[Dict[str, Any]] = {}
    usage_examples: ClassVar[Tuple[Dict[str, Any], ...]] = ()

    @classmethod
    def get_schema(cls) -> Dict[str, Any]:
        """Return the executable parameter schema of the command."""
        return {
            "type": "object",
            "properties": {
                name: copy.deepcopy(PARAMETER_SCHEMAS[name]) for name in cls.parameters
            },
            "required": list(cls.required),
            "additionalProperties": False,
        }

    @classmethod
    def metadata(cls) -> Dict[str, Any]:
        """Return the metadata of the command: the derived parameters plus the standard keys."""
        data = super().metadata()
        data.update(
            {
                "effect": cls.effect,
                "domains": list(cls.domains),
                "domain_version": DOMAIN_VERSION,
                "descr": cls.descr,
                "description": cls.description,
                "return_value": copy.deepcopy(cls.return_value),
                "error_cases": copy.deepcopy(cls.error_cases),
                "usage_examples": [copy.deepcopy(example) for example in cls.usage_examples],
                "work_functions": list(cls.work_functions),
                "work_function_version": WORK_FUNCTION_VERSION,
            }
        )
        return data

    def validate_parameter_relations(self, params: Dict[str, Any]) -> None:
        """Apply the relations of the matrix that the schema cannot express."""
        validate_relations(self.name, params)

    async def execute(self, **kwargs: Any) -> CommandResult:
        """Refuse to run: the product logic of the command belongs to its group step."""
        raise NotImplementedError(
            f"{self.name} is declared without product logic: the group step implements it"
        )
