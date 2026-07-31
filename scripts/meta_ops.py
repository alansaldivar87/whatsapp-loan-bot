#!/usr/bin/env python3
"""Operaciones de la Graph API de Meta que hoy se hacen a mano en el navegador.

    python scripts/meta_ops.py token      # ¿qué token tengo? ¿caduca? ¿qué permisos?
    python scripts/meta_ops.py numero     # datos del número + todos los números de la WABA
    python scripts/meta_ops.py webhook    # ¿a dónde apunta el webhook y qué campos escucha?
    python scripts/meta_ops.py enviar --a +5218110111216
    python scripts/meta_ops.py enviar --a +52... --texto "hola"
    python scripts/meta_ops.py enviar --a +52... --plantilla recordatorio_hoy --params "Juan,$550 MXN,31/07/2026"

Lee las credenciales de .env (META_ACCESS_TOKEN, META_PHONE_NUMBER_ID,
META_WABA_ID; el subcomando ``webhook`` además usa META_APP_ID y
META_APP_SECRET). Ningún secreto se imprime jamás — solo la longitud del token.

Solo stdlib, igual que meta_smoke.py, del que reusa read_env/graph/explain.
"""

from __future__ import annotations

import argparse
import os
import sys
import urllib.parse
from datetime import datetime

from meta_smoke import ENV_PATH, explain, graph, read_env


def rojo(texto: str) -> str:
    """Resalta advertencias en rojo (las consolas modernas de Windows entienden
    ANSI una vez que main() lo habilita con os.system(''))."""
    return f"\033[91m{texto}\033[0m"


def _credenciales() -> tuple[dict[str, str], str, str]:
    """(env completo, url base de Graph, token). Aborta si falta lo esencial."""
    env = read_env(ENV_PATH)
    token = env.get("META_ACCESS_TOKEN", "")
    version = env.get("META_API_VERSION", "v25.0")
    if not token:
        print("[X] Falta META_ACCESS_TOKEN en .env. Genera el token permanente del")
        print("    System User en business.facebook.com y pégalo en .env.")
        sys.exit(1)
    print(f"Token leído de .env ({len(token)} caracteres, no se muestra).\n")
    return env, f"https://graph.facebook.com/{version}", token


# ---------------------------------------------------------------------------
# token — GET /debug_token
# ---------------------------------------------------------------------------

def cmd_token(_: argparse.Namespace) -> int:
    _, base, token = _credenciales()
    # input_token va en la query; el mismo token (en el header Authorization)
    # sirve para inspeccionarse a sí mismo. La URL nunca se imprime.
    consulta = urllib.parse.urlencode({"input_token": token})
    resultado = graph(f"{base}/debug_token?{consulta}", token)
    if "error" in resultado:
        print(f"[X] No pude inspeccionar el token: {explain(resultado, token)}")
        return 1
    datos = resultado.get("data")
    if not isinstance(datos, dict):
        print("[X] Respuesta inesperada de /debug_token.")
        return 1

    tipo = str(datos.get("type", "?"))
    expira = datos.get("expires_at")
    if expira == 0:
        caducidad = "nunca (token permanente)"
    elif isinstance(expira, int):
        caducidad = datetime.fromtimestamp(expira).strftime("%d/%m/%Y %H:%M (hora local)")
    else:
        caducidad = "?"
    alcances = datos.get("scopes")
    valido = datos.get("is_valid")

    print(f"  Tipo de token : {tipo}")
    print(f"  Aplicación    : {datos.get('application', '?')}")
    print(f"  ¿Válido?      : {'sí' if valido else rojo('NO')}")
    print(f"  Caduca        : {caducidad}")
    if isinstance(alcances, list):
        print(f"  Permisos      : {', '.join(str(a) for a in alcances)}")

    if tipo != "SYSTEM_USER":
        print()
        print(rojo(f"  [!] ADVERTENCIA: este token es de tipo {tipo}, no SYSTEM_USER."))
        print(rojo("      Los tokens temporales de 'Generar token' (24 h) solo funcionan"))
        print(rojo("      desde el navegador donde se generaron: desde el servidor fallan"))
        print(rojo("      con 403 #131005. Usa el token permanente del System User"))
        print(rojo("      creado en business.facebook.com > Configuración del negocio."))
        return 1
    print("\n[OK] Es el token permanente del System User: sirve desde cualquier IP.")
    return 0


# ---------------------------------------------------------------------------
# numero — datos del número configurado + todos los de la WABA
# ---------------------------------------------------------------------------

def cmd_numero(_: argparse.Namespace) -> int:
    env, base, token = _credenciales()
    phone_id = env.get("META_PHONE_NUMBER_ID", "")
    waba = env.get("META_WABA_ID", "")
    if not phone_id:
        print("[X] Falta META_PHONE_NUMBER_ID en .env.")
        return 1

    campos = "display_phone_number,verified_name,quality_rating"
    info = graph(f"{base}/{phone_id}?fields={campos}", token)
    if "error" in info:
        print(f"[X] No pude leer el número: {explain(info, token)}")
        return 1
    print("Número configurado en .env:")
    print(f"  Teléfono         : {info.get('display_phone_number')}")
    print(f"  Nombre verificado: {info.get('verified_name')}")
    print(f"  Calidad          : {info.get('quality_rating')}")

    if not waba:
        print("\n(META_WABA_ID no está en .env: no puedo listar los demás números)")
        return 0
    lista = graph(f"{base}/{waba}/phone_numbers?fields=id,{campos}", token)
    if "error" in lista:
        print(f"\n[X] No pude listar los números de la WABA: {explain(lista, token)}")
        return 1
    numeros = lista.get("data")
    print("\nTodos los números de la cuenta (WABA):")
    if not isinstance(numeros, list) or not numeros:
        print("  (ninguno)")
        return 0
    for n in numeros:
        marca = "  <- el configurado en .env" if n.get("id") == phone_id else ""
        print(f"  {n.get('display_phone_number'):<18} "
              f"{str(n.get('verified_name')):<24} "
              f"calidad {n.get('quality_rating')}{marca}")
    return 0


# ---------------------------------------------------------------------------
# webhook — a dónde apunta y qué campos escucha
# ---------------------------------------------------------------------------

def cmd_webhook(_: argparse.Namespace) -> int:
    env, base, token = _credenciales()
    waba = env.get("META_WABA_ID", "")
    app_id = env.get("META_APP_ID", "")
    app_secret = env.get("META_APP_SECRET", "")
    fallo = 0

    if not waba:
        print("[X] Falta META_WABA_ID en .env.")
        return 1
    apps = graph(f"{base}/{waba}/subscribed_apps", token)
    print("Apps suscritas a la WABA (deben recibir sus webhooks):")
    if "error" in apps:
        print(f"  [X] {explain(apps, token)}")
        fallo = 1
    else:
        datos = apps.get("data")
        if not isinstance(datos, list) or not datos:
            print("  (ninguna — el bot NO va a recibir mensajes; hay que suscribir la app)")
            fallo = 1
        for a in datos if isinstance(datos, list) else []:
            wa_app = a.get("whatsapp_business_api_data", a)
            print(f"  - {wa_app.get('name', '?')} (id {wa_app.get('id', '?')})")

    print("\nConfiguración del webhook de la app (callback y campos):")
    if not app_id or not app_secret:
        faltan = [k for k, v in (("META_APP_ID", app_id), ("META_APP_SECRET", app_secret)) if not v]
        verbo = "faltan" if len(faltan) > 1 else "falta"
        print(f"  [!] Me salto esta parte: {verbo} {' y '.join(faltan)} en .env.")
        print("      META_APP_ID es el 'ID de la app' que aparece arriba en")
        print("      developers.facebook.com > tu app (y en Configuración > Básica,")
        print("      junto al META_APP_SECRET). Agrégalo así a .env:")
        print("          META_APP_ID=1234567890")
        return fallo
    # Token de aplicación = "app_id|app_secret". Contiene el secreto: jamás se
    # imprime, y cualquier error se censura antes de mostrarlo.
    app_token = f"{app_id}|{app_secret}"
    subs = graph(f"{base}/{app_id}/subscriptions", app_token)
    if "error" in subs:
        print(f"  [X] {explain(subs, app_token).replace(app_secret, '<secreto censurado>')}")
        return 1
    datos = subs.get("data")
    if not isinstance(datos, list) or not datos:
        print("  (la app no tiene webhooks configurados)")
        return 1
    for s in datos:
        print(f"  Objeto     : {s.get('object')}")
        print(f"  Callback   : {s.get('callback_url')}")
        print(f"  Activo     : {'sí' if s.get('active') else rojo('NO')}")
        nombres = [c.get("name", "?") for c in s.get("fields", []) if isinstance(c, dict)]
        print(f"  Campos     : {', '.join(nombres) if nombres else '(ninguno)'}")
        if "messages" not in nombres:
            print(rojo("  [!] Falta el campo 'messages': el bot no recibirá los mensajes."))
            fallo = 1
    return fallo


# ---------------------------------------------------------------------------
# enviar — texto libre o plantilla
# ---------------------------------------------------------------------------

def cmd_enviar(args: argparse.Namespace) -> int:
    env, base, token = _credenciales()
    phone_id = env.get("META_PHONE_NUMBER_ID", "")
    if not phone_id:
        print("[X] Falta META_PHONE_NUMBER_ID en .env.")
        return 1
    if args.texto and args.plantilla:
        print("[X] Elige uno: --texto O --plantilla, no ambos.")
        return 1

    destino = "".join(c for c in args.a if c.isdigit())
    if len(destino) < 10:
        print(f"[X] '{args.a}' no parece un número E.164 (ej. +5218110111216).")
        return 1

    payload: dict[str, object] = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": destino,
    }
    if args.texto:
        payload |= {"type": "text", "text": {"body": args.texto}}
        descripcion = f"texto libre: \"{args.texto}\""
    else:
        nombre = args.plantilla or "hello_world"
        # hello_world es la plantilla de fábrica de Meta (en inglés); las del
        # bot (recordatorio_*) están registradas en español de México.
        idioma = args.idioma or ("en_US" if nombre == "hello_world" else "es_MX")
        plantilla: dict[str, object] = {"name": nombre, "language": {"code": idioma}}
        params = [p.strip() for p in (args.params or "").split(",") if p.strip()]
        if params:
            plantilla["components"] = [{
                "type": "body",
                "parameters": [{"type": "text", "text": p} for p in params],
            }]
        payload |= {"type": "template", "template": plantilla}
        descripcion = f"plantilla '{nombre}' ({idioma})" + (f" con {len(params)} parámetros" if params else "")

    print(f"Enviando a +{destino}: {descripcion}...")
    resultado = graph(f"{base}/{phone_id}/messages", token, payload)
    if "error" in resultado:
        # explain() ya traduce los códigos típicos: 131030 = el destinatario no
        # está en la lista de prueba; 131047 = ventana de 24 h cerrada (usa plantilla).
        print(f"[X] No se envió: {explain(resultado, token)}")
        return 1
    mensajes = resultado.get("messages")
    msg_id = (mensajes[0].get("id", "?")
              if isinstance(mensajes, list) and mensajes and isinstance(mensajes[0], dict)
              else "?")
    print(f"[OK] Aceptado por Meta. id={msg_id}")
    print("     Ojo: 'aceptado' no es 'entregado'. Para ver el status real")
    print("     (sent/delivered/failed): python scripts/vm_ops.py capturar")
    return 0


# ---------------------------------------------------------------------------

def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # acentos legibles en Windows
    if os.name == "nt":
        os.system("")  # habilita los códigos ANSI de color en la consola de Windows

    parser = argparse.ArgumentParser(
        description="Operaciones de la Graph API de Meta para el loanbot.")
    sub = parser.add_subparsers(dest="subcomando", required=True)

    p = sub.add_parser("token", help="inspeccionar el token: tipo, caducidad y permisos")
    p.set_defaults(funcion=cmd_token)

    p = sub.add_parser("numero", help="datos del número del bot + números de la WABA")
    p.set_defaults(funcion=cmd_numero)

    p = sub.add_parser("webhook", help="callback configurado, campos y apps suscritas")
    p.set_defaults(funcion=cmd_webhook)

    p = sub.add_parser("enviar", help="enviar un mensaje de prueba (texto o plantilla)")
    p.add_argument("--a", required=True, metavar="+52...",
                   help="número destino en formato E.164")
    p.add_argument("--texto", help="cuerpo de texto libre (requiere ventana de 24 h abierta)")
    p.add_argument("--plantilla", metavar="NOMBRE",
                   help="nombre de plantilla aprobada (default: hello_world)")
    p.add_argument("--params", metavar='"a,b,c"',
                   help="parámetros del cuerpo de la plantilla, separados por comas")
    p.add_argument("--idioma", help="código de idioma de la plantilla (default: automático)")
    p.set_defaults(funcion=cmd_enviar)

    args = parser.parse_args()
    return int(args.funcion(args))


if __name__ == "__main__":
    sys.exit(main())
