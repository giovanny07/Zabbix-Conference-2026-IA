#!/usr/bin/env bash
set -euo pipefail

# Imagunet - Zabbix Conference 2026 IA
# Installs Ollama locally and exposes it only on the lab host/container network.

MODEL="${MODEL:-qwen2.5:0.5b}"
OLLAMA_BIND="${OLLAMA_BIND:-192.168.0.1:11434}"
OLLAMA_KEEP_ALIVE="${OLLAMA_KEEP_ALIVE:-2m}"
OLLAMA_NUM_PARALLEL="${OLLAMA_NUM_PARALLEL:-1}"
OLLAMA_MAX_LOADED_MODELS="${OLLAMA_MAX_LOADED_MODELS:-1}"
INSTALL_URL="${INSTALL_URL:-https://ollama.com/install.sh}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root." >&2
  exit 1
fi

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

need_cmd curl
need_cmd python3
need_cmd systemctl
need_cmd zstd

echo "==> Installing or updating Ollama"
tmp_install="$(mktemp)"
trap 'rm -f "$tmp_install"' EXIT
curl -fsSL "$INSTALL_URL" -o "$tmp_install"
sh "$tmp_install"

echo "==> Configuring Ollama systemd override"
install -d -m 0755 /etc/systemd/system/ollama.service.d
cat >/etc/systemd/system/ollama.service.d/zabbix-ai.conf <<EOF
[Service]
Environment="OLLAMA_HOST=${OLLAMA_BIND}"
Environment="OLLAMA_KEEP_ALIVE=${OLLAMA_KEEP_ALIVE}"
Environment="OLLAMA_NUM_PARALLEL=${OLLAMA_NUM_PARALLEL}"
Environment="OLLAMA_MAX_LOADED_MODELS=${OLLAMA_MAX_LOADED_MODELS}"
EOF

systemctl daemon-reload
systemctl enable --now ollama
systemctl restart ollama

echo "==> Waiting for Ollama API at http://${OLLAMA_BIND}"
for _ in {1..60}; do
  if curl -fsS "http://${OLLAMA_BIND}/api/tags" >/dev/null; then
    break
  fi
  sleep 1
done
curl -fsS "http://${OLLAMA_BIND}/api/tags" >/dev/null

echo "==> Pulling model: ${MODEL}"
OLLAMA_HOST="http://${OLLAMA_BIND}" ollama pull "$MODEL"

echo "==> Installing local alert analysis helper"
install -d -m 0755 /usr/local/libexec/imagunet-zabbix-ai
cat >/usr/local/libexec/imagunet-zabbix-ai/analyze-alert.sh <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

OLLAMA_URL="${OLLAMA_URL:-http://192.168.0.1:11434}"
MODEL="${MODEL:-qwen2.5:0.5b}"

event_name="${1:-Evento Zabbix sin titulo}"
severity="${2:-unknown}"
host="${3:-unknown}"
problem="${4:-}"
opdata="${5:-}"

prompt=$(cat <<PROMPT
Eres un asistente SRE para Zabbix. Responde en espanol, con tono breve y operativo.

Analiza esta alerta:
- Evento: ${event_name}
- Severidad: ${severity}
- Host: ${host}
- Detalles: ${problem}
- Operational data: ${opdata}

Devuelve exactamente estas secciones:
1. Que puede estar sucediendo
2. Pasos de diagnostico
3. Posible solucion
4. Riesgo si se ignora

No inventes datos que no esten en la alerta. Si falta contexto, dilo y sugiere que revisar.
PROMPT
)

json_payload=$(
  python3 -c 'import json, os, sys; print(json.dumps({
    "model": os.environ.get("MODEL", "qwen2.5:0.5b"),
    "prompt": sys.stdin.read(),
    "stream": False,
    "options": {
      "temperature": 0.2,
      "num_predict": 450
    }
  }))' <<<"$prompt"
)

curl -fsS "${OLLAMA_URL%/}/api/generate" \
  -H 'Content-Type: application/json' \
  -d "$json_payload" |
python3 -c 'import json,sys; print(json.load(sys.stdin).get("response","").strip())'
EOF
chmod 0755 /usr/local/libexec/imagunet-zabbix-ai/analyze-alert.sh

echo "==> Smoke test"
OLLAMA_URL="http://${OLLAMA_BIND}" MODEL="$MODEL" \
  /usr/local/libexec/imagunet-zabbix-ai/analyze-alert.sh \
  "CPU utilization is high" \
  "High" \
  "demo-zabbix" \
  "CPU utilization above 90% for 5 minutes" \
  "load average elevated"

cat <<EOF

Ollama is ready.
Ollama URL for Zabbix: http://${OLLAMA_BIND}
Default model: ${MODEL}
Helper: /usr/local/libexec/imagunet-zabbix-ai/analyze-alert.sh
EOF
