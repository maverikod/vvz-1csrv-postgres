"""Transfer helpers of the client contour.

Backup download (the second download command of the client): the built-in
adapter command transfer_download_begin with source_path taken from the
file_path value of backup_list, then the chunk route of the transfer session
with offset and limit query parameters, assembly into a temporary file with
the .partial suffix, SHA-256 verification of the assembled file and rename
into the destination path. Resume and the acknowledgement use the
capabilities of the adapter client.

User file upload: transfer_upload_begin session, chunk PUTs and
transfer_upload_complete. A contour command receives only transfer_id; file
bytes never travel in a command parameter.
"""

from __future__ import annotations

import os
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

from mcp_proxy_adapter.client.jsonrpc_client import JsonRpcClient
from mcp_proxy_adapter.transfer.models import TransferDownloadReceipt, TransferReceipt

from .adapter import DEFAULT_CHECKSUM_ALGORITHM, IDENTITY_COMPRESSION

DOWNLOAD_BEGIN_COMMAND = "transfer_download_begin"
UPLOAD_BEGIN_COMMAND = "transfer_upload_begin"
UPLOAD_COMPLETE_COMMAND = "transfer_upload_complete"


class TransferBeginError(RuntimeError):
    """The adapter did not open the requested transfer session."""

    def __init__(self, command: str, result: Any) -> None:
        """Keep the command name and the refused result."""
        super().__init__(command + " did not open a session: " + repr(result))
        self.command = command
        self.result = result


def command_result(envelope: Any) -> Any:
    """Return the command result of an execute_command envelope.

    The immediate transport returns the command result itself, while the
    queued transport wraps it in its job object; the envelope is descended
    until the mapping that carries "success" is found.
    """
    node = envelope
    for _ in range(4):
        if not isinstance(node, Mapping):
            return node
        if "success" in node:
            return node
        inner = node.get("result")
        if not isinstance(inner, Mapping):
            return node
        node = inner
    return node


def require_success_data(result: Any, command: str) -> Dict[str, Any]:
    """Return the data object of a successful command result."""
    if not isinstance(result, Mapping) or result.get("success") is not True:
        raise TransferBeginError(command, result)
    data = result.get("data")
    if not isinstance(data, Mapping):
        raise TransferBeginError(command, result)
    return dict(data)


async def begin_backup_download(
    client: JsonRpcClient,
    *,
    source_path: str,
    filename: Optional[str] = None,
    compression: str = IDENTITY_COMPRESSION,
    chunk_size: Optional[int] = None,
    **begin_options: Any,
) -> Dict[str, Any]:
    """Open a download session for a path readable by the server.

    begin_options may carry only the optional parameters the command
    declares: job_id, correlation_id, command, inbound_transfer_id and
    delete_source_on_ack.
    """
    params: Dict[str, Any] = {
        "source_path": source_path,
        "filename": filename or os.path.basename(source_path),
        "compression": compression,
    }
    if chunk_size is not None:
        params["chunk_size"] = chunk_size
    params.update(begin_options)
    envelope = await client.execute_command(DOWNLOAD_BEGIN_COMMAND, params)
    return require_success_data(command_result(envelope), DOWNLOAD_BEGIN_COMMAND)


async def fetch_download_chunk(
    client: JsonRpcClient,
    transfer_id: str,
    offset: int,
    limit: int,
) -> Tuple[bytes, Dict[str, object]]:
    """Return one chunk of a download session and its header metadata."""
    return await client.download_chunk(transfer_id, offset, limit)


async def download_backup(
    client: JsonRpcClient,
    *,
    file_path: str,
    destination_path: str,
    filename: Optional[str] = None,
    compression: str = IDENTITY_COMPRESSION,
    chunk_size: Optional[int] = None,
    ack: bool = False,
    on_progress: Optional[Callable[[int, int], None]] = None,
    **begin_options: Any,
) -> TransferDownloadReceipt:
    """Download the backup file file_path into destination_path.

    The adapter client writes destination_path with the .partial suffix,
    verifies the SHA-256 of the assembled file and renames it into
    destination_path. With ack=True it sends transfer_ack after the verified
    download.
    """
    data = await begin_backup_download(
        client,
        source_path=file_path,
        filename=filename,
        compression=compression,
        chunk_size=chunk_size,
        **begin_options,
    )
    transfer_id = str(data["transfer_id"])
    return await client.download_file(
        transfer_id,
        destination_path,
        chunk_size=chunk_size,
        on_progress=on_progress,
        release=ack,
    )


async def resume_backup_download(
    client: JsonRpcClient,
    *,
    transfer_id: str,
    destination_path: str,
    chunk_size: Optional[int] = None,
) -> TransferDownloadReceipt:
    """Resume an interrupted download from the size of the local partial file."""
    return await client.resume_download(
        transfer_id,
        destination_path,
        chunk_size=chunk_size,
    )


async def begin_upload(
    client: JsonRpcClient,
    *,
    filename: str,
    size_bytes: int,
    checksum_value: str,
    checksum_algorithm: str = DEFAULT_CHECKSUM_ALGORITHM,
    compression: str = IDENTITY_COMPRESSION,
    chunk_size: Optional[int] = None,
) -> Dict[str, object]:
    """Open an upload session (transfer_upload_begin)."""
    return await client.create_upload_session(
        filename,
        size_bytes,
        checksum_algorithm,
        checksum_value,
        compression,
        chunk_size,
    )


async def put_upload_chunk(
    client: JsonRpcClient,
    transfer_id: str,
    offset: int,
    chunk_bytes: bytes,
) -> Dict[str, object]:
    """PUT one chunk of an upload session."""
    return await client.upload_chunk(transfer_id, offset, chunk_bytes)


async def complete_upload(
    client: JsonRpcClient,
    transfer_id: str,
) -> Dict[str, object]:
    """Finalize an upload session (transfer_upload_complete)."""
    return await client.complete_upload_session(transfer_id)


async def upload_user_file(
    client: JsonRpcClient,
    *,
    source_path: str,
    filename: Optional[str] = None,
    compression: str = IDENTITY_COMPRESSION,
    chunk_size: Optional[int] = None,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> TransferReceipt:
    """Upload a user file: begin session, PUT chunks, complete session."""
    return await client.upload_file(
        source_path,
        filename=filename,
        compression=compression,
        chunk_size=chunk_size,
        on_progress=on_progress,
    )


async def dispatch_command_with_uploaded_file(
    client: JsonRpcClient,
    *,
    command: str,
    params: Optional[Mapping[str, Any]] = None,
    source_path: str,
    filename: Optional[str] = None,
    compression: str = IDENTITY_COMPRESSION,
    chunk_size: Optional[int] = None,
    auto_poll: bool = True,
    timeout: Optional[float] = None,
) -> Any:
    """Upload source_path and dispatch command with transfer_id only.

    The adapter's own execute_command_with_file also injects filename,
    compression and checksum_algorithm; a contour command that declares only
    transfer_id would reject them as unknown parameters, so this helper sends
    the transfer id alone.
    """
    receipt = await upload_user_file(
        client,
        source_path=source_path,
        filename=filename,
        compression=compression,
        chunk_size=chunk_size,
    )
    if receipt.completed is not True:
        raise TransferBeginError(UPLOAD_COMPLETE_COMMAND, receipt)
    call_params: Dict[str, Any] = dict(params or {})
    call_params["transfer_id"] = receipt.transfer_id
    return await client.execute_command(
        command,
        call_params,
        auto_poll=auto_poll,
        timeout=timeout,
    )
