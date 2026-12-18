#!/usr/bin/env bash
# One build and publication pass of the project, in this order:
#   1. build the Docker image and push it to Docker Hub,
#   2. build the Debian package pinned to the digest of the pushed image,
#   3. build the client package and publish it to PyPI,
#   4. deploy the candidate: the DEV line under a lease of the fleet lease
#      manager on the verification host, the production line directly.
# Every step is mandatory in the same pass: no argument, environment variable
# or build setting skips the image push or the client publication, and a failed
# push or upload stops the pass with a non-zero exit.
# build.sh never writes VERSION: the version is read from that file.
#
# Usage: ./build.sh [--dev yes|no]
#   --dev yes  the DEV line (the default): every artefact carries the -dev
#              suffix and the candidate is deployed on the verification host
#              under a lease of the fleet lease manager.
#   --dev no   the production line: no artefact carries a suffix; the pass is
#              refused outside the main branch of the authoritative checkout.
set -euo pipefail
set +x

ROOT="$(cd "$(dirname "$0")" && pwd)"
VERSION_FILE="$ROOT/VERSION"
[[ -f "$VERSION_FILE" ]] || { echo "Missing $VERSION_FILE" >&2; exit 1; }
VERSION="$(tr -d '[:space:]' < "$VERSION_FILE")"
[[ -n "$VERSION" ]] || { echo "Empty version in $VERSION_FILE" >&2; exit 1; }
PYTHON="${PYTHON:-python3}"

# The line of this pass. The only accepted argument selects the line; neither
# an argument nor an environment variable skips the push of the image or the
# publication of the client.
DEV=yes
if [[ $# -gt 0 ]]; then
  if [[ $# -ne 2 || "$1" != "--dev" ]]; then
    echo "build.sh accepts only '--dev yes' or '--dev no' (got: $*)" >&2
    echo "the image push and the client publication are mandatory in every pass" >&2
    exit 1
  fi
  case "$2" in
    yes) DEV=yes ;;
    no) DEV=no ;;
    *)
      echo "build.sh accepts only '--dev yes' or '--dev no' (got: $*)" >&2
      exit 1
      ;;
  esac
fi

if [[ "$DEV" == yes ]]; then
  IMAGE="docker.io/vasilyvz/vvz-1csrv-postgres:${VERSION}-dev"
  CLIENT_DIST="vvz-1csrv-postgres-client-dev"
  DEB_SCRIPT="$ROOT/packaging/build-deb-8.3.27-dev.sh"
  DEB_NAME="vvz-1csrv-postgres-8327-dev_${VERSION}_all.deb"
else
  IMAGE="docker.io/vasilyvz/vvz-1csrv-postgres:${VERSION}"
  CLIENT_DIST="vvz-1csrv-postgres-client"
  DEB_SCRIPT="$ROOT/packaging/build-deb-8.3.27.sh"
  DEB_NAME="vvz-1csrv-postgres-8327_${VERSION}_all.deb"
fi

if [[ "$DEV" == no ]]; then
  # The production line is built only from the main branch of the authoritative
  # checkout; the DEV line is built from the working branch of this pass.
  branch="$(git -C "$ROOT" rev-parse --abbrev-ref HEAD 2>/dev/null || echo unknown)"
  [[ "$branch" == "main" ]] || {
    echo "The production pass runs from the main branch only (now: $branch)." >&2
    exit 1
  }
  git -C "$ROOT" diff --quiet || { echo "The working tree is dirty." >&2; exit 1; }
  git -C "$ROOT" diff --cached --quiet || { echo "The index is dirty." >&2; exit 1; }
  local_main="$(git -C "$ROOT" rev-parse main)"
  remote_main="$(git -C "$ROOT" rev-parse origin/main)"
  [[ "$local_main" == "$remote_main" ]] || {
    echo "main differs from origin/main." >&2
    exit 1
  }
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

# The Docker Hub repository is private: the registry preflight below and the
# pull of the base image need an authenticated client, so the login comes
# first. The temporary DOCKER_CONFIG stays in force until the push and is
# removed by the trap.
tmp_config="$(mktemp -d)"
dist_dir="$(mktemp -d)"
work_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_config" "$dist_dir" "$work_dir"' EXIT
export DOCKER_CONFIG="$tmp_config"
printf '%s' "$DOCKERHUB_TOKEN" | docker login --username "$DOCKERHUB_USERNAME" --password-stdin
unset DOCKERHUB_TOKEN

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
  /opt/vvz-1csrv-postgres/venv/bin/python -c "import vvz_1csrv_postgres_server.main, mcp_proxy_adapter"
'
"$ROOT/packaging/tests/test-nethasp-upgrade.sh"

# 2. Debian package of the host installation, pinned to the pushed digest.
VVZ_IMAGE_DIGEST="$DIGEST" "$DEB_SCRIPT"
DEB_FILE="$ROOT/packaging/$DEB_NAME"
[[ -f "$DEB_FILE" ]] || { echo "The Debian package $DEB_FILE is missing." >&2; exit 1; }

# 3. Client package: build and publish to PyPI in the same pass.
# The tools of the pass live in their own environment: a system Python that is
# externally managed keeps its own installation untouched.
CLIENT_PYTHON="$PYTHON"
client_env="$(mktemp -d)/client-venv"
if "$PYTHON" -m venv "$client_env" >/dev/null 2>&1 \
  && "$client_env/bin/pip" install --quiet --upgrade build twine >/dev/null 2>&1; then
  CLIENT_PYTHON="$client_env/bin/python"
else
  "$PYTHON" -c "import build, twine" || {
    echo "The build and twine tools are missing and the system Python is externally managed." >&2
    exit 1
  }
  echo "The tools of the pass are the installed build and twine." >&2
fi
if [[ "$DEV" == yes ]]; then
  # The DEV line publishes its own distribution; the module name is unchanged.
  mkdir -p "$work_dir/client"
  cp -a "$ROOT/client_package" "$work_dir/client/client_package"
  cp -f "$ROOT/VERSION" "$work_dir/client/VERSION"
  sed -i 's/^name = "vvz-1csrv-postgres-client"$/name = "vvz-1csrv-postgres-client-dev"/' \
    "$work_dir/client/client_package/pyproject.toml"
  grep -q 'name = "vvz-1csrv-postgres-client-dev"' "$work_dir/client/client_package/pyproject.toml" || {
    echo "The DEV distribution name of the client was not applied." >&2
    exit 1
  }
  "$CLIENT_PYTHON" -m build --outdir "$dist_dir" "$work_dir/client/client_package"
else
  "$CLIENT_PYTHON" -m build --outdir "$dist_dir" "$ROOT/client_package"
fi
"$CLIENT_PYTHON" -m twine upload --non-interactive "$dist_dir"/*

# 4. The candidate is deployed: the DEV line under a lease of the fleet lease
# manager, the production line directly on the verification host.
if [[ "$DEV" == yes ]]; then
  VVZ_VERSION="$VERSION" \
  VVZ_DEB="$DEB_FILE" \
    "$ROOT/packaging/dev-deploy.sh"
else
  VVZ_VERSION="$VERSION" \
  VVZ_DEB="$DEB_FILE" \
    "$ROOT/packaging/prod-deploy.sh"
fi

printf 'Published image %s@%s, the Debian package %s and the client %s %s\n' \
  "$IMAGE" "$DIGEST" "$DEB_NAME" "$CLIENT_DIST" "$VERSION"
