#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HELPER="$ROOT/packaging/debian/vvz-1csrv-postgres-8327/usr/libexec/vvz-1csrv-postgres-8327/install-nethasp-config"
# Версия проекта — только из единого файла VERSION в корне репозитория.
VERSION_FILE="$ROOT/VERSION"
[[ -f "$VERSION_FILE" ]] || { echo "Missing $VERSION_FILE" >&2; exit 1; }
VERSION="$(tr -d '[:space:]' < "$VERSION_FILE")"
[[ -n "$VERSION" ]] || { echo "Empty version in $VERSION_FILE" >&2; exit 1; }
DEFAULT="$ROOT/docker/nethasp.ini"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

ETC="$TMP/etc"
mkdir -p "$ETC"
printf '%s\n' 'legacy-unsuffixed-must-survive' >"$ETC/nethasp.ini"
printf '%s\n' 'previous-suffixed-value' >"$ETC/nethasp-8327.ini"
legacy_before="$(sha256sum "$ETC/nethasp.ini" | awk '{print $1}')"

PGSQL1C_ETC="$ETC" NETHASP_DEFAULT="$DEFAULT" VVZ_VERSION="$VERSION" fakeroot "$HELPER"

[[ "$(sha256sum "$ETC/nethasp.ini" | awk '{print $1}')" == "$legacy_before" ]]
cmp -s "$DEFAULT" "$ETC/nethasp-8327.ini"
backup="$(find "$ETC" -maxdepth 1 -type f -name "nethasp-8327.ini.backup-${VERSION}.*" -print -quit)"
[[ -n "$backup" ]]
grep -Fx 'previous-suffixed-value' "$backup" >/dev/null
[[ "$(stat -c '%a' "$ETC/nethasp-8327.ini")" == '644' ]]

printf 'nethasp-upgrade-policy=pass legacy=unchanged suffixed=replaced backup=%s\n' "$(basename "$backup")"
