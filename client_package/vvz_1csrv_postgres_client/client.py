"""Client of the 1csrv-postgres contour.

The 21 explicit methods of the client contour live in this class, one per
command of the service contour. The method names equal the command names,
and the accepted parameters of each method are exactly the cells of the grid
"command x parameter" of the matrix TODO
3c71a756-8fbc-4f6c-9885-eb2ab152897d (updated_at
2026-12-17T17:44:48.820081+00:00):

    backup_list            db_name, limit, offset
    backup_create          db_name, file_name
    base_list              limit, offset
    base_create            db_name, owner
    base_delete            db_name
    base_restore_from_backup   db_name, file_name, drop_existing
    base_restore_from_file     db_name, transfer_id, drop_existing
    archive_record_list    db_name, limit, offset
    archive_record_get     record_id
    archive_record_create  db_name, file_name, note
    archive_record_update  db_name, file_name, record_id, note
    archive_record_delete  record_id
    cron_schedule_list     db_name, enabled, limit, offset
    cron_schedule_get      schedule_id
    cron_schedule_create   db_name, cron_expression, enabled, note
    cron_schedule_update   db_name, schedule_id, cron_expression, enabled, note
    cron_schedule_delete   schedule_id
    service_start          target, onec_instance
    service_stop           target, onec_instance
    service_restart        target, onec_instance
    service_status         target, onec_instance

The command backup_download_link is deliberately absent: it issues a
download link of the server itself and does not belong to the client
contour (the client never downloads by a link).

The methods do not validate their parameters. An unknown parameter or an
invalid value is refused by the server with -32602, and a local pre-check
would hide that contract. Optional parameters that the matrix declares
without a default are omitted from the request when they are not given, so
the server applies its own default and its own parameter relations.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional, Tuple

from mcp_proxy_adapter.client.jsonrpc_client import JsonRpcClient, TokenAuth
from mcp_proxy_adapter.client.proxy import ProxyClient
from mcp_proxy_adapter.transfer.client_downloader import TransferDownloader
from mcp_proxy_adapter.transfer.client_uploader import TransferUploader
from mcp_proxy_adapter.transfer.models import TransferDownloadReceipt, TransferReceipt

from .adapter import (
    build_jsonrpc_client,
    build_proxy_client,
    build_transfer_downloader,
    build_transfer_uploader,
)
from .registry import (
    CommandRegistry,
    _build_default_registry,
    _contour_method,
)
from .transfers import (
    begin_backup_download,
    dispatch_command_with_uploaded_file,
    download_backup,
    fetch_download_chunk,
    resume_backup_download,
    upload_user_file,
)


#: How deep an execute_command envelope is descended to its command result.
_ENVELOPE_DEPTH = 4


def _clean(params: Mapping[str, Any]) -> Dict[str, Any]:
    """Return the parameters without the ones that were not given."""
    return {name: value for name, value in params.items() if value is not None}


def _unwrap(envelope: Any) -> Any:
    """Return the command result of an execute_command envelope.

    The immediate transport returns the command result itself, while the
    queued transport wraps it in its job object, so the envelope is descended
    until the mapping that carries "success" is found. A successful command
    returns its data object; a failed command keeps its complete result
    object, so the caller sees the domain error code and data.
    """
    node = envelope
    for _ in range(_ENVELOPE_DEPTH):
        if not isinstance(node, Mapping):
            return node
        if "success" in node:
            if node.get("success") is True and "data" in node:
                return node["data"]
            return node
        inner = node.get("result")
        if not isinstance(inner, Mapping):
            return node
        node = inner
    return node


class PostgresClient:
    """Client of the service contour over the adapter client.

    The client owns transport, TLS, authentication and command dispatch. Its
    21 explicit contour methods are registered in the registry and callable
    directly as well as through invoke.
    """

    def __init__(
        self,
        *,
        protocol: str = "http",
        host: str = "127.0.0.1",
        port: int = 8080,
        token_header: Optional[str] = None,
        token: Optional[str] = None,
        cert: Optional[str] = None,
        key: Optional[str] = None,
        ca: Optional[str] = None,
        check_hostname: Optional[bool] = None,
        timeout: Optional[float] = None,
        auth: Optional[TokenAuth] = None,
        command_transport: Optional[str] = None,
        proxy_url: Optional[str] = None,
        registry: Optional[CommandRegistry] = None,
        **retry_options: Any,
    ) -> None:
        """Build the adapter client, the optional proxy client and the registry."""
        self._rpc = build_jsonrpc_client(
            protocol=protocol,
            host=host,
            port=port,
            token_header=token_header,
            token=token,
            cert=cert,
            key=key,
            ca=ca,
            check_hostname=check_hostname,
            timeout=timeout,
            auth=auth,
            command_transport=command_transport,
            **retry_options,
        )
        self._proxy = build_proxy_client(proxy_url) if proxy_url else None
        self._registry = (
            registry
            if registry is not None
            else _build_default_registry(PostgresClient)
        )
        self._downloader: Optional[TransferDownloader] = None
        self._uploader: Optional[TransferUploader] = None

    @property
    def rpc(self) -> JsonRpcClient:
        """Return the adapter JSON-RPC client."""
        return self._rpc

    @property
    def proxy(self) -> Optional[ProxyClient]:
        """Return the proxy registration client, when one was configured."""
        return self._proxy

    @property
    def registry(self) -> CommandRegistry:
        """Return the registry of the explicit contour methods."""
        return self._registry

    @property
    def downloader(self) -> TransferDownloader:
        """Return the transfer downloader bound to this client."""
        if self._downloader is None:
            self._downloader = build_transfer_downloader(self._rpc)
        return self._downloader

    @property
    def uploader(self) -> TransferUploader:
        """Return the transfer uploader bound to this client."""
        if self._uploader is None:
            self._uploader = build_transfer_uploader(self._rpc)
        return self._uploader

    async def call(
        self,
        command: str,
        params: Optional[Mapping[str, Any]] = None,
        **options: Any,
    ) -> Any:
        """Execute one contour command and return the adapter envelope."""
        return await self._rpc.execute_command(command, dict(params or {}), **options)

    async def raw_call(
        self,
        command: str,
        params: Mapping[str, Any],
        req_id: int = 1,
    ) -> Dict[str, Any]:
        """Send a raw parameter map and keep the complete JSON-RPC envelope."""
        return await self._rpc.raw_parameter_call(command, dict(params), req_id)

    async def invoke(self, method_name: str, **params: Any) -> Any:
        """Call one method registered in the registry."""
        return await self._registry.method(method_name).call(self, **params)

    async def begin_backup_download(self, **kwargs: Any) -> Dict[str, Any]:
        """Open a download session for a server-side backup file."""
        return await begin_backup_download(self._rpc, **kwargs)

    async def download_backup(self, **kwargs: Any) -> TransferDownloadReceipt:
        """Download a backup file into a local destination path."""
        return await download_backup(self._rpc, **kwargs)

    async def resume_backup_download(self, **kwargs: Any) -> TransferDownloadReceipt:
        """Resume an interrupted backup download."""
        return await resume_backup_download(self._rpc, **kwargs)

    async def fetch_download_chunk(
        self,
        transfer_id: str,
        offset: int,
        limit: int,
    ) -> Tuple[bytes, Dict[str, object]]:
        """Return one chunk of a download session."""
        return await fetch_download_chunk(self._rpc, transfer_id, offset, limit)

    async def upload_user_file(self, **kwargs: Any) -> TransferReceipt:
        """Upload a user file through a transfer session."""
        return await upload_user_file(self._rpc, **kwargs)

    async def dispatch_command_with_uploaded_file(self, **kwargs: Any) -> Any:
        """Upload a user file and dispatch a command with transfer_id only."""
        return await dispatch_command_with_uploaded_file(self._rpc, **kwargs)

    async def _contour_call(self, command: str, params: Mapping[str, Any]) -> Any:
        """Execute one contour command and return its result."""
        return _unwrap(await self.call(command, dict(params)))

    @_contour_method(
        "backup_list",
    )
    async def backup_list(
        self,
        *,
        db_name: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Any:
        """List the backup files of the container backup directory.

        Grid row backup_list: db_name optional, limit optional (default 100,
        1..1000), offset optional (default 0, 0..1000000).
        """
        return await self._contour_call(
            "backup_list",
            _clean({"db_name": db_name, "limit": limit, "offset": offset}),
        )

    @_contour_method(
        "backup_create",
    )
    async def backup_create(
        self,
        *,
        db_name: str,
        file_name: Optional[str] = None,
    ) -> Any:
        """Create a bzip2 dump of a database in the backup directory.

        Grid row backup_create: db_name required, file_name optional (the server
        generates the name when it is absent).
        """
        return await self._contour_call(
            "backup_create",
            _clean({"db_name": db_name, "file_name": file_name}),
        )

    @_contour_method(
        "base_list",
    )
    async def base_list(
        self,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> Any:
        """List the PostgreSQL databases of the stack server.

        Grid row base_list: limit optional (default 100), offset optional (default 0).
        """
        return await self._contour_call(
            "base_list",
            _clean({"limit": limit, "offset": offset}),
        )

    @_contour_method(
        "base_create",
    )
    async def base_create(
        self,
        *,
        db_name: str,
        owner: str = "postgres",
    ) -> Any:
        """Create an empty PostgreSQL database.

        Grid row base_create: db_name required, owner optional (default postgres).
        """
        return await self._contour_call(
            "base_create",
            _clean({"db_name": db_name, "owner": owner}),
        )

    @_contour_method(
        "base_delete",
    )
    async def base_delete(
        self,
        *,
        db_name: str,
    ) -> Any:
        """Delete a PostgreSQL database with all its data.

        Grid row base_delete: db_name required.
        """
        return await self._contour_call(
            "base_delete",
            _clean({"db_name": db_name}),
        )

    @_contour_method(
        "base_restore_from_backup",
    )
    async def base_restore_from_backup(
        self,
        *,
        db_name: str,
        file_name: str,
        drop_existing: bool = False,
    ) -> Any:
        """Restore a database from a dump of the backup directory.

        Grid row base_restore_from_backup: db_name required, file_name required,
        drop_existing optional (default false).
        """
        return await self._contour_call(
            "base_restore_from_backup",
            _clean(
                {
                    "db_name": db_name,
                    "file_name": file_name,
                    "drop_existing": drop_existing,
                }
            ),
        )

    @_contour_method(
        "base_restore_from_file",
    )
    async def base_restore_from_file(
        self,
        *,
        db_name: str,
        transfer_id: str,
        drop_existing: bool = False,
    ) -> Any:
        """Restore a database from a file uploaded through a transfer session.

        Grid row base_restore_from_file: db_name required, transfer_id required,
        drop_existing optional (default false).
        """
        return await self._contour_call(
            "base_restore_from_file",
            _clean(
                {
                    "db_name": db_name,
                    "transfer_id": transfer_id,
                    "drop_existing": drop_existing,
                }
            ),
        )

    @_contour_method(
        "archive_record_list",
    )
    async def archive_record_list(
        self,
        *,
        db_name: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Any:
        """List the archive records of the registry.

        Grid row archive_record_list: db_name optional, limit optional (default
        100, 1..1000), offset optional (default 0, 0..1000000).
        """
        return await self._contour_call(
            "archive_record_list",
            _clean({"db_name": db_name, "limit": limit, "offset": offset}),
        )

    @_contour_method(
        "archive_record_get",
    )
    async def archive_record_get(
        self,
        *,
        record_id: str,
    ) -> Any:
        """Return one archive record of the registry.

        Grid row archive_record_get: record_id required.
        """
        return await self._contour_call(
            "archive_record_get",
            _clean({"record_id": record_id}),
        )

    @_contour_method(
        "archive_record_create",
    )
    async def archive_record_create(
        self,
        *,
        db_name: str,
        file_name: str,
        note: Optional[str] = None,
    ) -> Any:
        """Create an archive record that points at an existing backup file.

        Grid row archive_record_create: db_name required, file_name required, note
        optional.
        """
        return await self._contour_call(
            "archive_record_create",
            _clean(
                {
                    "db_name": db_name,
                    "file_name": file_name,
                    "note": note,
                }
            ),
        )

    @_contour_method(
        "archive_record_update",
    )
    async def archive_record_update(
        self,
        *,
        record_id: str,
        db_name: Optional[str] = None,
        file_name: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Any:
        """Change the fields of an existing archive record.

        Grid row archive_record_update: record_id required; db_name, file_name and note
        optional and omitted when they are not given.
        """
        return await self._contour_call(
            "archive_record_update",
            _clean(
                {
                    "db_name": db_name,
                    "file_name": file_name,
                    "record_id": record_id,
                    "note": note,
                }
            ),
        )

    @_contour_method(
        "archive_record_delete",
    )
    async def archive_record_delete(
        self,
        *,
        record_id: str,
    ) -> Any:
        """Delete an archive record; its backup file stays.

        Grid row archive_record_delete: record_id required.
        """
        return await self._contour_call(
            "archive_record_delete",
            _clean({"record_id": record_id}),
        )

    @_contour_method(
        "cron_schedule_list",
    )
    async def cron_schedule_list(
        self,
        *,
        db_name: Optional[str] = None,
        enabled: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Any:
        """List the cron schedules of the registry.

        Grid row cron_schedule_list: db_name optional, enabled optional, limit
        optional (default 100, 1..1000), offset optional (default 0, 0..1000000).
        """
        return await self._contour_call(
            "cron_schedule_list",
            _clean(
                {
                    "db_name": db_name,
                    "enabled": enabled,
                    "limit": limit,
                    "offset": offset,
                }
            ),
        )

    @_contour_method(
        "cron_schedule_get",
    )
    async def cron_schedule_get(
        self,
        *,
        schedule_id: str,
    ) -> Any:
        """Return one cron schedule of the registry.

        Grid row cron_schedule_get: schedule_id required.
        """
        return await self._contour_call(
            "cron_schedule_get",
            _clean({"schedule_id": schedule_id}),
        )

    @_contour_method(
        "cron_schedule_create",
    )
    async def cron_schedule_create(
        self,
        *,
        cron_expression: str,
        db_name: Optional[str] = None,
        enabled: bool = True,
        note: Optional[str] = None,
    ) -> Any:
        """Create a cron schedule of backup jobs.

        Grid row cron_schedule_create: cron_expression required; db_name and note
        optional and omitted when they are not given; enabled optional (default true).
        """
        return await self._contour_call(
            "cron_schedule_create",
            _clean(
                {
                    "db_name": db_name,
                    "cron_expression": cron_expression,
                    "enabled": enabled,
                    "note": note,
                }
            ),
        )

    @_contour_method(
        "cron_schedule_update",
    )
    async def cron_schedule_update(
        self,
        *,
        schedule_id: str,
        db_name: Optional[str] = None,
        cron_expression: Optional[str] = None,
        enabled: Optional[bool] = None,
        note: Optional[str] = None,
    ) -> Any:
        """Change the fields of an existing cron schedule.

        Grid row cron_schedule_update: schedule_id required; db_name, cron_expression,
        enabled and note optional and omitted when they are not given.
        """
        return await self._contour_call(
            "cron_schedule_update",
            _clean(
                {
                    "db_name": db_name,
                    "schedule_id": schedule_id,
                    "cron_expression": cron_expression,
                    "enabled": enabled,
                    "note": note,
                }
            ),
        )

    @_contour_method(
        "cron_schedule_delete",
    )
    async def cron_schedule_delete(
        self,
        *,
        schedule_id: str,
    ) -> Any:
        """Delete a cron schedule of the registry.

        Grid row cron_schedule_delete: schedule_id required.
        """
        return await self._contour_call(
            "cron_schedule_delete",
            _clean({"schedule_id": schedule_id}),
        )

    @_contour_method(
        "service_start",
    )
    async def service_start(
        self,
        *,
        target: str,
        onec_instance: Optional[str] = None,
    ) -> Any:
        """Start PostgreSQL or a 1C server instance.

        Grid row service_start: target required, onec_instance optional.
        """
        return await self._contour_call(
            "service_start",
            _clean({"target": target, "onec_instance": onec_instance}),
        )

    @_contour_method(
        "service_stop",
    )
    async def service_stop(
        self,
        *,
        target: str,
        onec_instance: Optional[str] = None,
    ) -> Any:
        """Stop PostgreSQL or a 1C server instance.

        Grid row service_stop: target required, onec_instance optional.
        """
        return await self._contour_call(
            "service_stop",
            _clean({"target": target, "onec_instance": onec_instance}),
        )

    @_contour_method(
        "service_restart",
    )
    async def service_restart(
        self,
        *,
        target: str,
        onec_instance: Optional[str] = None,
    ) -> Any:
        """Restart PostgreSQL or a 1C server instance.

        Grid row service_restart: target required, onec_instance optional.
        """
        return await self._contour_call(
            "service_restart",
            _clean({"target": target, "onec_instance": onec_instance}),
        )

    @_contour_method(
        "service_status",
    )
    async def service_status(
        self,
        *,
        target: str,
        onec_instance: Optional[str] = None,
    ) -> Any:
        """Return the state of PostgreSQL or of a 1C server instance.

        Grid row service_status: target required, onec_instance optional.
        """
        return await self._contour_call(
            "service_status",
            _clean({"target": target, "onec_instance": onec_instance}),
        )

    async def close(self) -> None:
        """Close the adapter client and the proxy client."""
        await self._rpc.close()
        if self._proxy is not None:
            await self._proxy.close()
