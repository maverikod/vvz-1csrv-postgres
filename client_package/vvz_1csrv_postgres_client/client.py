"""Client of the 1csrv-postgres contour."""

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
from .registry import CommandRegistry
from .transfers import (
    begin_backup_download,
    dispatch_command_with_uploaded_file,
    download_backup,
    fetch_download_chunk,
    resume_backup_download,
    upload_user_file,
)


class PostgresClient:
    """Client of the service contour over the adapter client.

    The client owns transport, TLS, authentication and command dispatch. The
    explicit contour methods are registered in the registry and called
    through invoke.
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
        self._registry = registry if registry is not None else CommandRegistry()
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

    async def close(self) -> None:
        """Close the adapter client and the proxy client."""
        await self._rpc.close()
        if self._proxy is not None:
            await self._proxy.close()
