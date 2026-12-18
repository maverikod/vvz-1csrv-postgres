#!/usr/bin/env bash
# Proof of the acceptance criteria of the step against the running DEV service.
#
# Every check runs while the DEV lease holds the service up. A failed check
# makes the pass RED: the script exits non-zero on the first mismatch.
set -euo pipefail

HOST="${VVZ_HOST:-root@192.168.254.26}"
HOST_IP="${VVZ_DEV_HOST_IP:-192.168.254.26}"
CONTAINER="${VVZ_DEV_CONTAINER:-vvz-1csrv-postgres-8327-dev-app-1}"
SERVICE_NAME="${VVZ_DEV_SERVICE_NAME:-1csrv-postgres-dev}"
PROXY_ID="${VVZ_DEV_PROXY_ID:-1csrv-postgres-dev}"
LINKS_PORT="${VVZ_DEV_LINKS_PORT:-28010}"
PROXY_PORT="${VVZ_PROXY_PORT:-3004}"
CERTS="${VVZ_CERTS_SOURCE:-/home/vasilyvz/projects/mtls-certs/mtls_certificates}"
VENV=/opt/vvz-1csrv-postgres/venv

section() { printf '\n===== %s =====\n' "$*"; }
fail() { printf 'PROOF FAILED: %s\n' "$*" >&2; exit 1; }

section "G1: python3, pip, the venv and mcp-proxy-adapter 9.1.2 in the image"
ssh -o BatchMode=yes "$HOST" "docker exec $CONTAINER python3 -V; \
  docker exec $CONTAINER $VENV/bin/python -V; \
  docker exec $CONTAINER $VENV/bin/pip -V; \
  docker exec $CONTAINER $VENV/bin/pip show mcp-proxy-adapter; \
  docker exec $CONTAINER $VENV/bin/python -c 'import vvz_1csrv_postgres_server, mcp_proxy_adapter; print(\"server version:\", vvz_1csrv_postgres_server.__version__)'"
echo "--- the start log of the container ---"
ssh -o BatchMode=yes "$HOST" "docker logs --tail 40 $CONTAINER" || true

section "G2: the MCP Proxy lists the server id of the project with a heartbeat"
curl -sS --max-time 20 \
  --cert "$CERTS/client/1csrv-postgres-app.crt" \
  --key "$CERTS/client/1csrv-postgres-app.key" \
  --cacert "$CERTS/ca/ca.crt" \
  --resolve "mcp-proxy:$PROXY_PORT:$HOST_IP" \
  "https://mcp-proxy:$PROXY_PORT/list" -o /tmp/vvz-proxy-list.json
python3 - "$PROXY_ID" <<'PY'
import json
import sys

wanted = sys.argv[1]
data = json.load(open("/tmp/vvz-proxy-list.json"))
servers = data.get("servers", data) if isinstance(data, dict) else data
if isinstance(servers, dict):
    servers = list(servers.values())
found = [s for s in servers if str(s.get("server_id")) == wanted]
print("registered servers:", len(servers))
for entry in found:
    print(json.dumps(entry, indent=2, ensure_ascii=False))
if not found:
    print("server ids:", sorted(str(s.get("server_id")) for s in servers))
    raise SystemExit("the server id of the project is not registered in the proxy")
PY

section "G3: the own https endpoint of the backup links answers through the host"
FILE_NAME="proof-$(python3 -c 'import uuid; print(uuid.uuid4())').bz2"
ssh -o BatchMode=yes "$HOST" "bash -s" -- "$FILE_NAME" <<'REMOTE'
set -e
FILE_NAME="$1"
install -d -m 0750 /var/pgsql1c/backups-dev /var/pgsql1c/registry-dev
printf '1csrv-postgres DEV proof %s\n' "$FILE_NAME" > "/var/pgsql1c/backups-dev/$FILE_NAME"
REMOTE

echo "--- the link is issued by the product and the file is prepared for the download ---"
LINK_ID="$(ssh -o BatchMode=yes "$HOST" "docker exec -i $CONTAINER $VENV/bin/python - \"$FILE_NAME\"" <<'PY'
import sys

from vvz_1csrv_postgres_server.downloads import issue_link
from vvz_1csrv_postgres_server.settings import ServerSettings

data = issue_link(ServerSettings.from_env(), sys.argv[1])
print(data["link_id"])
PY
)"
echo "link id: $LINK_ID"
[[ -n "$LINK_ID" ]] || fail "the product did not issue the link for the proof file"

echo "--- the download directory of the link holds a symbolic link to the backup file ---"
ssh -o BatchMode=yes "$HOST" "docker exec $CONTAINER sh -c 'ls -l /var/pgsql1c/downloads/$LINK_ID/$FILE_NAME'"

echo "--- the certificate of the endpoint ---"
openssl s_client -connect "$HOST_IP:$LINKS_PORT" -servername 1csrv-postgres-app \
  -CAfile "$CERTS/ca/ca.crt" </dev/null 2>/dev/null \
  | openssl x509 -noout -subject -issuer -ext subjectAltName
openssl s_client -connect "$HOST_IP:$LINKS_PORT" -servername 1csrv-postgres-app \
  -CAfile "$CERTS/ca/ca.crt" </dev/null 2>/dev/null \
  | openssl x509 -noout -subject \
  | grep -qE "CN ?= ?1csrv-postgres-app" || fail "the certificate has no CN=1csrv-postgres-app"

URL="https://1csrv-postgres-app:$LINKS_PORT/backup-links/$LINK_ID/$FILE_NAME"
RESOLVE="--resolve 1csrv-postgres-app:$LINKS_PORT:$HOST_IP"

echo "--- GET the link (expect 200 with the body) ---"
STATUS="$(curl -sS --max-time 20 --cacert "$CERTS/ca/ca.crt" $RESOLVE -o /tmp/vvz-body.txt -w '%{http_code}' "$URL")"
cat /tmp/vvz-body.txt
echo ""
echo "status: $STATUS"
[[ "$STATUS" == "200" ]] || fail "the link answered $STATUS instead of 200"
grep -q "DEV proof $FILE_NAME" /tmp/vvz-body.txt || fail "the body of the link is wrong"

echo "--- GET the link with a Range (expect 206) ---"
STATUS="$(curl -sS --max-time 20 --cacert "$CERTS/ca/ca.crt" $RESOLVE -H 'Range: bytes=0-3' -D /tmp/vvz-range.txt -o /tmp/vvz-range.bin -w '%{http_code}' "$URL")"
head -12 /tmp/vvz-range.txt
echo "body bytes: $(wc -c < /tmp/vvz-range.bin)"
echo "status: $STATUS"
[[ "$STATUS" == "206" ]] || fail "the range request answered $STATUS instead of 206"

echo "--- GET the link after its TTL (expect 410 and the download directory removed) ---"
ssh -o BatchMode=yes "$HOST" "bash -s" -- "$LINK_ID" <<'REMOTE'
set -e
LINK_ID="$1"
python3 - "$LINK_ID" <<'PY'
import sqlite3
import sys
import time

connection = sqlite3.connect("/var/pgsql1c/registry-dev/links.sqlite3")
connection.execute(
    "UPDATE backup_links SET expires_at = ? WHERE link_id = ?",
    (time.time() - 1, sys.argv[1]),
)
connection.commit()
connection.close()
print("the link is expired:", sys.argv[1])
PY
REMOTE
STATUS="$(curl -sS --max-time 20 --cacert "$CERTS/ca/ca.crt" $RESOLVE -o /tmp/vvz-410.txt -w '%{http_code}' "$URL")"
cat /tmp/vvz-410.txt
echo ""
echo "status: $STATUS"
[[ "$STATUS" == "410" ]] || fail "the expired link answered $STATUS instead of 410"
ssh -o BatchMode=yes "$HOST" "docker exec $CONTAINER sh -c 'test ! -e /var/pgsql1c/downloads/$LINK_ID'" \
  || fail "the download directory of the expired link was not removed"

echo "--- GET an unknown link (expect 404) ---"
UNKNOWN="$(python3 -c 'import uuid; print(uuid.uuid4())')"
STATUS="$(curl -sS --max-time 20 --cacert "$CERTS/ca/ca.crt" $RESOLVE -o /tmp/vvz-404.txt -w '%{http_code}' "https://1csrv-postgres-app:$LINKS_PORT/backup-links/$UNKNOWN/$FILE_NAME")"
cat /tmp/vvz-404.txt
echo ""
echo "status: $STATUS"
[[ "$STATUS" == "404" ]] || fail "the unknown link answered $STATUS instead of 404"

section "G4: the adapter serves the file through the symbolic link of the download directory"
ssh -o BatchMode=yes "$HOST" "docker exec -i $CONTAINER $VENV/bin/python -" << 'PY'
import asyncio
import json
import re
import uuid
from pathlib import Path

from mcp_proxy_adapter.client.jsonrpc_client import JsonRpcClient

from vvz_1csrv_postgres_server.downloads import issue_link, link_path
from vvz_1csrv_postgres_server.settings import ServerSettings

CERTS = "/etc/vvz-1csrv-postgres/certs"
BACKUP = Path("/var/backups/pgsql")


async def begin(client, source_path, filename):
    try:
        answer = await client.execute_command("transfer_download_begin", {
            "source_path": source_path, "filename": filename, "compression": "identity"})
        return json.dumps(answer)
    except Exception as exc:
        return json.dumps({"exception": type(exc).__name__, "message": str(exc)})


async def main():
    settings = ServerSettings.from_env()
    name = "proof-adapter-" + uuid.uuid4().hex[:8] + ".bz2"
    payload = b"1csrv-postgres DEV proof of the adapter transfer\n"
    (BACKUP / name).write_bytes(payload)
    data = issue_link(settings, name)
    link_id = data["link_id"]
    prepared = link_path(settings.download_dir, link_id, name)
    print("download dir:", settings.download_dir)
    print("link id:", link_id)
    print("prepared:", prepared, "| is a symlink:", prepared.is_symlink())
    if not prepared.is_symlink():
        raise SystemExit("the prepared download is not a symbolic link")
    client = JsonRpcClient(
        protocol="https", host="127.0.0.1", port=8011,
        cert=CERTS + "/client.crt", key=CERTS + "/client.key", ca=CERTS + "/ca.crt",
        check_hostname=False, timeout=60,
    )
    answer = await begin(client, str(prepared), name)
    print("transfer_download_begin (the symbolic link):", answer[:400])
    found = re.search(r"tr_[0-9a-f]{32}", answer)
    if not found:
        raise SystemExit("the adapter refused the prepared symbolic link")
    transfer_id = found.group(0)
    print("transfer id:", transfer_id)
    destination = "/tmp/vvz-adapter-download.bin"
    await client.download_file(transfer_id, destination)
    served = Path(destination).read_bytes()
    print("the bytes served by the adapter:", served)
    if served != payload:
        raise SystemExit("the adapter served other bytes than the backup file")
    refused = await begin(client, str(BACKUP / name), name)
    print("transfer_download_begin (the backup directory):", refused[:400])
    if "TransferPathNotAllowedError" not in refused and "not inside an allowed download directory" not in refused:
        raise SystemExit("the adapter served a file outside the download directory")
    print("the original backup file is intact:", (BACKUP / name).is_file())
    print("G4 OK")


asyncio.run(main())
PY

section "the proof of the DEV service is complete"
