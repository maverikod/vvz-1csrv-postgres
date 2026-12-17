#!/usr/bin/env bash
# DEV delivery pass of the 1csrv-postgres service.
#
# The pass deploys the image of this build on the verification host as the
# project's own DEV installation, registers the service in the fleet lease
# manager, takes its lease, proves the registration and releases the lease at
# once. The lease never outlives the pass: it is released on GREEN, on RED and
# on any error.
#
# The pass is called by build.sh; it never builds or publishes anything.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

VERSION="${VVZ_VERSION:?the bare version of this pass is required}"
DEB="${VVZ_DEB:?the built DEV package is required}"
HOST="${VVZ_HOST:-root@192.168.254.26}"
PROJECTID="${VVZ_PROJECTID:-$ROOT/projectid}"
SERVICE_NAME="${VVZ_DEV_SERVICE_NAME:-1csrv-postgres-dev}"
UNIT="${VVZ_DEV_UNIT:-vvz-1csrv-postgres-8327-dev.service}"
CONTAINER="${VVZ_DEV_CONTAINER:-vvz-1csrv-postgres-8327-dev-app-1}"
PROXY_ID="${VVZ_DEV_PROXY_ID:-1csrv-postgres-dev}"
# The address of the adapter inside the shared MCP Proxy network.
SERVER_URL="${VVZ_DEV_SERVER_URL:-https://1csrv-postgres-app:8011}"
CERTS_SOURCE="${VVZ_CERTS_SOURCE:-/home/vasilyvz/projects/mtls-certs/mtls_certificates}"
CLIENT="${VVZ_DEVLEASE_CLIENT:-python3 -m ai_devlease_client}"
# The holder is '<project>/<run_id>': every segment is lower case.
HOLDER="${VVZ_DEVLEASE_HOLDER:-1csrv-postgres/dev-$(date -u +%Y%m%dt%H%M%Sz)}"
IDDEV="$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['iddev'])" "$PROJECTID")"
DEPLOY_WAIT_SECONDS="${VVZ_DEPLOY_WAIT_SECONDS:-900}"
# The window of the start and of the verification of the service.
START_TIMEOUT_SECONDS="${VVZ_START_TIMEOUT_SECONDS:-900}"
BUSY_DEADLINE_SECONDS="${VVZ_BUSY_DEADLINE_SECONDS:-10800}"

log() { printf '[dev-deploy] %s\n' "$*"; }

# The client of the fleet lease manager: mTLS with the certificate of the
# project. The timeout exceeds the wait of the deploy queue.
if [[ -z "${VVZ_DEVLEASE_CONFIG:-}" ]]; then
  config_dir="$(mktemp -d)"
  DEVLEASE_CONFIG="$config_dir/devlease-client.json"
  cat > "$DEVLEASE_CONFIG" <<JSON
{
  "ai_devlease_client": {
    "protocol": "mtls",
    "server": {
      "host": "${VVZ_DEVLEASE_HOST:-192.168.254.26}",
      "port": ${VVZ_DEVLEASE_PORT:-8013}
    },
    "client": {
      "timeout": 960
    },
    "ssl": {
      "cert": "$CERTS_SOURCE/client/1csrv-postgres-app.crt",
      "key": "$CERTS_SOURCE/client/1csrv-postgres-app.key",
      "ca": "$CERTS_SOURCE/ca/ca.crt",
      "check_hostname": false
    }
  }
}
JSON
else
  DEVLEASE_CONFIG="$VVZ_DEVLEASE_CONFIG"
fi

lease() {
  # The holder belongs to the commands that act under it; the catalogue
  # commands take no holder.
  # shellcheck disable=SC2086
  $CLIENT "$@" --config "$DEVLEASE_CONFIG"
}

released=0
release_lease() {
  if [[ "$released" -eq 1 ]]; then return 0; fi
  released=1
  log "release at once: $SERVICE_NAME"
  lease release --holder "$HOLDER" --service "$SERVICE_NAME" || true
}
trap release_lease EXIT

deploy_host() {
  local deb_name
  deb_name="$(basename "$DEB")"
  log "deploy: copy the DEV package and the certificates to $HOST"
  scp -q "$DEB" "$HOST:/tmp/$deb_name"
  # The server and the client certificate of the project share their file
  # name; they travel under names of their own.
  scp -q "$CERTS_SOURCE/server/1csrv-postgres-app.crt" "$HOST:/tmp/vvz-server.crt"
  scp -q "$CERTS_SOURCE/server/1csrv-postgres-app.key" "$HOST:/tmp/vvz-server.key"
  scp -q "$CERTS_SOURCE/client/1csrv-postgres-app.crt" "$HOST:/tmp/vvz-client.crt"
  scp -q "$CERTS_SOURCE/client/1csrv-postgres-app.key" "$HOST:/tmp/vvz-client.key"
  scp -q "$CERTS_SOURCE/ca/ca.crt" "$HOST:/tmp/vvz-ca.crt"
  ssh -o BatchMode=yes "$HOST" "bash -s" -- "/tmp/$deb_name" "$IDDEV" <<'REMOTE'
set -e
DEB="$1"
IDDEV="$2"
install -d -m 0750 /etc/pgsql1c/certs-dev
install -m 0644 -o root -g root /tmp/vvz-server.crt /etc/pgsql1c/certs-dev/server.crt
install -m 0640 -o root -g root /tmp/vvz-server.key /etc/pgsql1c/certs-dev/server.key
install -m 0644 -o root -g root /tmp/vvz-client.crt /etc/pgsql1c/certs-dev/client.crt
install -m 0640 -o root -g root /tmp/vvz-client.key /etc/pgsql1c/certs-dev/client.key
install -m 0644 -o root -g root /tmp/vvz-ca.crt /etc/pgsql1c/certs-dev/ca.crt
set -a
. /etc/default/dockerhub
set +a
printf '%s' "$DOCKERHUB_TOKEN" | docker login --username "$DOCKERHUB_USERNAME" --password-stdin
dpkg -i "$DEB"
# The registration identity of the project is the iddev of its projectid; the
# settings file of the installation carries it.
if grep -q '^VVZ_REGISTRATION_INSTANCE_UUID=' /etc/default/pgsql1c-stack-8327-dev; then
  sed -i "s|^VVZ_REGISTRATION_INSTANCE_UUID=.*|VVZ_REGISTRATION_INSTANCE_UUID=$IDDEV|" \
    /etc/default/pgsql1c-stack-8327-dev
else
  printf 'VVZ_REGISTRATION_INSTANCE_UUID=%s\n' "$IDDEV" >> /etc/default/pgsql1c-stack-8327-dev
fi
# The deploy of this project restarts only its own unit, inside the window of
# the deploy: the container reads the certificates and the image of this pass.
systemctl stop vvz-1csrv-postgres-8327-dev.service 2>/dev/null || true
systemctl start vvz-1csrv-postgres-8327-dev.service
REMOTE
}

register_service() {
  log "register the service: $SERVICE_NAME (proxy id $PROXY_ID)"
  lease register-service \
    --holder "$HOLDER" \
    --projectid "$PROJECTID" \
    --name "$SERVICE_NAME" \
    --unit "$UNIT" \
    --containers "$CONTAINER" \
    --proxy-id "$PROXY_ID" \
    --server-url "$SERVER_URL" \
    --expected-version "$VERSION" \
    --start-timeout-seconds "$START_TIMEOUT_SECONDS"
}

busy_lease() {
  # A busy answer is never a failure of the pass: the refused call is repeated
  # every 10 seconds under the same holder until the deadline of 3 hours.
  local deadline=$(( $(date +%s) + BUSY_DEADLINE_SECONDS ))
  while true; do
    local out
    if out="$(lease "$@" 2>&1)"; then
      printf '%s\n' "$out"
      return 0
    fi
    printf '%s\n' "$out"
    if ! printf '%s' "$out" | grep -Eq 'SERVICE_IN_USE|DEPLOY_ACTIVE|EXCLUSIVE_LOCK_ACTIVE|-32023|-32024|-32013'; then
      return 1
    fi
    if (( $(date +%s) >= deadline )); then
      log "the call stayed busy for the whole deadline"
      return 1
    fi
    log "the call is busy, it is repeated in 10s"
    sleep 10
  done
}

busy_deploy_start() {
  busy_lease deploy-start --holder "$HOLDER" --projectid "$PROJECTID" \
    --ttl-seconds "$DEPLOY_WAIT_SECONDS" --wait-seconds "$DEPLOY_WAIT_SECONDS"
}

busy_acquire() {
  busy_lease acquire --holder "$HOLDER" --service "$SERVICE_NAME"
}

known_service() {
  # The catalogue command always answers; the service is known when its own
  # iddev is in the answer.
  local out
  out="$(lease list-services --projectid "$PROJECTID" 2>&1)" || return 1
  case "$out" in
    *"$IDDEV"*) return 0 ;;
    *) return 1 ;;
  esac
}

log "the DEV pass of version $VERSION starts (holder $HOLDER)"
if known_service; then
  log "the service is known to the lease manager: the regular pass"
  # The lease of the pass holds the service up; it also makes this holder the
  # last lessee, which the update of the registration requires.
  busy_acquire
  busy_deploy_start
  deploy_host
  register_service
  lease deploy-finish --holder "$HOLDER" --projectid "$PROJECTID"
else
  log "the service is not in the catalog yet: the first install"
  deploy_host
  register_service
  busy_acquire
fi

# The checks of the step run while the lease holds the service up.
"$ROOT/packaging/dev-proof.sh"

release_lease
log "the DEV pass of version $VERSION is finished"
