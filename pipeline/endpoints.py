"""Canonical, side-effect-free DEV/PROD target selection for the pipeline.

This module is the ONE reader of pipeline/endpoints.env. The branch decides the profile:
`main` is always prod, every other branch is always dev. An explicit PIPELINE_ENV that
contradicts the branch is refused before the first call.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Mapping, Optional
from urllib.parse import urlsplit

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENDPOINTS_PATH = PROJECT_ROOT / "pipeline" / "endpoints.env"
PROFILES = ("dev", "prod")

_REQUIRED_NAMES = (
    "1CSRV_POSTGRES_PROXY_URL",
    "1CSRV_POSTGRES_SERVER_ID",
    "1CSRV_POSTGRES_SERVER_COPY",
    "1CSRV_POSTGRES_LINKS_URL",
    "1CSRV_POSTGRES_LINKS_TLS_NAME",
    "AI_DEVLEASE_HOST",
    "AI_DEVLEASE_PORT",
    "1CSRV_VERIFY_SSH",
    "1CSRV_TLS_CA_FILE",
    "1CSRV_TLS_CERT_FILE",
    "1CSRV_TLS_KEY_FILE",
)


@dataclass(frozen=True)
class PipelineTarget:
    """The resolved target of the selected profile."""

    profile: str
    proxy_url: str
    server_id: str
    server_copy: int
    links_url: str
    links_tls_name: str
    lease_service: Optional[str]
    devlease_host: str
    devlease_port: int
    verify_ssh: str
    tls_ca: str
    tls_cert: str
    tls_key: str

    @property
    def is_dev(self) -> bool:
        """Return whether the selected profile is the DEV installation."""
        return self.profile == "dev"


def current_branch() -> str:
    """Return the checked out branch name; fail closed when git cannot answer."""
    completed = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=PROJECT_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    branch = completed.stdout.strip()
    if not branch:
        raise ValueError("cannot determine the current git branch")
    return branch


def branch_profile(branch: Optional[str] = None) -> str:
    """Map the production branch to prod and every working branch to dev."""
    resolved = current_branch() if branch is None else branch
    return "prod" if resolved == "main" else "dev"


def _read_endpoints() -> Dict[str, str]:
    """Read the committed, non-secret assignment file without evaluating it."""
    values: Dict[str, str] = {}
    try:
        lines = ENDPOINTS_PATH.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ValueError(f"cannot read committed pipeline endpoints {ENDPOINTS_PATH}: {exc}") from exc
    for number, line in enumerate(lines, start=1):
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if "=" not in entry:
            raise ValueError(f"invalid endpoint assignment on line {number}")
        name, value = (part.strip() for part in entry.split("=", 1))
        if not name or not value or not name.replace("_", "").isalnum():
            raise ValueError(f"invalid endpoint assignment on line {number}")
        if name in values:
            raise ValueError(f"duplicate endpoint assignment {name!r}")
        if name == "PIPELINE_ENV":
            raise ValueError("pipeline/endpoints.env must not set PIPELINE_ENV")
        values[name] = value
    required = {f"{name}_{profile.upper()}" for profile in PROFILES for name in _REQUIRED_NAMES}
    required.add("1CSRV_POSTGRES_LEASE_DEV")
    missing = sorted(required - values.keys())
    if missing:
        raise ValueError("pipeline/endpoints.env is missing assignments: " + ", ".join(missing))
    return values


def _https_url(value: str, variable: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or parsed.hostname is None
        or parsed.port is None
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError(f"{variable} must be an https URL with host and port")
    return value


def resolve_target(environ: Optional[Mapping[str, str]] = None) -> PipelineTarget:
    """Resolve the branch-selected target of the pipeline."""
    env = os.environ if environ is None else environ
    expected = branch_profile()
    declared = env.get("PIPELINE_ENV")
    if declared is not None and declared not in PROFILES:
        raise ValueError(f"PIPELINE_ENV must be exactly 'dev' or 'prod'; got {declared!r}")
    if declared is not None and declared != expected:
        raise ValueError(
            f"PIPELINE_ENV={declared!r} contradicts the branch-selected profile {expected!r}"
        )
    values = _read_endpoints()
    suffix = expected.upper()
    proxy_url = _https_url(values[f"1CSRV_POSTGRES_PROXY_URL_{suffix}"], f"1CSRV_POSTGRES_PROXY_URL_{suffix}")
    links_url = _https_url(values[f"1CSRV_POSTGRES_LINKS_URL_{suffix}"], f"1CSRV_POSTGRES_LINKS_URL_{suffix}")
    override = env.get("1CSRV_PIPELINE_PROXY_URL")
    if override is not None:
        candidate = override.strip()
        parsed = urlsplit(candidate)
        expected_parts = urlsplit(proxy_url)
        if (parsed.scheme, parsed.hostname, parsed.port) != (
            expected_parts.scheme,
            expected_parts.hostname,
            expected_parts.port,
        ):
            raise ValueError(
                f"1CSRV_PIPELINE_PROXY_URL conflicts with the selected profile; expected {proxy_url}"
            )
        proxy_url = candidate
    return PipelineTarget(
        profile=expected,
        proxy_url=proxy_url,
        server_id=values[f"1CSRV_POSTGRES_SERVER_ID_{suffix}"],
        server_copy=int(values[f"1CSRV_POSTGRES_SERVER_COPY_{suffix}"]),
        links_url=links_url,
        links_tls_name=values[f"1CSRV_POSTGRES_LINKS_TLS_NAME_{suffix}"],
        lease_service=values.get("1CSRV_POSTGRES_LEASE_DEV") if expected == "dev" else None,
        devlease_host=values[f"AI_DEVLEASE_HOST_{suffix}"],
        devlease_port=int(values[f"AI_DEVLEASE_PORT_{suffix}"]),
        verify_ssh=values[f"1CSRV_VERIFY_SSH_{suffix}"],
        tls_ca=env.get("1CSRV_TLS_CA") or values[f"1CSRV_TLS_CA_FILE_{suffix}"],
        tls_cert=env.get("1CSRV_TLS_CERT") or values[f"1CSRV_TLS_CERT_FILE_{suffix}"],
        tls_key=env.get("1CSRV_TLS_KEY") or values[f"1CSRV_TLS_KEY_FILE_{suffix}"],
    )
