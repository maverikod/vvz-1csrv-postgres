"""The transport to the command surface of the target service.

The command surface of the service is reached through the one production MCP Proxy: the proxy
fronts the registered server by its registration id and the copy number, and it performs the mTLS
call to the server itself. The adapter JSON-RPC port of the DEV installation is published inside
the container network only, so the proxy is the route a pipeline run outside the stack has.

The proxy answers with the adapter envelope of the command:

    {"success": true, "result": {"success": true, "data": {...}}}
    {"success": true, "result": {"success": false, "error": {"code": ..., "message": ..., "data": {...}}}}

A refusal of the proxy itself (an unknown command, an unreachable server) is raised as
ServiceCallError with the exact error the proxy returned.
"""

from __future__ import annotations

import ssl
from typing import Any, Dict, Mapping, Optional

import httpx

COMMAND_PATH = "/cmd"


class ServiceCallError(RuntimeError):
    """The proxy refused the call or could not reach the server."""


def _ssl_context(target) -> ssl.SSLContext:
    context = ssl.create_default_context(cafile=target.tls_ca)
    context.load_cert_chain(target.tls_cert, target.tls_key)
    return context


def call_command(
    target,
    command: str,
    params: Optional[Mapping[str, Any]] = None,
    *,
    timeout: float = 60.0,
) -> Dict[str, Any]:
    """Execute one command of the target service and return the adapter envelope."""
    payload = {
        "server_id": target.server_id,
        "copy_number": target.server_copy,
        "command": command,
        "params": dict(params or {}),
    }
    url = target.proxy_url.rstrip("/") + COMMAND_PATH
    with httpx.Client(verify=_ssl_context(target), timeout=timeout) as client:
        response = client.post(url, json=payload)
    if response.status_code != 200:
        raise ServiceCallError(
            "the proxy refused "
            + command
            + " with HTTP "
            + str(response.status_code)
            + ": "
            + response.text.strip()
        )
    body = response.json()
    if not isinstance(body, dict) or not body.get("success"):
        raise ServiceCallError("the proxy refused " + command + ": " + str(body))
    result = body.get("result")
    if not isinstance(result, dict):
        raise ServiceCallError("the proxy returned no envelope for " + command + ": " + str(body))
    return result


def command_data(target, command: str, params: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Execute one command and return its data object of a successful envelope."""
    envelope = call_command(target, command, params)
    if not envelope.get("success"):
        raise ServiceCallError(
            "the command " + command + " failed: " + str(envelope.get("error"))
        )
    data = envelope.get("data")
    return data if isinstance(data, dict) else {}
