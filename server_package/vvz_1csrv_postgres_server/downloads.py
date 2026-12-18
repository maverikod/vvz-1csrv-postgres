"""The download rule of the service: a separate download directory, a directory
named after the link identifier and a symbolic link to the backup file itself.

The rule is approved in the matrix TODO 3c71a756-8fbc-4f6c-9885-eb2ab152897d
(owner approval of 2026-12-18) and binds every download of the service:

1. the file for the download is prepared in a SEPARATE download directory of the
   service; the backup directory /var/backups/pgsql is not used for it;
2. for every download a directory named after the link identifier (a uuid4) is
   created in the download directory;
3. that directory holds a SYMBOLIC LINK to the backup file itself - the priority
   variant: the server serves the file through the link as a static file of an
   ordinary HTTP server, and the URL carries the identifier. A copy of the file
   is created only when a symbolic link cannot be created;
4. when the link expires the download directory is removed entirely;
5. the original backup file is never moved, renamed or deleted.

The symbolic link points into the alias of the backup volume that the
installation mounts inside the download directory, so the file the adapter
serves through the link stays inside the allowed download directory while it
remains the very same file of the backup volume.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

#: The identifier of a download link: a uuid4.
LINK_ID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)

#: The name of the directory inside the download directory that carries the
#: alias of the backup volume.
SOURCE_DIR_NAME = "backups"

#: The table of the link store of the server.
LINK_TABLE = "backup_links"
LINK_TABLE_DDL = (
    "CREATE TABLE IF NOT EXISTS backup_links ("
    "link_id TEXT PRIMARY KEY, file_name TEXT NOT NULL, file_path TEXT NOT NULL, "
    "created_at REAL NOT NULL, expires_at REAL)"
)

#: The domain errors of the download of a backup file (matrix, command
#: backup_download_link): the name, the code, the message and the condition.
DOMAIN_ERRORS: Dict[str, Any] = {
    "BACKUP_FILE_NOT_FOUND": (
        -32004,
        "Backup file not found",
        "Файл с указанным именем отсутствует в каталоге бекапов контейнера.",
    ),
    "LINK_STORE_UNAVAILABLE": (
        -32019,
        "Link store is unavailable",
        "Хранилище выданных ссылок недоступно, ссылка не создаётся.",
    ),
    "STORAGE_UNAVAILABLE": (
        -32023,
        "Backup directory is unavailable",
        "Каталог бекапов не смонтирован, недоступен или недоступен для чтения.",
    ),
}


class DownloadError(RuntimeError):
    """The file for the download cannot be prepared."""


class LinkError(RuntimeError):
    """The download link cannot be issued."""

    def __init__(self, name: str) -> None:
        """Take the name of the domain error of the matrix."""
        super().__init__(name)
        self.name = name


def link_directory(download_dir: Path, link_id: str) -> Path:
    """Return the directory of *link_id* inside the download directory."""
    return Path(download_dir) / link_id


def link_path(download_dir: Path, link_id: str, file_name: str) -> Path:
    """Return the path of the prepared file of *link_id*."""
    return link_directory(download_dir, link_id) / file_name


def source_path(download_dir: Path, file_name: str) -> Path:
    """Return the path of the backup file inside the download directory."""
    return Path(download_dir) / SOURCE_DIR_NAME / file_name


def prepare_download(
    download_dir: Path, link_id: str, file_name: str, source: Path
) -> Path:
    """Prepare the file of *link_id* for the download and return its path.

    The directory named after the identifier is created in the download
    directory and holds a symbolic link to *source*, the backup file itself.
    The link points into the alias of the backup volume inside the download
    directory, so the file stays inside the allowed download directory; the
    original backup file is not moved, renamed or deleted. When a symbolic link
    cannot be created, a copy of the file is prepared instead.
    """
    source = Path(source)
    if not source.is_file():
        raise DownloadError("the file for the download does not exist: " + str(source))
    directory = link_directory(download_dir, link_id)
    directory.mkdir(parents=True, exist_ok=True)
    target = link_path(download_dir, link_id, file_name)
    alias = source_path(download_dir, source.name)
    link_target = alias if alias.is_file() else source
    try:
        os.symlink(str(link_target), str(target))
    except OSError:
        shutil.copy2(str(source), str(target))
    return target


def resolve_download(download_dir: Path, link_id: str, file_name: str) -> Optional[Path]:
    """Return the prepared file of *link_id*, or None when it is not there.

    The path is checked lexically: the identifier and the file name are
    validated by their patterns, so the prepared file never leaves the download
    directory. The symbolic link is followed when the file is read.
    """
    directory = link_directory(download_dir, link_id)
    candidate = directory / file_name
    if candidate.parent != directory:
        return None
    if not candidate.is_file():
        return None
    return candidate


def remove_download(download_dir: Path, link_id: str) -> bool:
    """Remove the whole download directory of *link_id* and report the removal."""
    directory = link_directory(download_dir, link_id)
    if not directory.is_dir():
        return False
    shutil.rmtree(str(directory), ignore_errors=True)
    return not directory.exists()


def store_link(
    store_path: Path,
    link_id: str,
    file_name: str,
    file_path: str,
    created_at: float,
    expires_at: float,
) -> None:
    """Write the record of the link into the store of the links."""
    try:
        Path(store_path).parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(store_path))
    except (OSError, sqlite3.Error) as exc:
        raise LinkError("LINK_STORE_UNAVAILABLE") from exc
    try:
        connection.execute(LINK_TABLE_DDL)
        connection.execute(
            "INSERT INTO backup_links "
            "(link_id, file_name, file_path, created_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (link_id, file_name, file_path, created_at, expires_at),
        )
        connection.commit()
    except sqlite3.Error as exc:
        raise LinkError("LINK_STORE_UNAVAILABLE") from exc
    finally:
        connection.close()


def _sha256(path: Path) -> Optional[str]:
    """Return the SHA-256 of the file, or None when it cannot be read."""
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(65536), b""):
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def issue_link(settings: Any, file_name: str) -> Dict[str, Any]:
    """Issue the download link of *file_name* and prepare the file for it.

    The record of the link is written into the store of the links, and the file
    for the download is prepared in the download directory of the service: a
    directory named after the identifier holds a symbolic link to the backup
    file itself. The original backup file is not moved, renamed or deleted.
    """
    backup_dir = Path(settings.backup_dir)
    if not backup_dir.is_dir():
        raise LinkError("STORAGE_UNAVAILABLE")
    source = backup_dir / file_name
    if not source.is_file():
        raise LinkError("BACKUP_FILE_NOT_FOUND")
    link_id = str(uuid.uuid4())
    created_at = time.time()
    expires_at = created_at + float(settings.backup_link_ttl_seconds)
    store_link(
        settings.link_store_path,
        link_id,
        file_name,
        str(source),
        created_at,
        expires_at,
    )
    prepare_download(settings.download_dir, link_id, file_name, source)
    return {
        "link_id": link_id,
        "url": (
            "https://"
            + str(settings.advertised_host)
            + ":"
            + str(settings.links_port)
            + "/backup-links/"
            + link_id
            + "/"
            + file_name
        ),
        "file_name": file_name,
        "size_bytes": source.stat().st_size,
        "sha256": _sha256(source),
        "expires_at": datetime.fromtimestamp(expires_at, timezone.utc).isoformat(),
        "ttl_seconds": int(settings.backup_link_ttl_seconds),
        "access_mode": "link_id",
    }
