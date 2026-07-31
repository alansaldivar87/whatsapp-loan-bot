#!/usr/bin/env python3
"""One-shot check that the Meta Cloud API credentials in .env actually work.

Run it right after pasting a fresh META_ACCESS_TOKEN into .env. It:

1. validates the token against the phone number (Graph GET), so a bad token is
   reported as a bad token instead of a mysterious failed send;
2. sends the ``hello_world`` template to the admin phone — a template, not free
   text, because outside a 24-hour window Meta silently rejects free-form
   messages (error 131047);
3. only on success flips ``WHATSAPP_PROVIDER`` to ``meta`` in .env, so a failed
   run never leaves the app pointing at credentials that don't work.

Stdlib only (urllib, no httpx) so it runs with any Python 3.12+ without
activating the app virtualenv. The token is never printed — only its length.

    python scripts/meta_smoke.py
    python scripts/meta_smoke.py --to +5218110111216 --keep-provider
"""

from __future__ import annotations

import argparse
import getpass
import json
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
FALLBACK_TO = "+16026863712"  # only if ADMIN_PHONES is missing from .env

# Graph error codes worth translating — the raw JSON is unhelpful to a non-developer.
ERROR_HINTS = {
    190: "El token venció o es inválido. Genera uno nuevo en 'Paso 1. Pruébalo'.",
    100: "Parámetro inválido: revisa META_PHONE_NUMBER_ID en .env.",
    131030: (
        "El número destino no está en la lista de destinatarios de prueba. "
        "Agrégalo en 'Paso 1. Pruébalo' > campo 'Para' (te llega un código por WhatsApp)."
    ),
    131047: (
        "Pasaron más de 24 h desde el último mensaje del cliente: "
        "fuera de esa ventana solo se pueden enviar plantillas aprobadas."
    ),
    133010: "El número aún no está registrado en la cuenta de WhatsApp Business.",
}


def read_env(path: pathlib.Path) -> dict[str, str]:
    """Parse KEY=VALUE lines, ignoring blanks, comments and inline `# ...` trailers."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.split(" #")[0].strip().strip('"').strip("'")
        values[key.strip()] = value
    return values


def set_env_value(path: pathlib.Path, key: str, value: str) -> None:
    """Rewrite one KEY's value in place, preserving order, comments and trailers."""
    lines = path.read_text(encoding="utf-8").splitlines()
    for i, raw in enumerate(lines):
        stripped = raw.strip()
        if stripped.startswith("#") or "=" not in stripped:
            continue
        if stripped.partition("=")[0].strip() != key:
            continue
        current = raw.partition("=")[2]
        comment = f"  #{current.split('#', 1)[1]}" if "#" in current else ""
        lines[i] = f"{key}={value}{comment}"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return
    raise KeyError(f"{key} no existe en {path}")


def graph(url: str, token: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    """Call Graph and return the parsed body. Errors come back as {'error': {...}}
    rather than raising, so the caller can translate the code into Spanish."""
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    request.add_header("Authorization", f"Bearer {token}")
    if data:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:
            return json.loads(resp.read())  # type: ignore[no-any-return]
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            return json.loads(body)  # type: ignore[no-any-return]
        except ValueError:
            return {"error": {"message": f"HTTP {exc.code}: {body[:300]}", "code": exc.code}}
    except urllib.error.URLError as exc:
        return {"error": {"message": f"Sin conexión con Graph: {exc.reason}", "code": 0}}


def explain(result: dict[str, object], token: str = "") -> str:
    """Turn a Graph error object into one actionable Spanish line.

    Graph echoes the offending token back in some messages ("Malformed access
    token EAA..."), so redact it before printing — this script's contract is that
    the token never reaches the terminal."""
    error = result.get("error")
    if not isinstance(error, dict):
        return "Respuesta inesperada de Meta."
    code = error.get("code")
    detail = str(error.get("error_user_msg") or error.get("message") or "sin detalle")
    if token:
        detail = detail.replace(token, "<token censurado>")
    hint = ERROR_HINTS.get(code if isinstance(code, int) else -1)
    return f"{detail}\n     -> {hint}" if hint else detail


CONSOLE_URL = (
    "https://developers.facebook.com/apps/2114725243254898/whatsapp-business/"
    "api-testing-v2/?business_id=719084386262979"
)


def prompt_for_token() -> str:
    """Ask for the token and save it to .env, so the operator never edits the file.

    Read with getpass: the token is a live credential and this terminal may be
    shared or recorded, so it must not land in the scrollback. Returns "" if the
    operator cancels or pastes something that clearly is not a token — better to
    stop than to write garbage into .env.
    """
    print("Falta el token de acceso de Meta. Consíguelo así (1 minuto):\n")
    print(f"  1. Abre:  {CONSOLE_URL}")
    print("  2. En 'Paso 1. Pruébalo' presiona el botón 'Generar token'.")
    print("     (Se abre una ventana de Facebook; acepta y regresa.)")
    print("  3. Copia el token que aparece en el campo de arriba.\n")
    # getpass on Windows reads the console directly and would hang forever when
    # stdin is redirected (a pipe, a CI run), so only hide the input on a real tty.
    ask = getpass.getpass if sys.stdin.isatty() else input
    try:
        token = ask("Pega el token aquí y presiona Enter (no se verá): ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\nCancelado.")
        return ""
    if not token:
        print("[X] No pegaste nada.")
        return ""
    # Meta user/system-user tokens all start with EAA; catching this here turns a
    # confusing Graph 190 into an obvious "copiaste el texto equivocado".
    if not token.startswith("EAA") or len(token) < 50:
        print("[X] Eso no parece un token de Meta (deben empezar con 'EAA' y ser largos).")
        print("    Revisa que hayas copiado el campo del token y no otro texto.")
        return ""
    set_env_value(ENV_PATH, "META_ACCESS_TOKEN", token)
    print(f"[OK] Guardado en .env ({len(token)} caracteres, no se muestra).\n")
    return token


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # acentos legibles en consolas Windows

    parser = argparse.ArgumentParser(description="Prueba las credenciales de Meta Cloud API.")
    parser.add_argument("--to", help="destino E.164 (default: el primero de ADMIN_PHONES)")
    parser.add_argument(
        "--keep-provider",
        action="store_true",
        help="no cambiar WHATSAPP_PROVIDER a 'meta' aunque el envío funcione",
    )
    args = parser.parse_args()

    env = read_env(ENV_PATH)
    token = env.get("META_ACCESS_TOKEN", "")
    phone_id = env.get("META_PHONE_NUMBER_ID", "")
    version = env.get("META_API_VERSION", "v25.0")
    # ADMIN_PHONES is the lender's own number(s) — the natural target for a test send.
    admins = [p.strip() for p in env.get("ADMIN_PHONES", "").split(",") if p.strip()]
    to = args.to or (admins[0] if admins else FALLBACK_TO)

    if not token:
        token = prompt_for_token()
        if not token:
            return 1
    if not phone_id:
        print("[X] Falta META_PHONE_NUMBER_ID en .env.")
        return 1

    base = f"https://graph.facebook.com/{version}"
    print(f"Token leído de .env ({len(token)} caracteres, no se muestra).")

    print("\n[1/2] Verificando el token contra el número...")
    fields = urllib.parse.urlencode({"fields": "display_phone_number,verified_name,quality_rating"})
    info = graph(f"{base}/{phone_id}?{fields}", token)
    if "error" in info:
        print(f"[X] El token no sirve: {explain(info, token)}")
        return 1
    print(f"[OK] Número {info.get('display_phone_number')} "
          f"({info.get('verified_name')}) — calidad: {info.get('quality_rating')}")

    print(f"\n[2/2] Enviando plantilla 'hello_world' a {to}...")
    sent = graph(
        f"{base}/{phone_id}/messages",
        token,
        {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": "".join(ch for ch in to if ch.isdigit()),
            "type": "template",
            "template": {"name": "hello_world", "language": {"code": "en_US"}},
        },
    )
    if "error" in sent:
        print(f"[X] No se envió: {explain(sent, token)}")
        return 1
    messages = sent.get("messages")
    message_id = (
        messages[0].get("id", "?")
        if isinstance(messages, list) and messages and isinstance(messages[0], dict)
        else "?"
    )
    print(f"[OK] Aceptado por Meta. id={message_id}")
    print(f"     Revisa WhatsApp en {to} — debe llegar en segundos.")

    if args.keep_provider:
        print("\n(--keep-provider) No toqué WHATSAPP_PROVIDER.")
        return 0
    if env.get("WHATSAPP_PROVIDER") == "meta":
        print("\nWHATSAPP_PROVIDER ya estaba en 'meta'. Nada que cambiar.")
        return 0
    set_env_value(ENV_PATH, "WHATSAPP_PROVIDER", "meta")
    print("\n[OK] .env actualizado: WHATSAPP_PROVIDER=meta")
    print("     Reinicia el bot para que tome el proveedor oficial.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
