#!/usr/bin/env bash
# One build and publication pass of the project, in this order:
#   1. build the Docker image and push it to Docker Hub,
#   2. build the Debian package pinned to the digest of the pushed image,
#   3. build the client package and publish it to PyPI.
# Every step is mandatory in the same pass: no argument, environment variable
# or build setting skips the image push or the client publication, and a failed
# push or upload stops the pass with a non-zero exit.
# build.sh never writes VERSION: the version is read from that file.
set -euo pipefail
set +x

ROOT="$(cd "$(dirname "$0")" && pwd)"
VERSION_FILE="$ROOT/VERSION"
[[ -f "$VERSION_FILE" ]] || { echo "Missing $VERSION_FILE" >&2; exit 1; }
VERSION="$(tr -d '[:space:]' < "$VERSION_FILE")"
[[ -n "$VERSION" ]] || { echo "Empty version in $VERSION_FILE" >&2; exit 1; }
IMAGE="docker.io/vasilyvz/vvz-1csrv-postgres:${VERSION}"
CLIENT_DIST="vvz-1csrv-postgres-client"
PYTHON="${PYTHON:-python3}"

if [[ $# -gt 0 ]]; then
  echo "build.sh takes no arguments (got: $*)" >&2
  echo "the image push and the client publication are mandatory in every pass" >&2
  exit 1
fi

# Docker Hub credentials live in /etc/default/dockerhub (root:root 0600) and are
# never shipped by the Debian package.
DOCKERHUB_FILE="${DOCKERHUB_FILE:-/etc/default/dockerhub}"
[[ -r "$DOCKERHUB_FILE" ]] || {
  echo "Missing $DOCKERHUB_FILE (DOCKERHUB_USERNAME, DOCKERHUB_TOKEN)" >&2
  exit 1
}
set -a
# shellcheck source=/dev/null
. "$DOCKERHUB_FILE"
set +a
[[ -n "${DOCKERHUB_USERNAME:-}" ]] || { echo "DOCKERHUB_USERNAME is missing in $DOCKERHUB_FILE" >&2; exit 1; }
[[ -n "${DOCKERHUB_TOKEN:-}" ]] || { echo "DOCKERHUB_TOKEN is missing in $DOCKERHUB_FILE" >&2; exit 1; }

# Registry preflight: neither registry takes a version twice, so the pass stops
# before anything is built when the image tag or the client version exists.
if docker manifest inspect "$IMAGE" >/dev/null 2>&1; then
  echo "Refusing to overwrite the published image tag $IMAGE; bump VERSION first." >&2
  exit 1
fi
"$PYTHON" - "$CLIENT_DIST" "$VERSION" <<'PY'
import json
import sys
import urllib.error
import urllib.request

name, version = sys.argv[1], sys.argv[2]
try:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=30) as response:
        releases = json.load(response).get("releases") or {}
except urllib.error.HTTPError as exc:
    if exc.code != 404:
        print(f"cannot read the PyPI releases of {name}: {exc}", file=sys.stderr)
        raise SystemExit(1)
    releases = {}
except Exception as exc:  # noqa: BLE001
    print(f"cannot read the PyPI releases of {name}: {exc}", file=sys.stderr)
    raise SystemExit(1)
if version in releases:
    print(
        f"Refusing to overwrite the published client version {name} {version}; bump VERSION first.",
        file=sys.stderr,
    )
    raise SystemExit(1)
PY

# 1. Image: build, push, and read the digest that was published.
docker build --pull=false -f "$ROOT/Dockerfile.8.3.27" -t "$IMAGE" "$ROOT"

tmp_config="$(mktemp -d)"
dist_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_config" "$dist_dir"' EXIT
export DOCKER_CONFIG="$tmp_config"
printf '%s' "$DOCKERHUB_TOKEN" | docker login --username "$DOCKERHUB_USERNAME" --password-stdin
unset DOCKERHUB_TOKEN
docker push "$IMAGE"

repo_digest="$(docker inspect --format '{{index .RepoDigests 0}}' "$IMAGE")"
DIGEST="${repo_digest##*@}"
[[ "$DIGEST" =~ ^sha256:[0-9a-f]{64}$ ]] || {
  echo "Cannot read the sha256 digest of the pushed image $IMAGE" >&2
  exit 1
}

# The pushed image is the one that is verified and the one the package pins.
docker run --rm --entrypoint /bin/sh "$IMAGE@$DIGEST" -ec '
  test "$(stat -c "%u:%g:%a" /opt/1cv8/conf/nethasp.ini)" = 0:0:644
  su -s /bin/sh usr1cv8 -c "test -r /opt/1cv8/conf/nethasp.ini"
  grep -Fx "NH_SERVER_ADDR = 172.31.0.1;" /opt/1cv8/conf/nethasp.ini >/dev/null
  /opt/vvz-1csrv-postgres/venv/bin/python -c "import vvz_1csrv_postgres_server, mcp_proxy_adapter"
'
"$ROOT/packaging/tests/test-nethasp-upgrade.sh"

# 2. Debian package of the host installation, pinned to the pushed digest.
VVZ_IMAGE_DIGEST="$DIGEST" "$ROOT/packaging/build-deb-8.3.27.sh"

# 3. Client package: build and publish to PyPI in the same pass.
"$PYTHON" -m pip install --quiet --upgrade build twine
"$PYTHON" -m build --outdir "$dist_dir" "$ROOT/client_package"
"$PYTHON" -m twine upload --non-interactive "$dist_dir"/*

printf 'Published image %s@%s, the Debian package and the client %s %s\n' \
  "$IMAGE" "$DIGEST" "$CLIENT_DIST" "$VERSION"
