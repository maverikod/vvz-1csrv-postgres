#!/usr/bin/env bash
# Production delivery of the 1csrv-postgres service.
#
# The production line takes no lease: the production installation of the fleet
# is proven directly. The pass installs the built package on the verification
# host and proves the registration of the service in the MCP Proxy.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

VERSION="${VVZ_VERSION:?the bare version of this pass is required}"
DEB="${VVZ_DEB:?the built package is required}"
HOST="${VVZ_HOST:-root@192.168.254.26}"
PROXY_ID="${VVZ_PROD_PROXY_ID:-1csrv-postgres}"
PROXY_PORT="${VVZ_PROXY_PORT:-3004}"
HOST_IP="${VVZ_DEV_HOST_IP:-192.168.254.26}"
CERTS="${VVZ_CERTS_SOURCE:-/home/vasilyvz/projects/mtls-certs/mtls_certificates}"

log() { printf '[prod-deploy] %s\n' "$*"; }

deb_name="$(basename "$DEB")"
log "install the production package on $HOST"
scp -q "$DEB" "$HOST:/tmp/$deb_name"
# The server and the client certificate of the project share their file
# name; they travel under names of their own.
scp -q "$CERTS/server/1csrv-postgres-app.crt" "$HOST:/tmp/vvz-server.crt"
scp -q "$CERTS/server/1csrv-postgres-app.key" "$HOST:/tmp/vvz-server.key"
scp -q "$CERTS/client/1csrv-postgres-app.crt" "$HOST:/tmp/vvz-client.crt"
scp -q "$CERTS/client/1csrv-postgres-app.key" "$HOST:/tmp/vvz-client.key"
scp -q "$CERTS/ca/ca.crt" "$HOST:/tmp/vvz-ca.crt"
ssh -o BatchMode=yes "$HOST" "bash -s" -- "/tmp/$deb_name" "${PGSQL1C_CERTS:-/etc/pgsql1c/certs}" <<'REMOTE'
set -e
DEB="$1"
CERT_DIR="$2"
install -d -m 0750 "$CERT_DIR"
install -m 0644 -o root -g root /tmp/vvz-server.crt "$CERT_DIR/server.crt"
install -m 0640 -o root -g root /tmp/vvz-server.key "$CERT_DIR/server.key"
install -m 0644 -o root -g root /tmp/vvz-client.crt "$CERT_DIR/client.crt"
install -m 0640 -o root -g root /tmp/vvz-client.key "$CERT_DIR/client.key"
install -m 0644 -o root -g root /tmp/vvz-ca.crt "$CERT_DIR/ca.crt"
dpkg -i "$DEB"
REMOTE

log "wait for the registration of $PROXY_ID in the MCP Proxy"
for _ in $(seq 1 60); do
  if curl -sS --max-time 20 \
      --cert "$CERTS/client/1csrv-postgres-app.crt" \
      --key "$CERTS/client/1csrv-postgres-app.key" \
      --cacert "$CERTS/ca/ca.crt" \
      --resolve "mcp-proxy:$PROXY_PORT:$HOST_IP" \
      "https://mcp-proxy:$PROXY_PORT/list" -o /tmp/vvz-proxy-list.json 2>/dev/null \
    && python3 -c "
import json, sys
servers = json.load(open('/tmp/vvz-proxy-list.json')).get('servers', [])
sys.exit(0 if any(str(s.get('server_id')) == '$PROXY_ID' for s in servers) else 1)
"; then
    log "the service is registered in the MCP Proxy"
    exit 0
  fi
  sleep 10
done
log "the service is not registered in the MCP Proxy"
exit 1
