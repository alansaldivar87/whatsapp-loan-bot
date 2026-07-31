#!/usr/bin/env python3
"""Gestiona las plantillas de WhatsApp del negocio en Meta (crear / listar / borrar).

Las plantillas de utilidad aprobadas son las que permiten mandar recordatorios
*al instante* a un cliente que nunca ha escrito al bot: fuera de la ventana de
24 horas Meta solo entrega plantillas (error 131047 si intentas texto libre).

El bot usa cuatro plantillas:

- ``recordatorio_previo``   : el pago vence pronto
- ``recordatorio_hoy``      : el pago vence hoy
- ``recordatorio_vencido``  : el pago ya venció
- ``actualizacion_cuenta``  : el super admin aprobó/rechazó un pago o un arreglo
  (puede pasar más de un día entre la solicitud del cliente y la decisión)

Uso (lee credenciales de .env, nunca imprime el token):

    python scripts/meta_templates.py create   # crea las que falten (idempotente)
    python scripts/meta_templates.py list     # nombres + estado de aprobación
    python scripts/meta_templates.py delete NOMBRE

Solo stdlib, igual que meta_smoke.py.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.error
import urllib.request

from meta_smoke import ENV_PATH, explain, graph, read_env

# Cada entrada: (nombre, texto del cuerpo, ejemplos para el revisor de Meta).
# Las tres piden al cliente RESPONDER: su respuesta abre la ventana de 24 h y a
# partir de ahí la conversación fluye con texto libre.
TEMPLATES: list[tuple[str, str, list[str]]] = [
    (
        "recordatorio_previo",
        "Hola {{1}} 👋 Te recordamos que tu pago de {{2}} vence el {{3}}. "
        "Si ya pagaste o necesitas un arreglo, responde a este mensaje. ¡Gracias!",
        ["Juan Pérez", "$550 MXN", "05/08/2026"],
    ),
    (
        "recordatorio_hoy",
        "Hola {{1}} 👋 Te recordamos que tu pago de {{2}} vence *hoy* ({{3}}). "
        "Si ya pagaste o necesitas un arreglo, responde a este mensaje. ¡Gracias!",
        ["Juan Pérez", "$550 MXN", "31/07/2026"],
    ),
    (
        "recordatorio_vencido",
        "Hola {{1}} 👋 Tu pago de {{2}} venció el {{3}} y sigue pendiente. "
        "Responde a este mensaje para ponerte al corriente o hacer un arreglo. ¡Gracias!",
        ["Juan Pérez", "$550 MXN", "28/07/2026"],
    ),
    (
        "actualizacion_cuenta",
        "Hola {{1}} 👋 Actualización de tu préstamo: {{2}} Tu saldo actual es de {{3}}. "
        "Responde a este mensaje si tienes alguna duda.",
        ["Juan Pérez", "confirmamos tu pago de $275 MXN.", "$275 MXN"],
    ),
]

LANGUAGE = "es_MX"


def _base_and_creds() -> tuple[str, str, str]:
    env = read_env(ENV_PATH)
    token = env.get("META_ACCESS_TOKEN", "")
    waba = env.get("META_WABA_ID", "")
    version = env.get("META_API_VERSION", "v25.0")
    if not token or not waba:
        print("[X] Faltan META_ACCESS_TOKEN o META_WABA_ID en .env.")
        sys.exit(1)
    return f"https://graph.facebook.com/{version}", token, waba


def cmd_create() -> int:
    base, token, waba = _base_and_creds()
    existing = {
        t.get("name"): t
        for t in _fetch_all(base, token, waba)
    }
    failures = 0
    for name, body, examples in TEMPLATES:
        if name in existing:
            status = existing[name].get("status", "?")
            print(f"[=] {name}: ya existe (estado {status}); no la toco.")
            continue
        payload = {
            "name": name,
            "language": LANGUAGE,
            "category": "UTILITY",
            "components": [
                {
                    "type": "BODY",
                    "text": body,
                    "example": {"body_text": [examples]},
                }
            ],
        }
        result = graph(f"{base}/{waba}/message_templates", token, payload)
        if "error" in result:
            print(f"[X] {name}: {explain(result, token)}")
            failures += 1
        else:
            print(f"[OK] {name}: creada (id {result.get('id', '?')}, "
                  f"estado {result.get('status', 'PENDING')}).")
    return 1 if failures else 0


def _fetch_all(base: str, token: str, waba: str) -> list[dict[str, object]]:
    result = graph(
        f"{base}/{waba}/message_templates?fields=name,status,language,category&limit=100",
        token,
    )
    if "error" in result:
        print(f"[X] No pude listar plantillas: {explain(result, token)}")
        sys.exit(1)
    data = result.get("data")
    return data if isinstance(data, list) else []


def cmd_list() -> int:
    base, token, waba = _base_and_creds()
    templates = _fetch_all(base, token, waba)
    if not templates:
        print("(sin plantillas en la WABA)")
        return 0
    for t in templates:
        print(f"{t.get('name'):<24} {t.get('language'):<6} "
              f"{t.get('category'):<12} {t.get('status')}")
    return 0


def cmd_delete(name: str) -> int:
    base, token, waba = _base_and_creds()
    url = f"{base}/{waba}/message_templates?name={name}"
    request = urllib.request.Request(url, method="DELETE")
    request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:
            body = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read().decode(errors="replace"))
    if body.get("success"):
        print(f"[OK] {name}: eliminada.")
        return 0
    print(f"[X] {name}: {explain(body, token)}")
    return 1


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    args = sys.argv[1:]
    if args[:1] == ["create"]:
        return cmd_create()
    if args[:1] == ["list"]:
        return cmd_list()
    if args[:1] == ["delete"] and len(args) == 2:
        return cmd_delete(args[1])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    sys.exit(main())
