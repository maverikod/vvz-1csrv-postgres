#!/usr/bin/env bash
set -euo pipefail
set +x

ROOT="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="$ROOT/.env"
# Единственный источник версии проекта — файл VERSION в корне репозитория.
VERSION_FILE="$ROOT/VERSION"
[[ -f "$VERSION_FILE" ]] || { echo "Missing $VERSION_FILE" >&2; exit 1; }
VERSION="$(tr -d '[:space:]' < "$VERSION_FILE")"
[[ -n "$VERSION" ]] || { echo "Empty version in $VERSION_FILE" >&2; exit 1; }
IMAGE="docker.io/vasilyvz/vvz-1csrv-postgres:${VERSION}"
PINNED_DIGEST="sha256:02579dab6b478b99cbb64a27c0f972df118d78004b813814c129f724f2e44e18"

# Режим печати: без сборки образа, без публикации, без изменения VERSION.
case "${1:-}" in
  --print-version) printf '%s\n' "$VERSION"; exit 0 ;;
  --print-image) printf '%s\n' "$IMAGE"; exit 0 ;;
esac

docker build --pull=false -f "$ROOT/Dockerfile.8.3.27" -t "$IMAGE" "$ROOT"

remote_digest="$(docker manifest inspect --verbose "$IMAGE" 2>/dev/null \
  | sed -n 's/^[[:space:]]*"digest": "\([^"]*\)",/\1/p' | head -1 || true)"
if [[ -n "$remote_digest" ]]; then
  [[ "$remote_digest" == "$PINNED_DIGEST" ]] || {
    echo "Refusing to overwrite immutable tag: remote=$remote_digest expected=$PINNED_DIGEST" >&2
    exit 1
  }
  echo "Remote immutable tag already matches $PINNED_DIGEST; push skipped."
else
  [[ -f "$ENV_FILE" ]] || { echo "Missing $ENV_FILE" >&2; exit 1; }
  DOCKERHUB_PAT="$(sed -n 's/^DOCKERHUB_PAT=//p' "$ENV_FILE" | tail -1)"
  [[ -n "$DOCKERHUB_PAT" ]] || { echo "DOCKERHUB_PAT is missing" >&2; exit 1; }
  tmp_config="$(mktemp -d)"
  trap 'rm -rf "$tmp_config"' EXIT
  export DOCKER_CONFIG="$tmp_config"
  printf '%s' "$DOCKERHUB_PAT" | docker login --username vasilyvz --password-stdin
  unset DOCKERHUB_PAT
  docker push "$IMAGE"
fi

verified_digest="$(docker manifest inspect --verbose "$IMAGE" \
  | sed -n 's/^[[:space:]]*"digest": "\([^"]*\)",/\1/p' | head -1)"
[[ "$verified_digest" == "$PINNED_DIGEST" ]]
docker run --rm --entrypoint /bin/sh "$IMAGE@$PINNED_DIGEST" -ec '
  test "$(stat -c "%u:%g:%a" /opt/1cv8/conf/nethasp.ini)" = 0:0:644
  su -s /bin/sh usr1cv8 -c "test -r /opt/1cv8/conf/nethasp.ini"
  grep -Fx "NH_SERVER_ADDR = 172.31.0.1;" /opt/1cv8/conf/nethasp.ini >/dev/null
'
"$ROOT/packaging/tests/test-nethasp-upgrade.sh"
"$ROOT/packaging/build-deb-8.3.27.sh"
