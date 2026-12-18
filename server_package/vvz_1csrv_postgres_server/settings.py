"""Runtime settings of the embedded 1csrv-postgres server process.

Every value comes from the process environment, which the container supervisor
(docker/start-vvz-server.sh) fills from the compose environment and from the
host settings files /etc/default/pgsql1c-stack and /etc/default/vvz-1csrv-postgres.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

from ._version import __version__

BACKUP_LINK_TTL_ENV = "PGSQL1C_BACKUP_LINK_TTL_SECONDS"
DEFAULT_BACKUP_LINK_TTL_SECONDS = 3600

DEFAULT_ADAPTER_CONFIG_TEMPLATE = "/opt/vvz-1csrv-postgres/config/adapter-config.json"
DEFAULT_ADAPTER_CONFIG_RUNTIME = "/var/lib/vvz-1csrv-postgres/adapter-config.json"
DEFAULT_ADAPTER_HOST = "0.0.0.0"
DEFAULT_ADVERTISED_HOST = "localhost"
DEFAULT_LINKS_HOST = "0.0.0.0"
DEFAULT_LINKS_PORT = 8010
DEFAULT_CERT_DIR = "/etc/vvz-1csrv-postgres/certs"
DEFAULT_BACKUP_DIR = "/var/backups/pgsql"
DEFAULT_REGISTRY_DIR = "/var/pgsql1c/registry"
DEFAULT_DOWNLOAD_DIR = "/var/pgsql1c/downloads"
DEFAULT_LINK_STORE_NAME = "links.sqlite3"


class SettingsError(ValueError):
    """A setting is missing or malformed."""


def _text(environ: Mapping[str, str], name: str, default: str) -> str:
    value = environ.get(name, "").strip()
    return value or default


def _path(environ: Mapping[str, str], name: str, default: str) -> Path:
    return Path(_text(environ, name, default))


def _positive_int(environ: Mapping[str, str], name: str, default: int) -> int:
    raw = environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise SettingsError(f"{name} must be an integer, got {raw!r}") from exc
    if value <= 0:
        raise SettingsError(f"{name} must be a positive number of seconds, got {value}")
    return value


@dataclass(frozen=True)
class ServerSettings:
    """Settings of one server process."""

    adapter_config_template: Path
    adapter_config_runtime: Path
    adapter_host: str
    advertised_host: str
    links_host: str
    links_port: int
    links_cert: Path
    links_key: Path
    backup_dir: Path
    registry_dir: Path
    download_dir: Path
    link_store_path: Path
    backup_link_ttl_seconds: int
    version: str

    @classmethod
    def from_env(cls, environ: Optional[Mapping[str, str]] = None) -> "ServerSettings":
        """Build the settings from the environment or raise SettingsError."""
        env = os.environ if environ is None else environ
        registry_dir = _path(env, "VVZ_REGISTRY_DIR", DEFAULT_REGISTRY_DIR)
        link_store = env.get("VVZ_LINK_STORE_PATH", "").strip()
        return cls(
            adapter_config_template=_path(
                env, "VVZ_ADAPTER_CONFIG_TEMPLATE", DEFAULT_ADAPTER_CONFIG_TEMPLATE
            ),
            adapter_config_runtime=_path(
                env, "VVZ_ADAPTER_CONFIG_RUNTIME", DEFAULT_ADAPTER_CONFIG_RUNTIME
            ),
            adapter_host=_text(env, "VVZ_ADAPTER_HOST", DEFAULT_ADAPTER_HOST),
            advertised_host=_text(env, "VVZ_ADVERTISED_HOST", DEFAULT_ADVERTISED_HOST),
            links_host=_text(env, "VVZ_LINKS_HOST", DEFAULT_LINKS_HOST),
            links_port=_positive_int(env, "VVZ_LINKS_PORT", DEFAULT_LINKS_PORT),
            links_cert=_path(env, "VVZ_LINKS_CERT", DEFAULT_CERT_DIR + "/server.crt"),
            links_key=_path(env, "VVZ_LINKS_KEY", DEFAULT_CERT_DIR + "/server.key"),
            backup_dir=_path(env, "VVZ_BACKUP_DIR", DEFAULT_BACKUP_DIR),
            registry_dir=registry_dir,
            download_dir=_path(env, "VVZ_DOWNLOAD_DIR", DEFAULT_DOWNLOAD_DIR),
            link_store_path=Path(link_store) if link_store else registry_dir / DEFAULT_LINK_STORE_NAME,
            backup_link_ttl_seconds=_positive_int(
                env, BACKUP_LINK_TTL_ENV, DEFAULT_BACKUP_LINK_TTL_SECONDS
            ),
            version=__version__,
        )
