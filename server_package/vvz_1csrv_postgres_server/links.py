"""Own HTTPS endpoint of the service: /backup-links/{link_id}/{file_name}.

The endpoint is NOT an adapter route: the adapter resolver and its transfer
tickets are not used. TLS is terminated by this process inside the container,
the link identifier is a uuid4 and the link expires after the configured TTL.
An unknown link answers 404, an expired link answers 410 and a GET answers 200
with the file body and Range support. The file itself is prepared in the
download directory of the service: a directory named after the identifier holds
a symbolic link to the backup file (the download rule of 2026-12-18), and the
whole directory is removed when the TTL of the link has passed.

Link store contract (owned by the registry step, read here only):
SQLite table `backup_links(link_id TEXT PRIMARY KEY, file_name TEXT NOT NULL,
file_path TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL)`.
`expires_at` is NULL when the issuer stored only `created_at`; the TTL setting
then applies. A missing table or file answers 503, never a wrong 404.
"""

from __future__ import annotations

import json
import re
import sqlite3
import ssl
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlsplit

from .downloads import LINK_ID_RE, remove_download, resolve_download

FILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,254}$")
PATH_RE = re.compile(r"^/backup-links/([^/]+)/([^/]+)$")
RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")

TABLE = "backup_links"
COLUMNS = ("link_id", "file_name", "file_path", "created_at", "expires_at")
CHUNK = 65536
#: The period of the sweep that removes the download directory of an expired link.
SWEEP_INTERVAL = 60.0


class LinkStoreUnavailable(RuntimeError):
    """The link store cannot answer."""


class RangeNotSatisfiable(ValueError):
    """The Range header cannot be satisfied."""


@dataclass(frozen=True)
class LinkRecord:
    """One issued download link."""

    link_id: str
    file_name: str
    file_path: str
    created_at: float
    expires_at: Optional[float]

    def expiry(self, ttl_seconds: int) -> float:
        """Return the absolute expiry of the link in unix seconds."""
        if self.expires_at is not None:
            return float(self.expires_at)
        return float(self.created_at) + float(ttl_seconds)


class LinkStore:
    """Read-only access to the SQLite link store."""

    def __init__(self, path: Path) -> None:
        self._path = Path(path)

    def get(self, link_id: str) -> Optional[LinkRecord]:
        """Return the record of *link_id* or None when it is unknown."""
        if not self._path.is_file():
            raise LinkStoreUnavailable(f"link store {self._path} does not exist")
        try:
            connection = sqlite3.connect(f"file:{self._path}?mode=ro", uri=True)
        except sqlite3.Error as exc:
            raise LinkStoreUnavailable(f"cannot open {self._path}: {exc}") from exc
        try:
            cursor = connection.execute(
                f"SELECT {', '.join(COLUMNS)} FROM {TABLE} WHERE link_id = ?",
                (link_id,),
            )
            row = cursor.fetchone()
        except sqlite3.Error as exc:
            raise LinkStoreUnavailable(f"cannot read {self._path}: {exc}") from exc
        finally:
            connection.close()
        if row is None:
            return None
        values = dict(zip(COLUMNS, row))
        try:
            return LinkRecord(
                link_id=str(values["link_id"]),
                file_name=str(values["file_name"]),
                file_path=str(values["file_path"]),
                created_at=float(values["created_at"]),
                expires_at=None if values["expires_at"] is None else float(values["expires_at"]),
            )
        except (TypeError, ValueError) as exc:
            raise LinkStoreUnavailable(f"malformed link row in {self._path}: {exc}") from exc

    def expired_ids(self, ttl_seconds: int) -> list:
        """Return the identifiers of the links whose TTL has passed."""
        if not self._path.is_file():
            raise LinkStoreUnavailable(f"link store {self._path} does not exist")
        try:
            connection = sqlite3.connect(f"file:{self._path}?mode=ro", uri=True)
        except sqlite3.Error as exc:
            raise LinkStoreUnavailable(f"cannot open {self._path}: {exc}") from exc
        try:
            cursor = connection.execute(
                f"SELECT link_id, created_at, expires_at FROM {TABLE}"
            )
            rows = cursor.fetchall()
        except sqlite3.Error as exc:
            raise LinkStoreUnavailable(f"cannot read {self._path}: {exc}") from exc
        finally:
            connection.close()
        now = time.time()
        expired = []
        for link_id, created_at, expires_at in rows:
            try:
                expiry = float(expires_at) if expires_at is not None else float(created_at) + float(ttl_seconds)
            except (TypeError, ValueError):
                continue
            if now >= expiry:
                expired.append(str(link_id))
        return expired


def parse_range(header: Optional[str], size: int) -> Optional[Tuple[int, int]]:
    """Return the inclusive byte range of *header* or None when absent."""
    if not header:
        return None
    match = RANGE_RE.match(header.strip())
    if not match:
        raise RangeNotSatisfiable(header)
    first, last = match.groups()
    if first == "" and last == "":
        raise RangeNotSatisfiable(header)
    if first == "":
        length = int(last)
        if length <= 0:
            raise RangeNotSatisfiable(header)
        start = max(0, size - length)
        end = size - 1
    else:
        start = int(first)
        end = int(last) if last else size - 1
        end = min(end, size - 1)
    if start >= size or start > end or start < 0:
        raise RangeNotSatisfiable(header)
    return start, end


class BackupLinkHandler(BaseHTTPRequestHandler):
    """Handler of the own backup-links endpoint."""

    server_version = "vvz-1csrv-postgres-links"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    settings: Any = None
    store: Any = None

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        """Keep the default access log out of the response path."""

    def _send(self, code: int, body: bytes, send_body: bool, extra: Optional[Dict[str, str]] = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if send_body and body:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _error(self, code: int, reason: str, send_body: bool) -> None:
        payload = json.dumps({"error": reason}, ensure_ascii=False).encode("utf-8")
        self._send(code, payload, send_body)

    def _serve(self, send_body: bool) -> None:
        parts = urlsplit(self.path)
        match = PATH_RE.match(parts.path)
        if not match or parts.query:
            self._error(404, "not_found", send_body)
            return
        link_id, file_name = match.groups()
        if not LINK_ID_RE.match(link_id) or not FILE_NAME_RE.match(file_name) or ".." in file_name:
            self._error(404, "unknown_link", send_body)
            return
        try:
            record = self.store.get(link_id)
        except LinkStoreUnavailable:
            self._error(503, "link_store_unavailable", send_body)
            return
        if record is None or record.file_name != file_name:
            self._error(404, "unknown_link", send_body)
            return
        if time.time() >= record.expiry(self.settings.backup_link_ttl_seconds):
            # The TTL of the link has passed: the whole download directory of
            # the identifier is removed and the link answers 410.
            remove_download(self.settings.download_dir, link_id)
            self._error(410, "link_expired", send_body)
            return
        target = resolve_download(self.settings.download_dir, link_id, file_name)
        if target is None:
            self._error(404, "unknown_link", send_body)
            return
        size = target.stat().st_size
        try:
            byte_range = parse_range(self.headers.get("Range"), size)
        except RangeNotSatisfiable:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        start, end = byte_range if byte_range else (0, size - 1)
        length = 0 if size == 0 else end - start + 1
        self.send_response(206 if byte_range else 200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if byte_range:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if not send_body or length == 0:
            return
        try:
            with target.open("rb") as stream:
                stream.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = stream.read(min(CHUNK, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            return

    def do_GET(self) -> None:  # noqa: N802
        """Serve the file body of a link."""
        self._serve(send_body=True)

    def do_HEAD(self) -> None:  # noqa: N802
        """Serve the headers of a link without a body."""
        self._serve(send_body=False)


def sweep_expired_downloads(settings: Any, store: LinkStore, interval: float = SWEEP_INTERVAL) -> None:
    """Remove the download directory of every link whose TTL has passed.

    The link store is owned by the registry step: when it cannot be read, the
    round is skipped and the next one tries again.
    """
    while True:
        time.sleep(interval)
        try:
            expired = store.expired_ids(settings.backup_link_ttl_seconds)
        except LinkStoreUnavailable:
            continue
        for link_id in expired:
            remove_download(settings.download_dir, link_id)


def create_links_server(settings: Any) -> ThreadingHTTPServer:
    """Start the own HTTPS endpoint in a daemon thread and return the server."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certfile=str(settings.links_cert), keyfile=str(settings.links_key))

    store = LinkStore(settings.link_store_path)
    handler = type(
        "BoundBackupLinkHandler",
        (BackupLinkHandler,),
        {"settings": settings, "store": store},
    )
    server = ThreadingHTTPServer((settings.links_host, settings.links_port), handler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, name="backup-links", daemon=True)
    thread.start()
    sweeper = threading.Thread(
        target=sweep_expired_downloads,
        args=(settings, store),
        name="backup-links-sweep",
        daemon=True,
    )
    sweeper.start()
    return server
