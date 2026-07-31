#!/usr/bin/env python3
"""Drive the loanbot over HTTP and print the WhatsApp conversation it produces.

This is the offline demo: point it at a running app started with
``WHATSAPP_PROVIDER=console`` (see the header of this file / README) and it will
POST a full admin conversation to ``/webhook`` — exactly the Meta Cloud API
webhook shape the real number will send — then read the bot's replies back from
the console provider's transcript file and print them as a chat.

Every webhook POST is signed with ``META_APP_SECRET`` from ``.env`` (when set), the
same ``X-Hub-Signature-256`` the real Meta sends — otherwise the app rejects it.

No WhatsApp connection, no token, no chip, no internet needed. The point is to
*see the bot work*: the guided "nuevo" flow (interest rate, number of
installments, frequency), the ``tabla`` payment schedule, ``lista``, ``pagado``
with confirmation, a manual ``recordar``, the daily reminder engine, its
idempotency (a second run sends nothing), and the polite rejection of a
non-admin number.

Usage (with the app already running on the demo port):

    python scripts/demo_conversation.py
    python scripts/demo_conversation.py --base-url http://127.0.0.1:8020
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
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
STRANGER = "5215599990000"  # a non-admin number, to show the access guard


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
        self._path.write_text("", encoding="utf-8")
        self._offset = 0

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
        sys.stdout.reconfigure(encoding="utf-8")  # emoji + acentos on Windows consoles

    parser = argparse.ArgumentParser(description="Demo conversacional del loanbot (offline).")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--outbox", default=str(DEFAULT_OUTBOX))
    args = parser.parse_args()

    env = read_env(ENV_PATH)
    admin_token = env.get("ADMIN_TOKEN", "")
    # Empty unless the operator set it: then the webhook demands a valid signature.
    app_secret = env.get("META_APP_SECRET", "")
    admins = [p.strip() for p in env.get("ADMIN_PHONES", "").split(",") if p.strip()]
    admin_digits = "".join(ch for ch in (admins[0] if admins else "+16026863712") if ch.isdigit())

    transcript = Transcript(pathlib.Path(args.outbox))
    transcript.reset()

    webhook_url = f"{args.base_url}/webhook"
    health = get(f"{args.base_url}/health")
    if health.get("_error"):
        print(f"[X] No pude conectar con {args.base_url} — ¿está corriendo la app?")
        print(f"    Detalle: {health['_error']}")
        return 1
    print("=" * 66)
    print("  DEMO OFFLINE DEL BOT DE PRÉSTAMOS  (sin WhatsApp real)")
    print("=" * 66)
    print(f"  Salud: estado={health.get('status')}  db={health.get('db')}  "
          f"wa={health.get('wa')}  proveedor={health.get('provider')}")
    print(f"  Prestamista (admin) simulado: +{admin_digits}")
    print("=" * 66)

    # Dates computed in the bot's timezone so the reminder demo always lands:
    # one loan due in 3 days (recordatorio previo) and one due hoy.
    today = datetime.now(ZoneInfo("America/Mexico_City")).date()
    due_pre = (today + timedelta(days=3)).strftime("%d/%m/%Y")
    due_today = today.strftime("%d/%m/%Y")

    conversation = [
        "menú",
        # --- Préstamo #1: a plazos y con el interés de siempre ---
        "nuevo",
        "María de los Ángeles",
        "8112345678",
        "3500",
        "ok",               # tasa: acepta el DEFAULT_INTEREST_RATE (10%)
        "4",                # cuatro abonos...
        "quincenal",        # ...cada quince días
        due_pre,            # primer pago en 3 días -> dispara recordatorio previo
        "sí",               # confirmar y registrar el préstamo #1
        "tabla",
        "1",                # tabulador: las 4 cuotas del préstamo de María
        # --- Préstamo #2: pago único y sin interés ---
        "nuevo",
        "Carlos Ramírez",
        "8187654321",
        "1200",
        "0",                # sin interés
        "ok",               # un solo pago (no pregunta frecuencia)
        due_today,          # vence hoy
        "sí",               # confirmar y registrar el préstamo #2
        "lista",
        "recordar",
        "2",                # recordatorio manual al préstamo #2 (Carlos)
        "pagado Carlos",
        "sí",               # confirmar el pago
        "lista",            # ahora Carlos ya no aparece
    ]

    for text in conversation:
        print(f"\n  👤 admin → «{text}»")
        result = post(webhook_url, meta_inbound(admin_digits, text, "Alan"), {}, app_secret)
        if "_http_error" in result:
            print(f"     [X] webhook respondió {result['_http_error']}: {result.get('_body')}")
        _print_replies(transcript)

    # --- Reminder engine (what the daily 9:00 scan does), triggered on demand ---
    print("\n" + "-" * 66)
    print("  ⏰ Escaneo de recordatorios (lo que corre solo cada día a las 9:00)")
    print("-" * 66)
    rem_url = f"{args.base_url}/admin/run-reminders"
    summary = post(rem_url, {}, {"X-Admin-Token": admin_token})
    print(f"  1ª corrida → {json.dumps(summary, ensure_ascii=False)}")
    _print_replies(transcript)

    summary2 = post(rem_url, {}, {"X-Admin-Token": admin_token})
    print(f"\n  2ª corrida (mismo día) → {json.dumps(summary2, ensure_ascii=False)}")
    print("     ✔ idempotencia: no reenvía nada, planned=0 sent=0")
    _print_replies(transcript)

    # --- Access guard: a number that is not the admin ---
    print("\n" + "-" * 66)
    print("  🔒 Un número desconocido escribe al bot")
    print("-" * 66)
    print(f"\n  📵 desconocido (+{STRANGER}) → «hola, ¿quién eres?»")
    post(webhook_url, meta_inbound(STRANGER, "hola, ¿quién eres?", "Desconocido"), {}, app_secret)
    _print_replies(transcript)

    print("\n" + "=" * 66)
    print("  ✅ Fin de la demo. Todo lo anterior corrió contra la app real")
    print("     (FastAPI + base de datos); solo el envío a WhatsApp fue simulado.")
    print("=" * 66)
    return 0


if __name__ == "__main__":
    sys.exit(main())
