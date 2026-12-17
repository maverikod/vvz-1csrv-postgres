#!/usr/bin/env bash
# Сборка .deb из packaging/debian/vvz-1csrv-postgres
# Версия пакета берётся только из единого файла VERSION в корне репозитория.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$ROOT/packaging/debian/vvz-1csrv-postgres"
VERSION_FILE="$ROOT/VERSION"
[[ -f "$VERSION_FILE" ]] || { echo "Missing $VERSION_FILE" >&2; exit 1; }
VER="$(tr -d '[:space:]' < "$VERSION_FILE")"
[[ -n "$VER" ]] || { echo "Empty version in $VERSION_FILE" >&2; exit 1; }
OUT="${1:-$ROOT/packaging/vvz-1csrv-postgres_${VER}_all.deb}"

# Сборка из копии дерева пакета: рабочее дерево репозитория не изменяется.
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cp -a "$STAGE/." "$WORK/"

# Версия пакета — из VERSION, а не из литерала в control.
sed -i "s/^Version:.*/Version: ${VER}/" "$WORK/DEBIAN/control"

mkdir -p "$WORK/usr/share/vvz-1csrv-postgres"
cp -f "$ROOT/packaging/docker-compose.ship.yml" "$WORK/usr/share/vvz-1csrv-postgres/docker-compose.yml"
cp -f "$WORK/etc/default/pgsql1c-stack" "$WORK/usr/share/vvz-1csrv-postgres/pgsql1c-stack.default"
mkdir -p "$WORK/usr/libexec/vvz-1csrv-postgres" "$WORK/lib/systemd/system" "$WORK/etc/cron.d"
cp -f "$ROOT/install/linux/systemd/stack-start.sh" "$WORK/usr/libexec/vvz-1csrv-postgres/stack-start"
cp -f "$ROOT/install/linux/systemd/stack-stop.sh" "$WORK/usr/libexec/vvz-1csrv-postgres/stack-stop"
cp -f "$ROOT/install/linux/systemd/stack-status.sh" "$WORK/usr/libexec/vvz-1csrv-postgres/stack-status"
cp -f "$ROOT/scripts/pgsql1c-backup.sh" "$WORK/usr/libexec/vvz-1csrv-postgres/pgsql1c-backup"
cp -f "$ROOT/scripts/pgsql1c-host-users.sh" "$WORK/usr/libexec/vvz-1csrv-postgres/pgsql1c-host-users.sh"
cp -f "$ROOT/scripts/pgsql1c-verify-storage.sh" "$WORK/usr/libexec/vvz-1csrv-postgres/pgsql1c-verify-storage"
cp -f "$ROOT/docker/srv1cv83.default" "$WORK/usr/share/vvz-1csrv-postgres/srv1cv83.default"
chmod +x "$WORK/usr/libexec/vvz-1csrv-postgres/stack-start" "$WORK/usr/libexec/vvz-1csrv-postgres/stack-stop" \
  "$WORK/usr/libexec/vvz-1csrv-postgres/stack-status" "$WORK/usr/libexec/vvz-1csrv-postgres/pgsql1c-backup" \
  "$WORK/usr/libexec/vvz-1csrv-postgres/pgsql1c-verify-storage"
cp -f "$ROOT/install/linux/systemd/pgsql1c-stack.service" "$WORK/lib/systemd/system/pgsql1c-stack.service"

mkdir -p "$WORK/usr/sbin"
cp -f "$ROOT/scripts/pg1cchkpwd" "$WORK/usr/sbin/pg1cchkpwd"
chmod 755 "$WORK/usr/sbin/pg1cchkpwd"
chmod 755 "$WORK/DEBIAN/postinst" "$WORK/DEBIAN/preinst" "$WORK/DEBIAN/prerm" 2>/dev/null || true

fakeroot dpkg-deb --build "$WORK" "$OUT"
echo "Готово: $OUT"
ls -la "$OUT"
