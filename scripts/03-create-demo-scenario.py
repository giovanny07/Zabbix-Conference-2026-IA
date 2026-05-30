#!/usr/bin/env python3
"""Create the reproducible Imagunet Zabbix AI lab scenario."""

import argparse
import json
import pathlib
import sys
import urllib.request


ITEM_KEY = "imagunet.ai.lab.demo.status"
ITEM_NAME = "Imagunet AI Lab demo status"
TRIGGER_NAME = "Imagunet AI Lab: Payment latency detected"
ACTION_NAME = "Imagunet AI ACK - Ollama Lab"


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


def first_or_none(items):
    return items[0] if items else None


def ensure_host(api_url, token, host_name, group_name):
    host = first_or_none(api_call(api_url, token, "host.get", {
        "output": ["hostid", "host", "name"],
        "filter": {"host": [host_name]},
    }))
    if host:
        return host

    group = first_or_none(api_call(api_url, token, "hostgroup.get", {
        "output": ["groupid", "name"],
        "filter": {"name": [group_name]},
    }))
    if not group:
        groupid = api_call(api_url, token, "hostgroup.create", {"name": group_name})["groupids"][0]
    else:
        groupid = group["groupid"]

    hostid = api_call(api_url, token, "host.create", {
        "host": host_name,
        "name": host_name,
        "groups": [{"groupid": groupid}],
    })["hostids"][0]
    return {"hostid": hostid, "host": host_name, "name": host_name}


def ensure_item(api_url, token, hostid):
    item = first_or_none(api_call(api_url, token, "item.get", {
        "output": ["itemid", "name", "key_"],
        "hostids": [hostid],
        "filter": {"key_": ITEM_KEY},
    }))
    if item:
        return item["itemid"]

    return api_call(api_url, token, "item.create", {
        "hostid": hostid,
        "name": ITEM_NAME,
        "key_": ITEM_KEY,
        "type": 2,
        "value_type": 3,
        "delay": "0",
        "description": "Synthetic trapper item for the Imagunet Zabbix AI/Ollama lab. Send 1 to open the problem and 0 to recover.",
        "tags": [
            {"tag": "component", "value": "imagunet-ai-lab"},
            {"tag": "application", "value": "payment"},
        ],
    })["itemids"][0]


def ensure_trigger(api_url, token, host_name, hostid):
    tags = [
        {"tag": "ai", "value": "ollama"},
        {"tag": "ai_lab", "value": "candidate"},
        {"tag": "ai_lab_role", "value": "primary-demo"},
        {"tag": "Component", "value": "Banking"},
        {"tag": "Environment", "value": "Lab"},
        {"tag": "Application", "value": "Payment"},
    ]
    trigger = first_or_none(api_call(api_url, token, "trigger.get", {
        "output": ["triggerid", "description"],
        "hostids": [hostid],
        "filter": {"description": TRIGGER_NAME},
        "selectTags": "extend",
    }))
    if trigger:
        api_call(api_url, token, "trigger.update", {
            "triggerid": trigger["triggerid"],
            "priority": 4,
            "status": 0,
            "tags": tags,
        })
        return trigger["triggerid"]

    return api_call(api_url, token, "trigger.create", {
        "description": TRIGGER_NAME,
        "expression": f"last(/{host_name}/{ITEM_KEY})=1",
        "priority": 4,
        "manual_close": 1,
        "tags": tags,
    })["triggerids"][0]


def ensure_user_media(api_url, token, userid, mediatypeid):
    user = api_call(api_url, token, "user.get", {
        "output": ["userid", "username"],
        "userids": [userid],
        "selectMedias": "extend",
    })[0]
    medias = [
        {
            "mediaid": media["mediaid"],
            "mediatypeid": media["mediatypeid"],
            "sendto": media["sendto"],
            "active": media["active"],
            "severity": media["severity"],
            "period": media["period"],
        }
        for media in user.get("medias", [])
    ]
    if any(media["mediatypeid"] == mediatypeid and media["active"] == "0" for media in medias):
        return
    medias.append({
        "mediatypeid": mediatypeid,
        "sendto": "imagunet-ai-ack",
        "active": 0,
        "severity": 63,
        "period": "1-7,00:00-24:00",
    })
    api_call(api_url, token, "user.update", {
        "userid": userid,
        "medias": medias,
    })


def ensure_action(api_url, token, triggerid, userid, mediatypeid):
    action = first_or_none(api_call(api_url, token, "action.get", {
        "output": ["actionid", "name"],
        "filter": {"name": [ACTION_NAME]},
    }))
    payload = {
        "name": ACTION_NAME,
        "eventsource": 0,
        "status": 0,
        "esc_period": "1h",
        "filter": {
            "evaltype": 1,
            "conditions": [
                {
                    "conditiontype": 26,
                    "operator": 0,
                    "value": "ollama",
                    "value2": "ai",
                },
                {
                    "conditiontype": 26,
                    "operator": 0,
                    "value": "primary-demo",
                    "value2": "ai_lab_role",
                }
            ],
        },
        "operations": [
            {
                "operationtype": 0,
                "esc_step_from": 1,
                "esc_step_to": 1,
                "opmessage_usr": [{"userid": userid}],
                "opmessage": {
                    "default_msg": 1,
                    "mediatypeid": mediatypeid,
                },
            }
        ],
    }
    if action:
        payload["actionid"] = action["actionid"]
        api_call(api_url, token, "action.update", payload)
        return action["actionid"]
    return api_call(api_url, token, "action.create", payload)["actionids"][0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--zabbix-url", default="http://192.168.0.1")
    parser.add_argument("--token")
    parser.add_argument("--token-file")
    parser.add_argument("--host", default="Imagunet AI Lab")
    parser.add_argument("--host-group", default="Imagunet Labs")
    parser.add_argument("--admin-userid", default="16")
    parser.add_argument("--mediatype-name", default="Imagunet Zabbix AI - Ollama ACK")
    args = parser.parse_args()

    token = read_token(args)
    mediatype = first_or_none(api_call(args.zabbix_url, token, "mediatype.get", {
        "output": ["mediatypeid", "name"],
        "filter": {"name": [args.mediatype_name]},
    }))
    if not mediatype:
        sys.exit(f"Media type not found: {args.mediatype_name}. Run 02-import-zabbix-ai-mediatype.py first.")

    host = ensure_host(args.zabbix_url, token, args.host, args.host_group)
    itemid = ensure_item(args.zabbix_url, token, host["hostid"])
    triggerid = ensure_trigger(args.zabbix_url, token, host["host"], host["hostid"])
    ensure_user_media(args.zabbix_url, token, args.admin_userid, mediatype["mediatypeid"])
    actionid = ensure_action(args.zabbix_url, token, triggerid, args.admin_userid, mediatype["mediatypeid"])

    print(json.dumps({
        "hostid": host["hostid"],
        "host": host["host"],
        "itemid": itemid,
        "triggerid": triggerid,
        "actionid": actionid,
        "mediatypeid": mediatype["mediatypeid"],
        "send_problem": f'zabbix_sender -z 127.0.0.1 -s "{host["host"]}" -k {ITEM_KEY} -o 1',
        "send_recovery": f'zabbix_sender -z 127.0.0.1 -s "{host["host"]}" -k {ITEM_KEY} -o 0',
    }, indent=2))


if __name__ == "__main__":
    main()
