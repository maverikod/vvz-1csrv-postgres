"""Registry of the client-contour methods and the parameter-grid placeholder.

The registry binds a public method name to the contour command it executes
and to the parameters that method accepts. It deliberately does NOT validate
parameters: an unknown or invalid parameter must be rejected by the adapter
with -32602, so a local pre-check would hide the server contract the matrix
describes.

Authority for the grid is the matrix TODO 3c71a756-8fbc-4f6c-9885-eb2ab152897d;
this module only holds its place.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, Iterator, Tuple

#: Union of the parameter columns of the matrix grid "command x parameter".
PARAMETER_COLUMNS: Tuple[str, ...] = (
    "db_name",
    "file_name",
    "transfer_id",
    "record_id",
    "schedule_id",
    "cron_expression",
    "enabled",
    "note",
    "target",
    "onec_instance",
    "owner",
    "drop_existing",
    "limit",
    "offset",
)

#: command -> accepted parameters. Filled row by row from the matrix grid; a
#: command absent from this mapping has no method yet.
COMMAND_PARAMETER_GRID: Dict[str, Tuple[str, ...]] = {}

ClientCall = Callable[..., Awaitable[Any]]


@dataclass(frozen=True)
class ClientMethod:
    """One registered method of the client contour."""

    name: str
    command: str
    parameters: Tuple[str, ...]
    call: ClientCall


class CommandRegistry:
    """Registry of the explicit methods of the client contour."""

    def __init__(self) -> None:
        """Start with an empty registry."""
        self._methods: Dict[str, ClientMethod] = {}

    def register(
        self,
        name: str,
        command: str,
        parameters: Tuple[str, ...] = (),
    ) -> Callable[[ClientCall], ClientCall]:
        """Return a decorator that registers one method under name."""

        def decorator(func: ClientCall) -> ClientCall:
            if name in self._methods:
                raise ValueError("method " + repr(name) + " is already registered")
            self._methods[name] = ClientMethod(
                name=name,
                command=command,
                parameters=tuple(parameters),
                call=func,
            )
            return func

        return decorator

    def method(self, name: str) -> ClientMethod:
        """Return the registered method name."""
        try:
            return self._methods[name]
        except KeyError:
            raise LookupError("method " + repr(name) + " is not registered") from None

    def names(self) -> Tuple[str, ...]:
        """Return the registered method names in a stable order."""
        return tuple(sorted(self._methods))

    def commands(self) -> Tuple[str, ...]:
        """Return the contour commands of the registered methods."""
        return tuple(sorted({method.command for method in self._methods.values()}))

    def __contains__(self, name: object) -> bool:
        """Return whether name is registered."""
        return name in self._methods

    def __len__(self) -> int:
        """Return the number of registered methods."""
        return len(self._methods)

    def __iter__(self) -> Iterator[ClientMethod]:
        """Iterate over the registered methods in name order."""
        for name in self.names():
            yield self._methods[name]
