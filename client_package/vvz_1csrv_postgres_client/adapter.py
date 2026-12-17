"""Thin wrappers over the client of mcp-proxy-adapter 9.1.2.

Every wrapper keeps the signature of the installed adapter client. The
package adds only the protocol check and the omission of the auth argument
when no credentials are supplied, because the adapter refuses an explicit
None there.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from mcp_proxy_adapter.client.jsonrpc_client import JsonRpcClient, TokenAuth
from mcp_proxy_adapter.client.jsonrpc_client.transport import JsonRpcTransport
from mcp_proxy_adapter.client.proxy import ProxyClient
from mcp_proxy_adapter.transfer.client_downloader import TransferDownloader
from mcp_proxy_adapter.transfer.client_uploader import TransferUploader

#: Transport protocols accepted by the adapter JSON-RPC client.
PROTOCOLS: Tuple[str, ...] = ("http", "https", "mtls")

#: Chunk size the adapter client uses for transfer sessions by default.
DEFAULT_TRANSFER_CHUNK_SIZE = 1048576

#: The only checksum algorithm the adapter transfer client supports.
DEFAULT_CHECKSUM_ALGORITHM = "sha256"

#: The wire form of a transfer session without compression.
IDENTITY_COMPRESSION = "identity"


def build_token_auth(
    login: str,
    password: str,
    *,
    ttl_seconds: Optional[int] = None,
    skew_seconds: float = 30.0,
) -> TokenAuth:
    """Return the credential holder of a dynamic-token login."""
    return TokenAuth(
        login,
        password,
        ttl_seconds=ttl_seconds,
        skew_seconds=skew_seconds,
    )


def build_jsonrpc_client(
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
    **retry_options: Any,
) -> JsonRpcClient:
    """Return an adapter JSON-RPC client for one of the PROTOCOLS.

    The mtls protocol needs an explicit ca; the adapter refuses to fall back
    to the system trust store and this wrapper never weakens that.
    """
    if protocol not in PROTOCOLS:
        raise ValueError(
            "protocol must be one of "
            + ", ".join(PROTOCOLS)
            + ", got "
            + repr(protocol)
        )
    kwargs: Dict[str, Any] = {
        "protocol": protocol,
        "host": host,
        "port": port,
        "token_header": token_header,
        "token": token,
        "cert": cert,
        "key": key,
        "ca": ca,
        "check_hostname": check_hostname,
        "timeout": timeout,
        "transport": command_transport,
    }
    if auth is not None:
        kwargs["auth"] = auth
    kwargs.update(retry_options)
    return JsonRpcClient(**kwargs)


def build_proxy_client(base_url: str) -> ProxyClient:
    """Return the registration client of the MCP Proxy at base_url."""
    return ProxyClient(base_url)


def build_transfer_downloader(
    transport: JsonRpcTransport,
    default_chunk_size: int = DEFAULT_TRANSFER_CHUNK_SIZE,
    checksum_algorithm: str = DEFAULT_CHECKSUM_ALGORITHM,
) -> TransferDownloader:
    """Return a transfer downloader bound to transport."""
    return TransferDownloader(
        transport,
        default_chunk_size=default_chunk_size,
        checksum_algorithm=checksum_algorithm,
    )


def build_transfer_uploader(
    transport: JsonRpcTransport,
    default_chunk_size: int = DEFAULT_TRANSFER_CHUNK_SIZE,
    checksum_algorithm: str = DEFAULT_CHECKSUM_ALGORITHM,
    compression: str = IDENTITY_COMPRESSION,
) -> TransferUploader:
    """Return a transfer uploader bound to transport."""
    return TransferUploader(
        transport,
        default_chunk_size=default_chunk_size,
        checksum_algorithm=checksum_algorithm,
        compression=compression,
    )
