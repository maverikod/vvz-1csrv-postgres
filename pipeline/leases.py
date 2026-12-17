"""The DEV lease scope of the pipeline: the production ai-devlease client and nothing else.

A DEV run takes the lease of the own DEV service before its first check, renews it in the
background every 60 seconds and releases it AT ONCE right after its last check, in a finally
after GREEN, RED, an exception, SIGINT and SIGTERM. A production run takes no lease.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import List, Optional

RENEW_SECONDS = 60
TTL_SECONDS = 300
HOLDER_PROJECT = "1csrv-postgres"


class LeaseError(RuntimeError):
    """The lease manager refused a call or is unreachable."""


def _client_interpreter() -> List[str]:
    """Return the command that runs the production ai-devlease client."""
    try:
        import ai_devlease_client  # noqa: F401
    except ImportError:
        found = shutil.which("python3")
        if not found:
            raise LeaseError("no interpreter with the ai-devlease client is available")
        return [found]
    return [sys.executable]


def _client_config(target) -> Path:
    """Write the mTLS configuration of the lease client and return its path."""
    payload = {
        "ai_devlease_client": {
            "protocol": "mtls",
            "server": {"host": target.devlease_host, "port": target.devlease_port},
            "client": {"timeout": 960},
            "ssl": {
                "cert": target.tls_cert,
                "key": target.tls_key,
                "ca": target.tls_ca,
                "check_hostname": False,
            },
        }
    }
    handle = tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", prefix="devlease-client-", delete=False, encoding="utf-8"
    )
    with handle:
        json.dump(payload, handle)
    return Path(handle.name)


class LeaseScope:
    """Hold the leases of one run, renew them, and prove their immediate release."""

    def __init__(self, target, *, purpose: str = "pipeline", environ=None) -> None:
        self.target = target
        self.environ = os.environ if environ is None else environ
        self.holder = f"{HOLDER_PROJECT}/{purpose}-{uuid.uuid4().hex[:12]}"
        self.service = target.lease_service
        self.acquired = False
        self.released = False
        self._config: Optional[Path] = None
        self._stop = threading.Event()
        self._renewal: Optional[threading.Thread] = None
        self._renewal_failure: Optional[str] = None

    # -- the lease manager ------------------------------------------------
    def _run(self, *arguments: str) -> str:
        command = _client_interpreter() + [
            "-m",
            "ai_devlease_client",
            *arguments,
            "--config",
            str(self._config),
        ]
        completed = subprocess.run(command, capture_output=True, text=True)
        if completed.returncode != 0:
            raise LeaseError(
                "the ai-devlease call failed: "
                + " ".join(arguments)
                + " -> exit "
                + str(completed.returncode)
                + ": "
                + (completed.stderr.strip() or completed.stdout.strip())
            )
        return completed.stdout.strip()

    def acquire(self) -> str:
        """Take the lease of the own DEV service; the service is ready when it answers."""
        if not self.service:
            raise LeaseError("the selected profile names no DEV lease")
        self._config = _client_config(self.target)
        output = self._run("acquire", "--holder", self.holder, "--service", self.service)
        self.acquired = True
        self._renewal = threading.Thread(target=self._renew_loop, name="lease-renew", daemon=True)
        self._renewal.start()
        return output

    def _renew_loop(self) -> None:
        while not self._stop.wait(RENEW_SECONDS):
            try:
                self._run("renew", "--holder", self.holder)
            except LeaseError as exc:
                self._renewal_failure = str(exc)
                return

    def release(self) -> str:
        """Release the lease at once and prove that no lease of the holder is left."""
        if self._config is None:
            return ""
        self._stop.set()
        if self._renewal is not None:
            self._renewal.join(timeout=5)
        if self.released:
            return ""
        self.released = True
        output = self._run("release", "--holder", self.holder, "--service", self.service)
        status = self._run("status", "--service", self.service)
        if self.holder in status:
            raise LeaseError(
                "the lease of " + self.holder + " is still held after the release: " + status
            )
        return output

    def status(self) -> str:
        """Return the state of the leased service."""
        if self._config is None:
            return ""
        return self._run("status", "--service", self.service)

    # -- the context manager ----------------------------------------------
    def __enter__(self) -> "LeaseScope":
        if not self.target.is_dev or not self.service:
            return self
        print("[lease] acquire " + self.service + " for " + self.holder, flush=True)
        print("[lease] " + self.acquire(), flush=True)
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        if self.target.is_dev and self.service and not self.released:
            print("[lease] release at once " + self.service + " for " + self.holder, flush=True)
            try:
                print("[lease] " + self.release(), flush=True)
            except LeaseError as release_error:
                print("[lease] RELEASE FAILED: " + str(release_error), flush=True)
                if exc_type is None:
                    raise
        if self._renewal_failure:
            print("[lease] renew failed: " + self._renewal_failure, flush=True)
        if self._config is not None:
            try:
                self._config.unlink()
            except OSError:
                pass
        return False
