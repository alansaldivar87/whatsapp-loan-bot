#!/usr/bin/env python3
"""Drive the loanbot over HTTP and print the WhatsApp conversation it produces.

This is the offline demo: point it at a running app started with
``WHATSAPP_PROVIDER=console`` (see the header of this file / README) and it will
POST a full admin conversation to ``/webhook`` — exactly the Meta Cloud API
webhook shape the real number will send — then read the bot's replies back from
the console provider's transcript file and print them as a chat.

Every webhook POST is signed with ``META_APP_SECRET`` from ``.env`` (when set), the
same ``X-Hub-Signature-256`` the real Meta sends — otherwise the app rejects it.

The console demo registers two fictional loans and exercises the schedule, payoff,
manual reminder, daily scan, and unknown-sender response. Start the console service
first, then run this script from the repository root.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
DEFAULT_OUTBOX = ROOT / "demo_outbox.jsonl"
DEFAULT_BASE_URL = "http://127.0.0.1:8020"

# Cosmetic placeholders — the console provider never contacts Meta, so these IDs
# only need to look like the real webhook fields, not be real.
WABA_ID = "DEMO_WABA"
PHONE_NUMBER_ID = "DEMO_PHONE_ID"
STRANGER = "12025550199"  # fictional, outside the demo allowlist


def read_env(path: pathlib.Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.split(" #")[0].strip().strip('"').strip("'")
    return values


def post(
    url: str,
    payload: dict[str, object],
    headers: dict[str, str],
    secret: str = "",
) -> dict[str, object]:
    data = json.dumps(payload).encode()
    request = urllib.request.Request(url, data=data, method="POST")
    request.add_header("Content-Type", "application/json")
    if secret:
        # The webhook validates X-Hub-Signature-256 whenever META_APP_SECRET is set,
        # even on the console provider. Sign exactly the bytes we send, like Meta does.
        digest = hmac.new(secret.encode(), data, hashlib.sha256).hexdigest()
        request.add_header("X-Hub-Signature-256", f"sha256={digest}")
    for key, value in headers.items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=15) as resp:
            body = resp.read().decode(errors="replace")
    except urllib.error.HTTPError as exc:
        return {"_http_error": exc.code, "_body": exc.read().decode(errors="replace")}
    except urllib.error.URLError as exc:
        return {"_conn_error": str(exc.reason)}
    try:
        return json.loads(body)  # type: ignore[no-any-return]
    except ValueError:
        return {"_raw": body}


def get(url: str) -> dict[str, object]:
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            return json.loads(resp.read())  # type: ignore[no-any-return]
    except (urllib.error.URLError, ValueError) as exc:
        return {"_error": str(exc)}


def meta_inbound(from_number: str, text: str, name: str) -> dict[str, object]:
    """Build one Meta Cloud API 'messages' webhook, as the real number would send."""
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": WABA_ID,
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": from_number,
                                "phone_number_id": PHONE_NUMBER_ID,
                            },
                            "contacts": [
                                {"profile": {"name": name}, "wa_id": from_number}
                            ],
                            "messages": [
                                {
                                    "from": from_number,
                                    "id": f"wamid.demo.{int(time.time() * 1000)}",
                                    "timestamp": str(int(time.time())),
                                    "type": "text",
                                    "text": {"body": text},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


class Transcript:
    """Tails the console provider's outbox file to recover the bot's replies."""

    def __init__(self, path: pathlib.Path) -> None:
        self._path = path
        self._offset = 0

    def reset(self) -> None:
        self._offset = self._path.stat().st_size if self._path.exists() else 0

    def new_lines(self) -> list[dict[str, str]]:
        if not self._path.exists():
            return []
        with self._path.open("r", encoding="utf-8") as fh:
            fh.seek(self._offset)
            chunk = fh.read()
            self._offset = fh.tell()
        out: list[dict[str, str]] = []
        for line in chunk.splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
        return out


def _print_replies(transcript: Transcript) -> None:
    for msg in transcript.new_lines():
        to = msg.get("to", "?")
        body = msg.get("text", "")
        first, *rest = body.split("\n")
        print(f"     🤖 bot → {to}:  {first}")
        for extra in rest:
            print(f"                     {extra}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Run a fictional conversation on the console provider.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--outbox")
    args = parser.parse_args()
    env = {**read_env(ENV_PATH), **os.environ}
    health = get(f"{args.base_url}/health")
    if health.get("provider") != "console" or health.get("status") != "ok":
        print("Start a healthy console instance before running the demo.")
        return 1
    admins = [p.strip() for p in env.get("ADMIN_PHONES", "").split(",") if p.strip()]
    if not admins or not env.get("ADMIN_TOKEN"):
        print("Set ADMIN_PHONES and ADMIN_TOKEN in the console settings.")
        return 1
    admin = "".join(ch for ch in admins[0] if ch.isdigit())
    transcript = Transcript(pathlib.Path(args.outbox or env.get("CONSOLE_OUTBOX_PATH") or DEFAULT_OUTBOX))
    transcript.reset()
    webhook_url = f"{args.base_url}/webhook"
    today = datetime.now(ZoneInfo(env.get("TIMEZONE", "America/Mexico_City"))).date()
    lead = int(env.get("PRE_DUE_DAYS", "3"))
    conversation = [
        "menu", "new", "Demo North", "+12025550101", "3500", "ok", "4", "every 15 days",
        (today + timedelta(days=lead)).isoformat(), "yes", "schedule Demo North",
        "new", "Demo South", "+12025550102", "1200", "0", "ok", today.isoformat(),
        "yes", "list", "remind Demo South", "paid Demo South", "yes", "list",
    ]
    print("Offline loan demo")
    for text in conversation:
        print(f"\nLender → {text}")
        reply = post(webhook_url, meta_inbound(admin, text, "Demo Lender"), {},
                     env.get("META_APP_SECRET", ""))
        if reply.get("ok") is not True:
            print("The local webhook did not accept the demo message.")
            return 1
        _print_replies(transcript)
    for run in (1, 2):
        summary = post(f"{args.base_url}/admin/run-reminders", {},
                       {"X-Admin-Token": env["ADMIN_TOKEN"]})
        print(f"Reminder scan {run}: {summary}")
        if "sent" not in summary or summary.get("failed") or (run == 2 and summary["sent"] != 0):
            return 1
        _print_replies(transcript)
    result = post(webhook_url, meta_inbound(STRANGER, "hello", "Demo Visitor"), {},
                  env.get("META_APP_SECRET", ""))
    _print_replies(transcript)
    return 0 if result.get("ok") is True else 1


if __name__ == "__main__":
    sys.exit(main())
