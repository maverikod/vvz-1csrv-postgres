#!/usr/bin/env bash
# Build the co-installable 1C 8.3.27 package without touching either runtime.
# The package version comes only from the single VERSION file in the repository root.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$ROOT/packaging/debian/vvz-1csrv-postgres-8327"
VERSION_FILE="$ROOT/VERSION"
[[ -f "$VERSION_FILE" ]] || { echo "Missing $VERSION_FILE" >&2; exit 1; }
VER="$(tr -d '[:space:]' < "$VERSION_FILE")"
[[ -n "$VER" ]] || { echo "Empty version in $VERSION_FILE" >&2; exit 1; }
OUT="${1:-$ROOT/packaging/vvz-1csrv-postgres-8327_${VER}_all.deb}"

# dpkg-deb embeds archive member mtimes. Use the newest Git commit timestamp
# that owns package inputs, unless the caller supplied Debian's standard
# SOURCE_DATE_EPOCH explicitly. This stays stable for identical source inputs
# and avoids depending on checkout or build time.
if [[ -z "${SOURCE_DATE_EPOCH:-}" ]]; then
  command -v git >/dev/null 2>&1 || {
    echo "build-deb-8.3.27.sh: git is required when SOURCE_DATE_EPOCH is unset" >&2
    exit 1
  }
  SOURCE_DATE_EPOCH="$(
    git -C "$ROOT" log -1 --format=%ct -- \
      packaging/build-deb-8.3.27.sh \
      packaging/docker-compose.8.3.27.ship.yml \
      packaging/srv1cv83.8.3.19.package \
      packaging/srv1cv83.8.3.27.package \
      packaging/debian/vvz-1csrv-postgres-8327
  )"
fi
[[ "$SOURCE_DATE_EPOCH" =~ ^[0-9]+$ ]] || {
  echo "build-deb-8.3.27.sh: SOURCE_DATE_EPOCH must be a Unix timestamp" >&2
  exit 1
}
export SOURCE_DATE_EPOCH

# Build from a copy of the package tree: the repository working tree is not modified.
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cp -a "$STAGE/." "$WORK/"

# The package version comes from VERSION, not from a literal in control.
sed -i "s/^Version:.*/Version: ${VER}/" "$WORK/DEBIAN/control"

mkdir -p "$WORK/usr/share/vvz-1csrv-postgres-8327"
cp -f "$ROOT/packaging/docker-compose.8.3.27.ship.yml" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327/docker-compose.yml"
cp -f "$WORK/etc/default/pgsql1c-stack-8327" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327/pgsql1c-stack-8327.default"
cp -f "$ROOT/packaging/srv1cv83.8.3.19.package" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327/srv1cv83-8319.default"
cp -f "$ROOT/packaging/srv1cv83.8.3.27.package" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327/srv1cv83-8327.default"
cp -f "$ROOT/docker/nethasp.ini" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327/nethasp.ini.default"

# Substitute the project version into the package templates: VERSION is the only source.
while IFS= read -r file; do
  sed -i "s/__VVZ_VERSION__/${VER}/g" "$file"
done < <(grep -rl -- '__VVZ_VERSION__' "$WORK" || true)

# The package pins exactly the image build.sh pushed in this pass.
DIGEST="${VVZ_IMAGE_DIGEST:-}"
[[ "$DIGEST" =~ ^sha256:[0-9a-f]{64}$ ]] || {
  echo "build-deb-8.3.27.sh: VVZ_IMAGE_DIGEST must be the sha256 digest of the pushed image" >&2
  exit 1
}
while IFS= read -r file; do
  sed -i "s/__VVZ_DIGEST__/${DIGEST}/g" "$file"
done < <(grep -rl -- '__VVZ_DIGEST__' "$WORK" || true)

if grep -rl -- '__VVZ_' "$WORK" >/dev/null 2>&1; then
  echo "build-deb-8.3.27.sh: unresolved __VVZ_* placeholders remain in the package tree" >&2
  exit 1
fi

find "$WORK" -type d -exec chmod 0755 {} +
chmod 0755 \
  "$WORK/DEBIAN/preinst" "$WORK/DEBIAN/postinst" "$WORK/DEBIAN/prerm" \
  "$WORK/usr/bin/vvz-1csrv-postgres-8327" \
  "$WORK/usr/sbin/pg1cchkpwd-8327" \
  "$WORK/usr/libexec/vvz-1csrv-postgres-8327/"*
chmod 0644 \
  "$WORK/DEBIAN/control" "$WORK/DEBIAN/conffiles" \
  "$WORK/etc/default/"* "$WORK/etc/cron.d/"* \
  "$WORK/lib/systemd/system/"* \
  "$WORK/usr/share/vvz-1csrv-postgres-8327/docker-compose.yml" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327/pgsql1c-stack-8327.default" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327/srv1cv83-8319.default" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327/srv1cv83-8327.default" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327/nethasp.ini.default" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327/debconf/locale.template"

fakeroot dpkg-deb --build "$WORK" "$OUT"
printf 'Built: %s\n' "$OUT"
ls -la "$OUT"
