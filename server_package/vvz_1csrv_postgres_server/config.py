"""Render the runtime adapter configuration from the shipped template.

The shipped template keeps the registration and heartbeat URLs of the matrix,
so no URL is hardcoded in the code. Placeholders are resolved from the process
environment and a fixed set of environment overrides is applied before the
runtime file is written; an unresolved placeholder stops the process.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple

_PLACEHOLDER_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

_INT_PATHS: Tuple[str, ...] = ("server.port", "registration.heartbeat.interval")

_OVERRIDES: Tuple[Tuple[str, str], ...] = (
    ("VVZ_ADAPTER_HOST", "server.host"),
    ("VVZ_ADAPTER_PORT", "server.port"),
    ("VVZ_ADAPTER_SERVERNAME", "server.servername"),
    ("VVZ_ADAPTER_ADVERTISED_HOST", "server.advertised_host"),
    ("VVZ_SERVER_CERT", "server.ssl.cert"),
    ("VVZ_SERVER_KEY", "server.ssl.key"),
    ("VVZ_SERVER_CA", "server.ssl.ca"),
    ("VVZ_CLIENT_CERT", "registration.ssl.cert"),
    ("VVZ_CLIENT_KEY", "registration.ssl.key"),
    ("VVZ_PROXY_REGISTER_URL", "registration.register_url"),
    ("VVZ_PROXY_UNREGISTER_URL", "registration.unregister_url"),
    ("VVZ_PROXY_HEARTBEAT_URL", "registration.heartbeat.url"),
    ("VVZ_PROXY_HEARTBEAT_INTERVAL", "registration.heartbeat.interval"),
    ("VVZ_REGISTRATION_SERVER_ID", "registration.server_id"),
    ("VVZ_REGISTRATION_SERVER_NAME", "registration.server_name"),
    ("VVZ_REGISTRATION_INSTANCE_UUID", "registration.instance_uuid"),
)


class ConfigError(RuntimeError):
    """The adapter configuration cannot be rendered."""


def _set_path(node: Dict[str, Any], dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    current: Any = node
    for part in parts[:-1]:
        nxt = current.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            current[part] = nxt
        current = nxt
    current[parts[-1]] = value


def _get_path(node: Dict[str, Any], dotted: str) -> Any:
    current: Any = node
    for part in dotted.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def resolve_placeholders(
    node: Any, environ: Mapping[str, str], path: str = "config"
) -> Any:
    """Return *node* with every `${VAR}` token replaced by its value."""
    if isinstance(node, str):
        def replace(match: "re.Match[str]") -> str:
            name = match.group(1)
            if name not in environ or not environ[name].strip():
                raise ConfigError(f"unresolved placeholder {name} at {path}")
            return environ[name]

        return _PLACEHOLDER_RE.sub(replace, node)
    if isinstance(node, dict):
        return {
            key: resolve_placeholders(value, environ, f"{path}.{key}")
            for key, value in node.items()
        }
    if isinstance(node, list):
        return [
            resolve_placeholders(item, environ, f"{path}[{index}]")
            for index, item in enumerate(node)
        ]
    return node


def apply_overrides(config: Dict[str, Any], environ: Mapping[str, str]) -> Dict[str, Any]:
    """Apply the fixed environment overrides to the loaded configuration."""
    for name, dotted in _OVERRIDES:
        value = environ.get(name, "").strip()
        if not value:
            continue
        if dotted in _INT_PATHS:
            try:
                value = int(value)  # type: ignore[assignment]
            except ValueError as exc:
                raise ConfigError(f"{name} must be an integer, got {value!r}") from exc
        _set_path(config, dotted, value)
    return config


def render_runtime_config(
    template_path: Path,
    target_path: Path,
    environ: Optional[Mapping[str, str]] = None,
) -> Path:
    """Write the resolved runtime configuration and return its path."""
    env = os.environ if environ is None else environ
    try:
        raw = Path(template_path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read the adapter configuration template: {exc}") from exc
    try:
        config = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"invalid adapter configuration template {template_path}: {exc}"
        ) from exc
    if not isinstance(config, dict):
        raise ConfigError("the adapter configuration template must be a JSON object")
    config = apply_overrides(config, env)
    config = resolve_placeholders(config, env)
    for dotted in _INT_PATHS:
        value = _get_path(config, dotted)
        if isinstance(value, str):
            try:
                _set_path(config, dotted, int(value))
            except ValueError as exc:
                raise ConfigError(f"{dotted} must be an integer, got {value!r}") from exc
    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def publish_transfer_section(runtime_config_path: Path) -> Optional[Dict[str, Any]]:
    """Publish the rendered ``transfer`` section to the process-wide configuration.

    The adapter reads ``transfer.allowed_directories`` from its process-wide
    configuration (``mcp_proxy_adapter.config.get_config()``) and not from the
    file handed to ``create_and_run_server``; without this step the rendered
    section stays invisible to the transfer facility and every source path is
    denied.

    Returns the published section, or ``None`` when the runtime configuration
    carries no ``transfer`` section.
    """
    try:
        raw = Path(runtime_config_path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read the runtime adapter configuration: {exc}") from exc
    try:
        config = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"invalid runtime adapter configuration {runtime_config_path}: {exc}"
        ) from exc
    if not isinstance(config, dict):
        raise ConfigError("the runtime adapter configuration must be a JSON object")
    section = config.get("transfer")
    if section is None:
        return None
    if not isinstance(section, dict):
        raise ConfigError("the transfer section must be a JSON object")
    allowed = section.get("allowed_directories")
    if allowed is not None and (
        not isinstance(allowed, list)
        or not all(isinstance(item, str) and item.strip() for item in allowed)
    ):
        raise ConfigError(
            "transfer.allowed_directories must be an array of non-empty strings"
        )
    from mcp_proxy_adapter.config import get_config

    get_config().set("transfer", section)
    return section
