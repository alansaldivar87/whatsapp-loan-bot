#!/usr/bin/env python3
"""Create, list, and delete utility templates on the configured WhatsApp Business account."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

from meta_smoke import ENV_PATH, ROOT, explain, graph, read_env

DEFAULT_NAMES = {
    "pre_due": "recordatorio_previo",
    "due": "recordatorio_hoy",
    "overdue": "recordatorio_vencido",
    "update": "actualizacion_cuenta",
}


def fetch_templates(base: str, token: str, account: str) -> list[dict[str, str]]:
    templates = []
    params = {"fields": "name,status,language,category", "limit": "100"}
    while True:
        query = urllib.parse.urlencode(params)
        result = graph(f"{base}/{account}/message_templates?{query}", token)
        if "error" in result:
            raise ValueError(explain(result, token))
        templates.extend(result.get("data", []))
        paging = result.get("paging", {})
        if not paging.get("next"):
            return templates
        after = paging.get("cursors", {}).get("after")
        if not after or after == params.get("after"):
            raise ValueError("The provider returned an invalid pagination cursor.")
        params["after"] = after


def create(base: str, token: str, account: str, env: dict[str, str], language: str) -> int:
    entries = fetch_templates(base, token, account)
    existing = {(entry["name"], entry["language"]) for entry in entries}
    catalog = ROOT / "app" / "src" / "loanbot" / f"messages_{language.lower()}.json"
    messages = json.loads(catalog.read_text(encoding="utf-8"))
    due = "2030-08-05" if language == "en_US" else "05/08/2030"
    failures = 0
    for key, default in DEFAULT_NAMES.items():
        name = env.get("META_TEMPLATE_" + key.upper()) or default
        if (name, language) in existing:
            print(f"Already registered: {name} ({language})")
            continue
        examples = ["Demo", "$550 MXN", due]
        if key == "update":
            examples = ["Demo", messages["param_approved"].format(amount="$275 MXN"), "$275 MXN"]
        payload = {
            "name": name,
            "language": language,
            "category": "UTILITY",
            "components": [{"type": "BODY", "text": messages[f"template_{key}"],
                            "example": {"body_text": [examples]}}],
        }
        result = graph(f"{base}/{account}/message_templates", token, payload)
        if "error" in result:
            print(f"Failed: {name} ({language}): {explain(result, token)}")
            failures += 1
        else:
            print(f"Submitted: {name} ({language}), status {result.get('status', 'PENDING')}")
    return int(failures > 0)


def delete(base: str, token: str, account: str, name: str) -> int:
    query = urllib.parse.urlencode({"name": name})
    request = urllib.request.Request(f"{base}/{account}/message_templates?{query}",
                                     method="DELETE", headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        print(f"Template deletion failed (HTTP {exc.code}).")
        return 1
    return 0 if result.get("success") else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list", help="show templates and approval by language")
    submit = commands.add_parser("create", help="submit any missing language variants")
    submit.add_argument("--language", choices=["en_US", "es_MX"])
    remove = commands.add_parser("delete", help="delete all language variants with this name")
    remove.add_argument("name")
    args = parser.parse_args()
    env = read_env(ENV_PATH)
    token, account = env.get("META_ACCESS_TOKEN"), env.get("META_WABA_ID")
    if not token or not account:
        parser.error("Set META_ACCESS_TOKEN and META_WABA_ID in .env.")
    base = "https://graph.facebook.com/" + env.get("META_API_VERSION", "v25.0")
    try:
        if args.action == "create":
            language = args.language or env.get("BOT_LANGUAGE", "en_US")
            if language not in {"en_US", "es_MX"}:
                parser.error("BOT_LANGUAGE must be en_US or es_MX.")
            return create(base, token, account, env, language)
        if args.action == "delete":
            return delete(base, token, account, args.name)
        for entry in fetch_templates(base, token, account):
            print(entry["name"], entry["language"], entry.get("category", ""), entry["status"])
    except (ValueError, OSError) as exc:
        print(str(exc))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
