#!/usr/bin/env bash
# Start the embedded 1csrv-postgres server process inside the stack container.
#
# The process serves the adapter application (mcp-proxy-adapter 9.1.2) and the
# own HTTPS endpoint of the backup links. Every value below is a default that
# the compose environment or the host settings may override; the registration
# and heartbeat URLs themselves stay in the adapter JSON configuration.
set -euo pipefail

VENV="${VVZ_SERVER_VENV:-/opt/vvz-1csrv-postgres/venv}"
PYTHON="$VENV/bin/python"
[[ -x "$PYTHON" ]] || { echo "start-vvz-server: missing $PYTHON" >&2; exit 1; }

CERT_DIR="${VVZ_CERT_DIR:-/etc/vvz-1csrv-postgres/certs}"
STATE_DIR="${VVZ_STATE_DIR:-/var/lib/vvz-1csrv-postgres}"

: "${VVZ_ADAPTER_HOST:=0.0.0.0}"
: "${VVZ_ADAPTER_PORT:=8011}"
: "${VVZ_ADAPTER_SERVERNAME:=1csrv-postgres-app}"
: "${VVZ_ADAPTER_ADVERTISED_HOST:=1csrv-postgres-app}"
: "${VVZ_SERVER_CERT:=$CERT_DIR/server.crt}"
: "${VVZ_SERVER_KEY:=$CERT_DIR/server.key}"
: "${VVZ_SERVER_CA:=$CERT_DIR/ca.crt}"
: "${VVZ_CLIENT_CERT:=$CERT_DIR/client.crt}"
: "${VVZ_CLIENT_KEY:=$CERT_DIR/client.key}"
: "${VVZ_SERVER_LOG_DIR:=/var/log/vvz-1csrv-postgres}"
: "${VVZ_LINKS_HOST:=0.0.0.0}"
: "${VVZ_LINKS_PORT:=8010}"
: "${VVZ_LINKS_CERT:=$CERT_DIR/server.crt}"
: "${VVZ_LINKS_KEY:=$CERT_DIR/server.key}"
: "${VVZ_BACKUP_DIR:=/var/backups/pgsql}"
: "${VVZ_REGISTRY_DIR:=/var/pgsql1c/registry}"
: "${VVZ_DOWNLOAD_DIR:=/var/pgsql1c/downloads}"
: "${PGSQL1C_BACKUP_LINK_TTL_SECONDS:=3600}"
: "${VVZ_REGISTRATION_SERVER_ID:=1csrv-postgres}"
: "${VVZ_REGISTRATION_SERVER_NAME:=1csrv-postgres}"

mkdir -p "$STATE_DIR" "$VVZ_SERVER_LOG_DIR" "$VVZ_REGISTRY_DIR" "$VVZ_DOWNLOAD_DIR"

if [[ -z "${VVZ_REGISTRATION_INSTANCE_UUID:-}" ]]; then
  INSTANCE_FILE="$STATE_DIR/instance-uuid"
  if [[ -s "$INSTANCE_FILE" ]]; then
    VVZ_REGISTRATION_INSTANCE_UUID="$(tr -d '[:space:]' < "$INSTANCE_FILE")"
  else
    VVZ_REGISTRATION_INSTANCE_UUID="$("$PYTHON" -c 'import uuid; print(uuid.uuid4())')"
    printf '%s\n' "$VVZ_REGISTRATION_INSTANCE_UUID" > "$INSTANCE_FILE"
  fi
fi

export VVZ_ADAPTER_HOST VVZ_ADAPTER_PORT VVZ_ADAPTER_SERVERNAME VVZ_ADAPTER_ADVERTISED_HOST
export VVZ_SERVER_CERT VVZ_SERVER_KEY VVZ_SERVER_CA VVZ_CLIENT_CERT VVZ_CLIENT_KEY
export VVZ_SERVER_LOG_DIR VVZ_LINKS_HOST VVZ_LINKS_PORT VVZ_LINKS_CERT VVZ_LINKS_KEY
export VVZ_BACKUP_DIR VVZ_REGISTRY_DIR VVZ_DOWNLOAD_DIR PGSQL1C_BACKUP_LINK_TTL_SECONDS
export VVZ_REGISTRATION_SERVER_ID VVZ_REGISTRATION_SERVER_NAME VVZ_REGISTRATION_INSTANCE_UUID

exec "$PYTHON" -m vvz_1csrv_postgres_server.main
