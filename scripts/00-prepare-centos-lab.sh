#!/usr/bin/env bash
set -euo pipefail

# Imagunet - Zabbix Conference 2026 IA
# Prepares CentOS Stream based Zabbix training instances for the AI lab.

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root." >&2
  exit 1
fi

echo "==> Installing required packages"
dnf install -y git zstd curl python3

if [[ -f /usr/share/containers/systemd/postgresdb.container && -f /training/postgres/data/PG_VERSION ]]; then
  pg_version="$(cat /training/postgres/data/PG_VERSION)"
  if grep -q 'docker.io/library/postgres:latest' /usr/share/containers/systemd/postgresdb.container \
      && [[ "$pg_version" =~ ^[0-9]+$ ]]; then
    echo "==> Fixing postgresdb.container image to postgres:${pg_version}"
    cp -a /usr/share/containers/systemd/postgresdb.container \
      "/root/postgresdb.container.bak.$(date +%Y%m%d%H%M%S)"
    sed -i "s#docker.io/library/postgres:latest#docker.io/library/postgres:${pg_version}#" \
      /usr/share/containers/systemd/postgresdb.container
    systemctl daemon-reload
    systemctl restart postgresdb.service || true
  fi
fi

echo "==> Current failed units"
systemctl --failed --no-pager || true

if [[ "${FIX_ZABBIX_HA:-0}" == "1" ]]; then
  echo "==> Resetting Zabbix HA node registry"
  podman exec zabbix-server-node-1 sh -lc \
    'mysql --ssl=0 -hmysqldb.example.com -uzabbix -p"round!Brick23" zabbix -e "delete from ha_node;"'
  systemctl restart zabbix-server-1.service zabbix-server-2.service zabbix-server-3.service
  sleep 25
  podman exec zabbix-server-node-1 sh -lc \
    'mysql --ssl=0 -hmysqldb.example.com -uzabbix -p"round!Brick23" zabbix -e "select name,status,address,port,lastaccess from ha_node order by name;"'
fi

echo "==> Preflight complete"
