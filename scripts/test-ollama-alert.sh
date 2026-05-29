#!/usr/bin/env bash
set -euo pipefail

# Imagunet - quick Ollama API smoke test for the Zabbix AI lab.

OLLAMA_URL="${OLLAMA_URL:-http://192.168.0.1:11434}"
MODEL="${MODEL:-qwen2.5:0.5b}"

export PROMPT='Eres un asistente SRE para Zabbix. Resume una alerta de CPU alta en espanol con: causa probable, diagnostico y solucion. Host demo-zabbix, load average alto, memoria con swap.'

python3 -c 'import json, os; print(json.dumps({
  "model": os.environ.get("MODEL", "qwen2.5:0.5b"),
  "prompt": os.environ["PROMPT"],
  "stream": False,
  "options": {"temperature": 0.2, "num_predict": 300}
}))' |
curl -fsS "${OLLAMA_URL%/}/api/generate" \
  -H 'Content-Type: application/json' \
  -d @- |
python3 -c 'import json,sys; print(json.load(sys.stdin).get("response","").strip())'
