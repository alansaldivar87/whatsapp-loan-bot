#!/usr/bin/env python3
"""Inspect a configured Meta integration or send an explicit test message."""

from __future__ import annotations

import argparse
import sys
import urllib.parse
from datetime import UTC, datetime

from meta_smoke import ENV_PATH, explain, graph, read_env


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("token", help="inspect token type, validity, expiry, and scopes")
    commands.add_parser("number", aliases=["numero"], help="list configured business senders")
    commands.add_parser("webhook", help="inspect app subscriptions and callback fields")
    send = commands.add_parser("send", aliases=["enviar"], help="send a real test message")
    send.add_argument("--to", "--a", required=True, help="recipient in international format")
    kind = send.add_mutually_exclusive_group()
    kind.add_argument("--text", "--texto")
    kind.add_argument("--template", "--plantilla")
    send.add_argument("--params", help="comma-separated template body parameters")
    send.add_argument("--language", "--idioma", help="approved template language")
    args = parser.parse_args()
    env = read_env(ENV_PATH)
    token = env.get("META_ACCESS_TOKEN", "")
    if not token:
        parser.error("Set META_ACCESS_TOKEN in .env.")
    base = "https://graph.facebook.com/" + env.get("META_API_VERSION", "v25.0")
    account = env.get("META_WABA_ID", "")
    sender = env.get("META_PHONE_NUMBER_ID", "")

    def request(path: str, payload: dict[str, object] | None = None,
                credential: str = token) -> dict:
        result = graph(f"{base}/{path}", credential, payload)
        if "error" in result:
            msg = explain(result, credential)
            if env.get("META_APP_SECRET"):
                msg = msg.replace(env["META_APP_SECRET"], "<redacted>")
            raise ValueError(msg)
        return result

    try:
        if args.action == "token":
            query = urllib.parse.urlencode({"input_token": token})
            info = request(f"debug_token?{query}").get("data", {})
            expires = info.get("expires_at")
            expiry = datetime.fromtimestamp(expires, UTC).isoformat() if expires else "no expiry reported"
            print(f"Type: {info.get('type')}. Valid: {info.get('is_valid')}. Expiry: {expiry}.")
            print("Scopes:", ", ".join(info.get("scopes", [])))
            return int(not info.get("is_valid") or info.get("type") != "SYSTEM_USER")
        if args.action == "webhook":
            if not account:
                parser.error("Set META_WABA_ID in .env.")
            apps = request(f"{account}/subscribed_apps").get("data", [])
            print(f"Subscribed apps: {len(apps)}")
            app_id, secret = env.get("META_APP_ID"), env.get("META_APP_SECRET")
            if not app_id or not secret:
                print("Set META_APP_ID and META_APP_SECRET to inspect callback fields.")
                return int(not apps)
            subs = request(f"{app_id}/subscriptions", credential=f"{app_id}|{secret}").get("data", [])
            found = False
            for sub in subs:
                fields = [f["name"] for f in sub.get("fields", [])]
                print(sub.get("object"), sub.get("callback_url"), ", ".join(fields))
                found |= sub.get("active", False) and "messages" in fields
            return int(not apps or not found)
        if not sender:
            parser.error("Set META_PHONE_NUMBER_ID in .env.")
        if args.action in {"number", "numero"}:
            fields = "display_phone_number,verified_name,quality_rating"
            info = request(f"{sender}?fields={fields}")
            print("Configured sender:", *(info.get(k, "") for k in fields.split(",")))
            if account:
                for row in request(f"{account}/phone_numbers?fields={fields}").get("data", []):
                    print(*(row.get(k, "") for k in fields.split(",")))
            return 0
        recipient = "".join(ch for ch in args.to if ch.isdigit())
        if not 10 <= len(recipient) <= 15:
            parser.error("Supply an international recipient number with --to.")
        payload = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": recipient}
        if args.text:
            payload.update(type="text", text={"body": args.text})
        else:
            name = args.template or "hello_world"
            language = args.language or ("en_US" if name == "hello_world" else env.get("BOT_LANGUAGE", "en_US"))
            template = {"name": name, "language": {"code": language}}
            if args.params:
                template["components"] = [{"type": "body", "parameters": [
                    {"type": "text", "text": p.strip()} for p in args.params.split(",")]}]
            payload.update(type="template", template=template)
        request(f"{sender}/messages", payload)
        print("Meta accepted the message. Check delivery separately.")
        return 0
    except ValueError as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
