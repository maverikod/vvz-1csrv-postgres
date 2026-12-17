#!/usr/bin/env bash
# Build the DEV installation package of the 1csrv-postgres server.
#
# The package version comes only from the single VERSION file in the repository
# root; the image is pinned to the digest that build.sh pushed in this pass.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$ROOT/packaging/debian/vvz-1csrv-postgres-8327-dev"
VERSION_FILE="$ROOT/VERSION"
[[ -f "$VERSION_FILE" ]] || { echo "Missing $VERSION_FILE" >&2; exit 1; }
VER="$(tr -d '[:space:]' < "$VERSION_FILE")"
[[ -n "$VER" ]] || { echo "Empty version in $VERSION_FILE" >&2; exit 1; }
OUT="${1:-$ROOT/packaging/vvz-1csrv-postgres-8327-dev_${VER}_all.deb}"

if [[ -z "${SOURCE_DATE_EPOCH:-}" ]]; then
  command -v git >/dev/null 2>&1 || {
    echo "build-deb-8.3.27-dev.sh: git is required when SOURCE_DATE_EPOCH is unset" >&2
    exit 1
  }
  SOURCE_DATE_EPOCH="$(
    git -C "$ROOT" log -1 --format=%ct -- \
      packaging/build-deb-8.3.27-dev.sh \
      packaging/docker-compose.8.3.27.dev.yml \
      packaging/debian/vvz-1csrv-postgres-8327-dev
  )"
  # The inputs of a fresh change are not committed yet: the timestamp of the
  # last commit of the repository keeps the package reproducible.
  if [[ -z "$SOURCE_DATE_EPOCH" ]]; then
    SOURCE_DATE_EPOCH="$(git -C "$ROOT" log -1 --format=%ct)"
  fi
fi
[[ "$SOURCE_DATE_EPOCH" =~ ^[0-9]+$ ]] || {
  echo "build-deb-8.3.27-dev.sh: SOURCE_DATE_EPOCH must be a Unix timestamp" >&2
  exit 1
}
export SOURCE_DATE_EPOCH

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cp -a "$STAGE/." "$WORK/"

sed -i "s/^Version:.*/Version: ${VER}/" "$WORK/DEBIAN/control"

mkdir -p "$WORK/usr/share/vvz-1csrv-postgres-8327-dev"
cp -f "$ROOT/packaging/docker-compose.8.3.27.dev.yml" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327-dev/docker-compose.yml"
cp -f "$WORK/etc/default/pgsql1c-stack-8327-dev" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327-dev/pgsql1c-stack-8327-dev.default"
cp -f "$WORK/etc/default/vvz-1csrv-postgres-8327-dev" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327-dev/vvz-1csrv-postgres-8327-dev.default"

while IFS= read -r file; do
  sed -i "s/__VVZ_VERSION__/${VER}/g" "$file"
done < <(grep -rl -- '__VVZ_VERSION__' "$WORK" || true)

DIGEST="${VVZ_IMAGE_DIGEST:-}"
[[ "$DIGEST" =~ ^sha256:[0-9a-f]{64}$ ]] || {
  echo "build-deb-8.3.27-dev.sh: VVZ_IMAGE_DIGEST must be the sha256 digest of the pushed image" >&2
  exit 1
}
while IFS= read -r file; do
  sed -i "s/__VVZ_DIGEST__/${DIGEST}/g" "$file"
done < <(grep -rl -- '__VVZ_DIGEST__' "$WORK" || true)

if grep -rl -- '__VVZ_' "$WORK" >/dev/null 2>&1; then
  echo "build-deb-8.3.27-dev.sh: unresolved __VVZ_* placeholders remain in the package tree" >&2
  exit 1
fi

find "$WORK" -type d -exec chmod 0755 {} +
chmod 0755 \
  "$WORK/DEBIAN/preinst" "$WORK/DEBIAN/postinst" "$WORK/DEBIAN/prerm" \
  "$WORK/usr/bin/vvz-1csrv-postgres-8327-dev" \
  "$WORK/usr/libexec/vvz-1csrv-postgres-8327-dev/"*
chmod 0644 \
  "$WORK/DEBIAN/control" "$WORK/DEBIAN/conffiles" \
  "$WORK/etc/default/"* \
  "$WORK/lib/systemd/system/"* \
  "$WORK/usr/share/vvz-1csrv-postgres-8327-dev/docker-compose.yml" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327-dev/pgsql1c-stack-8327-dev.default" \
  "$WORK/usr/share/vvz-1csrv-postgres-8327-dev/vvz-1csrv-postgres-8327-dev.default"

fakeroot dpkg-deb --build "$WORK" "$OUT"
printf 'Built: %s\n' "$OUT"
ls -la "$OUT"
