#!/usr/bin/env python3
"""Create or update the Imagunet Zabbix AI Ollama media type."""

import argparse
import json
import pathlib
import sys
import urllib.request


MEDIA_TYPE_NAME = "Imagunet Zabbix AI - Ollama ACK"
ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]


def api_call(api_url, token, method, params):
    payload = json.dumps({
        "jsonrpc": "2.0",
        "method": method,
        "params": params,
        "id": 1,
    }).encode()

    request = urllib.request.Request(
        api_url.rstrip("/") + "/api_jsonrpc.php",
        data=payload,
        headers={
            "Content-Type": "application/json-rpc",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode())

    if "error" in result:
        raise RuntimeError(f"{method} failed: {result['error']}")

    return result["result"]


def read_token(args):
    if args.token:
        return args.token.strip()
    if args.token_file:
        return pathlib.Path(args.token_file).read_text().strip()
    sys.exit("Provide --token or --token-file.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--zabbix-url", default="http://192.168.0.1")
    parser.add_argument("--ollama-url", default="http://192.168.0.1:11434")
    parser.add_argument("--model", default="qwen2.5:0.5b")
    parser.add_argument("--token")
    parser.add_argument("--token-file")
    parser.add_argument("--script", default=str(ROOT_DIR / "media-types" / "zabbix-ai-ollama-ack.js"))
    args = parser.parse_args()

    token = read_token(args)
    script = pathlib.Path(args.script).read_text()

    existing = api_call(args.zabbix_url, token, "mediatype.get", {
        "output": ["mediatypeid", "name"],
        "filter": {"name": [MEDIA_TYPE_NAME]},
    })

    params = [
        {"name": "zabbix_url", "value": args.zabbix_url.rstrip("/")},
        {"name": "zabbix_token", "value": token},
        {"name": "ollama_url", "value": args.ollama_url.rstrip("/")},
        {"name": "ollama_model", "value": args.model},
        {"name": "temperature", "value": "0.2"},
        {"name": "num_predict", "value": "450"},
        {"name": "max_ack_chars", "value": "3500"},
        {"name": "event_id", "value": "{EVENT.ID}"},
        {"name": "event_name", "value": "{EVENT.NAME}"},
        {"name": "event_severity", "value": "{EVENT.SEVERITY}"},
        {"name": "event_opdata", "value": "{EVENT.OPDATA}"},
        {"name": "event_tags", "value": "{EVENT.TAGSJSON}"},
        {"name": "trigger_description", "value": "{TRIGGER.DESCRIPTION}"},
        {"name": "host_name", "value": "{HOST.NAME}"},
    ]

    message_templates = [
        {
            "eventsource": 0,
            "recovery": 0,
            "subject": "Imagunet AI analysis: {EVENT.NAME}",
            "message": "Event: {EVENT.NAME}\nHost: {HOST.NAME}\nSeverity: {EVENT.SEVERITY}\nOpdata: {EVENT.OPDATA}",
        }
    ]

    payload = {
        "type": 4,
        "name": MEDIA_TYPE_NAME,
        "status": 0,
        "maxsessions": 1,
        "maxattempts": 1,
        "attempt_interval": "10s",
        "message_format": 1,
        "timeout": "60s",
        "script": script,
        "description": "Imagunet local Ollama webhook: analyzes a Zabbix problem and acknowledges the event with diagnostic guidance.",
        "parameters": params,
        "message_templates": message_templates,
    }

    if existing:
        mediatypeid = existing[0]["mediatypeid"]
        payload["mediatypeid"] = mediatypeid
        api_call(args.zabbix_url, token, "mediatype.update", payload)
        print(f"Updated media type: {MEDIA_TYPE_NAME} ({mediatypeid})")
    else:
        result = api_call(args.zabbix_url, token, "mediatype.create", payload)
        mediatypeid = result["mediatypeids"][0]
        print(f"Created media type: {MEDIA_TYPE_NAME} ({mediatypeid})")

    print(mediatypeid)


if __name__ == "__main__":
    main()
