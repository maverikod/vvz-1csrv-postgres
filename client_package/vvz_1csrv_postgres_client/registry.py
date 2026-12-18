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

#: command -> accepted parameters, in the column order of PARAMETER_COLUMNS.
#: Filled row by row from the grid "command x parameter" of the matrix TODO
#: 3c71a756-8fbc-4f6c-9885-eb2ab152897d (updated_at
#: 2026-12-17T17:44:48.820081+00:00). A command absent from this mapping has
#: no client method. The row of backup_download_link is deliberately absent:
#: the command issues a download link of the server itself and is not part of
#: the client contour.
COMMAND_PARAMETER_GRID: Dict[str, Tuple[str, ...]] = {
    "backup_list": ("db_name", "limit", "offset"),
    "backup_create": ("db_name", "file_name"),
    "base_list": ("limit", "offset"),
    "base_create": ("db_name", "owner"),
    "base_delete": ("db_name",),
    "base_restore_from_backup": ("db_name", "file_name", "drop_existing"),
    "base_restore_from_file": ("db_name", "transfer_id", "drop_existing"),
    "archive_record_list": ("db_name", "limit", "offset"),
    "archive_record_get": ("record_id",),
    "archive_record_create": ("db_name", "file_name", "note"),
    "archive_record_update": ("db_name", "file_name", "record_id", "note"),
    "archive_record_delete": ("record_id",),
    "cron_schedule_list": ("db_name", "enabled", "limit", "offset"),
    "cron_schedule_get": ("schedule_id",),
    "cron_schedule_create": ("db_name", "cron_expression", "enabled", "note"),
    "cron_schedule_update": (
        "db_name",
        "schedule_id",
        "cron_expression",
        "enabled",
        "note",
    ),
    "cron_schedule_delete": ("schedule_id",),
    "service_start": ("target", "onec_instance"),
    "service_stop": ("target", "onec_instance"),
    "service_restart": ("target", "onec_instance"),
    "service_status": ("target", "onec_instance"),
}

ClientCall = Callable[..., Awaitable[Any]]


def _contour_method(name: str) -> Callable[[ClientCall], ClientCall]:
    """Return a decorator that marks one method as a contour method.

    The decorator records the command name and the accepted parameters of the
    method, taken from the grid of the matrix TODO
    3c71a756-8fbc-4f6c-9885-eb2ab152897d, so the registry and the method
    signature cannot drift apart.
    """

    def decorator(func: ClientCall) -> ClientCall:
        setattr(func, "contour_command", name)
        setattr(func, "contour_parameters", COMMAND_PARAMETER_GRID[name])
        return func

    return decorator


def _build_default_registry(client_class: type) -> CommandRegistry:
    """Return a registry holding the contour methods of a client class."""
    registry = CommandRegistry()
    for attribute in vars(client_class).values():
        command = getattr(attribute, "contour_command", None)
        if command is None:
            continue
        registry.register(command, command, getattr(attribute, "contour_parameters"))(
            attribute
        )
    return registry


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
