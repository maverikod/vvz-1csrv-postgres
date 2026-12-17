"""Client package of the 1csrv-postgres service.

The public API is imported lazily, so the package and its __version__ stay
importable without the runtime dependency (a build environment resolves the
version through this package).
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from ._version import DISTRIBUTION_NAME, __version__

__all__ = [
    "DISTRIBUTION_NAME",
    "__version__",
    "PostgresClient",
    "CommandRegistry",
    "ClientMethod",
    "PARAMETER_COLUMNS",
    "COMMAND_PARAMETER_GRID",
    "PROTOCOLS",
    "build_jsonrpc_client",
    "build_proxy_client",
    "build_token_auth",
    "build_transfer_downloader",
    "build_transfer_uploader",
    "begin_backup_download",
    "download_backup",
    "resume_backup_download",
    "fetch_download_chunk",
    "upload_user_file",
    "dispatch_command_with_uploaded_file",
]

_LAZY_ATTRIBUTES: Dict[str, Tuple[str, str]] = {
    "PostgresClient": (".client", "PostgresClient"),
    "CommandRegistry": (".registry", "CommandRegistry"),
    "ClientMethod": (".registry", "ClientMethod"),
    "PARAMETER_COLUMNS": (".registry", "PARAMETER_COLUMNS"),
    "COMMAND_PARAMETER_GRID": (".registry", "COMMAND_PARAMETER_GRID"),
    "PROTOCOLS": (".adapter", "PROTOCOLS"),
    "build_jsonrpc_client": (".adapter", "build_jsonrpc_client"),
    "build_proxy_client": (".adapter", "build_proxy_client"),
    "build_token_auth": (".adapter", "build_token_auth"),
    "build_transfer_downloader": (".adapter", "build_transfer_downloader"),
    "build_transfer_uploader": (".adapter", "build_transfer_uploader"),
    "begin_backup_download": (".transfers", "begin_backup_download"),
    "download_backup": (".transfers", "download_backup"),
    "resume_backup_download": (".transfers", "resume_backup_download"),
    "fetch_download_chunk": (".transfers", "fetch_download_chunk"),
    "upload_user_file": (".transfers", "upload_user_file"),
    "dispatch_command_with_uploaded_file": (
        ".transfers",
        "dispatch_command_with_uploaded_file",
    ),
}


def __getattr__(name: str) -> Any:
    """Import a public attribute on first access."""
    target = _LAZY_ATTRIBUTES.get(name)
    if target is None:
        raise AttributeError("module " + __name__ + " has no attribute " + repr(name))
    from importlib import import_module

    module_name, attribute = target
    value = getattr(import_module(module_name, __name__), attribute)
    globals()[name] = value
    return value


def __dir__() -> List[str]:
    """Return the public names of the package."""
    return sorted(set(__all__) | set(globals()))
