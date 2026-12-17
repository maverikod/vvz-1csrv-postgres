"""Version of the client package, resolved from the project VERSION file.

The single source of the project version is the VERSION file in the
repository root. The package resolves it in this order:

1. the VERSION file of the checkout (two levels above the package);
2. PKG-INFO of an unpacked source distribution;
3. the installed distribution metadata.

Nothing here imports the adapter, so the module stays importable in a build
environment without the runtime dependency.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

DISTRIBUTION_NAME = "vvz-1csrv-postgres-client"
# The DEV line publishes the client under its own distribution name; the
# installed metadata of that distribution carries the same version.
DISTRIBUTION_NAMES = (DISTRIBUTION_NAME, "vvz-1csrv-postgres-client-dev")
_VERSION_FILE = "VERSION"
_PKG_INFO = "PKG-INFO"
_PARENT_LEVELS = 2


def _read_text(path: Path) -> Optional[str]:
    """Return the text of the file or None when it cannot be read."""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _version_from_checkout() -> Optional[str]:
    """Return the version of the VERSION file of the checkout."""
    package_dir = Path(__file__).resolve().parent
    for parent in list(package_dir.parents)[:_PARENT_LEVELS]:
        text = _read_text(parent / _VERSION_FILE)
        if text is None:
            continue
        value = text.strip()
        if value:
            return value
    return None


def _version_from_pkg_info() -> Optional[str]:
    """Return the version recorded in PKG-INFO of an unpacked sdist."""
    package_dir = Path(__file__).resolve().parent
    for parent in list(package_dir.parents)[:_PARENT_LEVELS]:
        text = _read_text(parent / _PKG_INFO)
        if text is None:
            continue
        for line in text.splitlines():
            if line.startswith("Version:"):
                value = line.split(":", 1)[1].strip()
                if value:
                    return value
    return None


def _version_from_metadata() -> Optional[str]:
    """Return the version of the installed distribution, when it is installed."""
    try:
        from importlib.metadata import version
    except ImportError:  # pragma: no cover - only on very old interpreters
        return None
    for name in DISTRIBUTION_NAMES:
        try:
            return version(name)
        except Exception:
            continue
    return None


def resolve_version() -> str:
    """Return the package version or raise when no source can answer."""
    sources = (
        _version_from_checkout,
        _version_from_pkg_info,
        _version_from_metadata,
    )
    for source in sources:
        value = source()
        if value:
            return value
    raise RuntimeError(
        "cannot resolve the version of "
        + DISTRIBUTION_NAME
        + ": no VERSION file, no PKG-INFO and no installed distribution metadata"
    )


__version__ = resolve_version()
