"""Server description of the 1csrv-postgres service.

The application description and the six `info` blocks are passed to
`create_and_run_server` in code (matrix D1.1); they are never read from the
adapter configuration file and no `registration.metadata.description` is set
(matrix D1.2).
"""

from __future__ import annotations

from typing import Any, Dict, List

APP_TITLE = "1C:Enterprise and PostgreSQL stack service"
APP_TITLE_MAX_CHARS = 80

INFO_BLOCK_IDS = (
    "overview",
    "backups",
    "bases",
    "registry",
    "services",
    "errors",
)


def build_app_description() -> Dict[str, Any]:
    """Return the application description of the service."""
    if len(APP_TITLE) > APP_TITLE_MAX_CHARS or "\n" in APP_TITLE:
        raise ValueError("app_description.title must be one line of at most 80 characters")
    return {
        "title": APP_TITLE,
        "details": {"command": "help", "params": {}},
    }


_INFO_BLOCKS: List[Dict[str, str]] = [
    {
        "id": "overview",
        "title": "What the 1C and PostgreSQL stack service does",
        "content": (
            "The service manages one container that runs PostgreSQL Pro STD 16 together "
            "with the 1C:Enterprise server agents 8.3.19.1351 and 8.3.27.2214.\n\n"
            "It is called through the MCP Proxy by authenticated callers that hold the "
            "permissions of the command they invoke. Every command answers with the "
            "adapter result envelope; the service never calls an external tool on behalf "
            "of the caller."
        ),
    },
    {
        "id": "backups",
        "title": "Backups and download links",
        "content": (
            "Backups are PostgreSQL dumps compressed with bzip2 in the backup directory "
            "/var/backups/pgsql of the container.\n\n"
            "A download link is served by the own HTTPS endpoint of the service at "
            "/backup-links/{link_id}/{file_name}; the link identifier is a uuid4 and the "
            "link expires after the configured TTL. An unknown identifier answers 404 and "
            "an expired link answers 410."
        ),
    },
    {
        "id": "bases",
        "title": "PostgreSQL databases",
        "content": (
            "The service creates, deletes and restores PostgreSQL databases of the stack: "
            "restoration from a backup file of the backup directory and restoration from a "
            "file uploaded by the caller."
        ),
    },
    {
        "id": "registry",
        "title": "Archive records and cron schedules",
        "content": (
            "The registry keeps the archive records of existing backup files and the cron "
            "schedules of recurring backups. It is stored as SQLite files in the registry "
            "directory that the host mounts into the container, so the data survives a "
            "recreated container."
        ),
    },
    {
        "id": "services",
        "title": "PostgreSQL and 1C service control",
        "content": (
            "The service starts, stops, restarts and reports the status of PostgreSQL and "
            "of the 1C:Enterprise server agents of the stack. Changing operations run one "
            "at a time under a global operation lock."
        ),
    },
    {
        "id": "errors",
        "title": "Domain errors",
        "content": (
            "A domain error answers with the adapter error envelope: an ErrorResult with "
            "success false, a negative code and error.data carrying domain_code, field, "
            "store and when. Invalid parameters are refused by the adapter with -32602 "
            "before the command body runs."
        ),
    },
]


def build_info() -> Dict[str, Any]:
    """Return the six ordered info blocks of the service description."""
    ids = tuple(block["id"] for block in _INFO_BLOCKS)
    if ids != INFO_BLOCK_IDS:
        raise ValueError("info blocks must keep the fixed identifiers of matrix D1.4")
    return {"blocks": [dict(block) for block in _INFO_BLOCKS]}
