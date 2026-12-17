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
ssh -o BatchMode=yes "$HOST" "bash -s" -- "/tmp/$deb_name" <<'REMOTE'
set -e
DEB="$1"
install -d -m 0750 /etc/pgsql1c/certs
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
