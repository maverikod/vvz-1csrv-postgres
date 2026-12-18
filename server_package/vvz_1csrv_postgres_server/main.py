"""Entry point of the embedded 1csrv-postgres server process.

The process starts the own HTTPS endpoint of the backup links and then runs
the adapter application through `create_and_run_server` with the application
description and the six info blocks of the matrix. The 22 contour commands are
registered by the custom commands hook of the adapter, so the effective
`commands.metadata_validation_mode` of the configuration applies to them.
"""

from __future__ import annotations

import asyncio
import json
import sys
from typing import List, Optional

from mcp_proxy_adapter.commands.hooks import register_custom_commands_hook
from mcp_proxy_adapter.core.app_factory import create_and_run_server
from mcp_proxy_adapter.core.logging import setup_logging

from ._version import __version__
from .config import ConfigError, publish_transfer_section, render_runtime_config
from .contour import register_contour_commands
from .description import build_app_description, build_info
from .links import create_links_server
from .settings import ServerSettings, SettingsError


def main(argv: Optional[List[str]] = None) -> int:
    """Run the server process; return the process exit code."""
    try:
        settings = ServerSettings.from_env()
    except SettingsError as exc:
        print(f"vvz-1csrv-postgres-server: {exc}", file=sys.stderr)
        return 2
    setup_logging(level="INFO")
    try:
        runtime_config = render_runtime_config(
            settings.adapter_config_template, settings.adapter_config_runtime
        )
        transfer_section = publish_transfer_section(runtime_config)
    except ConfigError as exc:
        print(f"vvz-1csrv-postgres-server: {exc}", file=sys.stderr)
        return 2
    if transfer_section is not None:
        print(
            "vvz-1csrv-postgres-server: the transfer section is published: "
            + json.dumps(transfer_section, sort_keys=True)
        )
    register_custom_commands_hook(register_contour_commands)
    links_server = create_links_server(settings)
    try:
        asyncio.run(
            create_and_run_server(
                config_path=str(runtime_config),
                title="1csrv-postgres",
                description="1C:Enterprise and PostgreSQL stack service",
                version=__version__,
                host=settings.adapter_host,
                log_level="info",
                app_description=build_app_description(),
                info=build_info(),
            )
        )
    finally:
        links_server.shutdown()
        links_server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
