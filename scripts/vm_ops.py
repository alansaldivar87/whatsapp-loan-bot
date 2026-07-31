#!/usr/bin/env python3
"""Navaja suiza de operación para la VM de producción del loanbot.

Todo lo que hoy se hace tecleando ssh a mano, en un solo script:

    python scripts/vm_ops.py ps                          # contenedores + /health
    python scripts/vm_ops.py logs --minutos 30           # logs recientes del app
    python scripts/vm_ops.py logs --grep "webhook"       # logs filtrados
    python scripts/vm_ops.py db "select count(*) from loan"
    python scripts/vm_ops.py db --escribir "update ..."  # pide confirmación s/n
    python scripts/vm_ops.py deploy                      # empaqueta, sube y reconstruye
    python scripts/vm_ops.py reminders                   # dispara el envío de recordatorios
    python scripts/vm_ops.py capturar --segundos 60      # espía los webhooks de Meta

Todos los subcomandos aceptan ``--vm usuario@ip`` y ``--llave RUTA`` para
apuntar a otra máquina. Solo stdlib (igual que meta_smoke.py): corre con
cualquier Python 3.12+ sin activar el virtualenv del app.

Seguridad: ningún secreto viaja ni se imprime. El ADMIN_TOKEN del subcomando
``reminders`` se lee del .env *dentro del servidor* y jamás sale de ahí; el
token de Meta ni se toca.

Nota de ``deploy``: sube el árbol local completo (sin .git, __pycache__, .env
ni *.db) y lo desempaca encima de ~/loanbot. El .env remoto se preserva porque
nunca viaja en el paquete. Archivos borrados localmente NO se borran del
servidor.

Nota de ``capturar``: el tráfico Caddy→app va en claro por la interfaz lo
(127.0.0.1:8000), así que un tcpdump ahí muestra los webhooks de Meta
*incluidos los callbacks de status* (sent/delivered/read/failed con su código
de error), que el app no loguea en detalle. Así se diagnostica, por ejemplo,
un envío aceptado (200) que luego falla por la ventana de 24 h (131047).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time

# Los hints de errores de Graph ya están traducidos en meta_smoke.py; se reusan
# para explicar los códigos que aparecen en los callbacks de status capturados.
from meta_smoke import ERROR_HINTS

VM_USUARIO = ""
VM_IP = ""
LLAVE_DEFAULT = pathlib.Path.home() / ".ssh" / "google_compute_engine"
DIR_REMOTO = "~/loanbot"
ROOT = pathlib.Path(__file__).resolve().parent.parent

# Directorios y archivos que nunca deben viajar al servidor en un deploy.
EXCLUIR_DIRS = {".git", "__pycache__", ".venv", "venv", ".pytest_cache",
                ".mypy_cache", ".ruff_cache", "node_modules"}
EXCLUIR_NOMBRES = {".env"}
EXCLUIR_SUFIJOS = (".db",)

ESTADOS = {"sent": "enviado", "delivered": "entregado",
           "read": "leído", "failed": "FALLÓ"}


# ---------------------------------------------------------------------------
# Plomería SSH
# ---------------------------------------------------------------------------

def destino(args: argparse.Namespace) -> str:
    """usuario@ip listo para ssh/scp; --vm acepta 'ip' o 'usuario@ip'."""
    if not args.vm:
        raise SystemExit("Supply your own SSH destination with --vm.")
    return args.vm


def base_ssh(args: argparse.Namespace) -> list[str]:
    return [
        "ssh",
        "-o", "BatchMode=yes",       # nunca pedir contraseña: o entra la llave o falla claro
        "-o", "ConnectTimeout=10",
        "-i", str(args.llave),
        destino(args),
    ]


def remoto(args: argparse.Namespace, comando: str,
           timeout: int = 60) -> subprocess.CompletedProcess[str]:
    """Corre un comando en la VM y devuelve el CompletedProcess (no lanza)."""
    try:
        return subprocess.run(
            base_ssh(args) + [comando],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError:
        print("[X] No encontré el comando 'ssh'. En Windows 11 viene incluido; "
              "revisa que OpenSSH esté instalado (Configuración > Aplicaciones).")
        sys.exit(1)
    except subprocess.TimeoutExpired:
        print(f"[X] El comando remoto tardó más de {timeout} s y lo cancelé.")
        sys.exit(1)


def exigir_ok(resultado: subprocess.CompletedProcess[str], contexto: str) -> None:
    """Si el paso falló, imprime causa + pista accionable y aborta."""
    if resultado.returncode == 0:
        return
    print(f"[X] Falló: {contexto} (código {resultado.returncode})")
    detalle = (resultado.stderr or resultado.stdout).strip()
    if detalle:
        print(f"    {detalle.splitlines()[-1]}")
    if resultado.returncode == 255:  # 255 = el propio ssh no pudo conectar
        print("    -> Revisa: ¿la VM está encendida? ¿la IP y la llave son correctas?")
        print(f"       Prueba a mano: ssh -i {LLAVE_DEFAULT} {VM_USUARIO}@{VM_IP}")
    sys.exit(1)


def confirmar(pregunta: str) -> bool:
    try:
        respuesta = input(f"{pregunta} (s/n): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\nCancelado.")
        return False
    return respuesta in {"s", "si", "sí"}


# ---------------------------------------------------------------------------
# Subcomandos
# ---------------------------------------------------------------------------

def cmd_logs(args: argparse.Namespace) -> int:
    comando = (f"cd {DIR_REMOTO} && sudo docker compose logs app "
               f"--since {args.minutos}m --no-color --timestamps")
    if args.grep:
        # grep devuelve 1 cuando no hay coincidencias; no es un error real.
        comando += f" | grep -i -E {shlex.quote(args.grep)}"
    r = remoto(args, comando, timeout=60)
    if args.grep and r.returncode == 1 and not r.stdout.strip():
        print(f"(sin coincidencias de '{args.grep}' en los últimos {args.minutos} min)")
        return 0
    exigir_ok(r, "leer los logs del app")
    salida = r.stdout.strip()
    print(salida if salida else f"(sin logs en los últimos {args.minutos} min)")
    return 0


def cmd_ps(args: argparse.Namespace) -> int:
    comando = (
        f"cd {DIR_REMOTO} && "
        "sudo docker compose ps --format '{{.Name}}\t{{.Status}}'; "
        "echo '===SALUD==='; "
        "curl -s -m 5 localhost:8000/health || true"
    )
    r = remoto(args, comando, timeout=45)
    exigir_ok(r, "consultar el estado de los contenedores")
    contenedores, _, salud = r.stdout.partition("===SALUD===")

    print("Contenedores:")
    filas = [l for l in contenedores.strip().splitlines() if l.strip()]
    if not filas:
        print("  (ninguno corriendo — ¿se cayó docker compose?)")
    for fila in filas:
        nombre, _, estado = fila.partition("\t")
        print(f"  {nombre:<20} {estado}")

    print("\nSalud de la app (/health):")
    salud = salud.strip()
    if not salud:
        print("  [X] No respondió. La app puede estar caída; revisa:")
        print("      python scripts/vm_ops.py logs --minutos 10")
        return 1
    try:
        h = json.loads(salud)
    except ValueError:
        print(f"  [X] Respuesta rara: {salud[:200]}")
        return 1
    marca = "[OK]" if h.get("status") == "ok" else "[!]"
    print(f"  {marca} status={h.get('status')}  "
          f"db={'conectada' if h.get('db') else 'SIN CONEXIÓN'}  "
          f"whatsapp={'listo' if h.get('wa') else 'NO LISTO'}  "
          f"proveedor={h.get('provider')}  versión={h.get('version')}")
    return 0 if h.get("status") == "ok" else 1


def cmd_db(args: argparse.Namespace) -> int:
    sql = args.sql.strip()
    # Primera palabra del SQL (ignorando paréntesis de un CTE envuelto).
    primera = re.split(r"[\s(]+", sql.lstrip("(").lower(), maxsplit=1)[0]
    solo_lectura = primera in {"select", "with", "show", "explain", "table", "values"}

    if not solo_lectura and not args.escribir:
        print(f"[X] '{primera}' modifica la base de PRODUCCIÓN y este comando es "
              "de solo lectura por default.")
        print("    Si de verdad quieres escribir, repite con --escribir:")
        print(f'    python scripts/vm_ops.py db --escribir "{sql}"')
        return 1
    if not solo_lectura:
        print("Vas a ejecutar en la base de PRODUCCIÓN:")
        print(f"    {sql}")
        if not confirmar("¿Seguro?"):
            return 1

    comando = (f"cd {DIR_REMOTO} && sudo docker compose exec -T postgres "
               f"psql -U loanbot -d loanbot -c {shlex.quote(sql)}")
    r = remoto(args, comando, timeout=60)
    if r.returncode != 0:
        print("[X] psql devolvió error:")
        print(f"    {(r.stderr or r.stdout).strip()}")
        print("    -> Tablas disponibles: customer, loan, payment, arrangement, "
              "reminderlog, admin, convstate")
        return 1
    print(r.stdout.rstrip())
    return 0


def _filtro_tar(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
    partes = pathlib.PurePosixPath(info.name).parts
    nombre = partes[-1] if partes else ""
    if any(p in EXCLUIR_DIRS for p in partes):
        return None
    if nombre in EXCLUIR_NOMBRES or nombre.endswith(EXCLUIR_SUFIJOS):
        return None
    return info


def cmd_deploy(args: argparse.Namespace) -> int:
    print(f"Deploy de {ROOT}")
    print(f"      a {destino(args)}:{DIR_REMOTO}")
    print("(el .env del servidor NO se toca; .git, __pycache__, .env y *.db no viajan)")
    if not args.si and not confirmar("¿Continuar?"):
        return 1

    with tempfile.TemporaryDirectory() as tmp:
        paquete = pathlib.Path(tmp) / "loanbot_deploy.tar.gz"

        print("\n[1/5] Empaquetando el árbol local...")
        with tarfile.open(paquete, "w:gz") as tar:
            tar.add(ROOT, arcname=".", filter=_filtro_tar)
        kb = paquete.stat().st_size // 1024
        print(f"[OK] {paquete.name} ({kb} KB)")

        print("\n[2/5] Subiendo a la VM...")
        scp = subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", "-i", str(args.llave),
             str(paquete), f"{destino(args)}:/tmp/loanbot_deploy.tar.gz"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=300,
        )
        exigir_ok(scp, "subir el paquete por scp")
        print("[OK] Subido.")

    print("\n[3/5] Desempacando en ~/loanbot (preservando el .env remoto)...")
    r = remoto(args, (f"mkdir -p {DIR_REMOTO} && "
                      f"tar -xzf /tmp/loanbot_deploy.tar.gz -C {DIR_REMOTO} && "
                      "rm -f /tmp/loanbot_deploy.tar.gz"), timeout=60)
    exigir_ok(r, "desempacar el paquete en el servidor")
    print("[OK] Desempacado.")

    print("\n[4/5] Reconstruyendo la imagen y levantando servicios (puede tardar)...")
    r = remoto(args, f"cd {DIR_REMOTO} && sudo docker compose build app", timeout=600)
    exigir_ok(r, "docker compose build app")
    r = remoto(args, f"cd {DIR_REMOTO} && sudo docker compose up -d", timeout=180)
    exigir_ok(r, "docker compose up -d")
    print("[OK] Contenedores levantados.")

    print("\n[5/5] Esperando a que /health responda ok...")
    for intento in range(1, 13):
        r = remoto(args, "curl -s -m 5 localhost:8000/health", timeout=30)
        cuerpo = r.stdout.strip()
        if r.returncode == 0 and cuerpo:
            try:
                h = json.loads(cuerpo)
            except ValueError:
                h = {}
            if h.get("status") == "ok":
                print(f"[OK] Deploy completo. La app responde sana "
                      f"(versión {h.get('version')}, proveedor {h.get('provider')}).")
                return 0
        print(f"    intento {intento}/12: aún no responde ok, reintento en 5 s...")
        time.sleep(5)

    print("[X] La app no reportó salud ok tras el deploy. Revisa qué pasó:")
    print("    python scripts/vm_ops.py logs --minutos 5")
    return 1


def cmd_reminders(args: argparse.Namespace) -> int:
    # El ADMIN_TOKEN se lee del .env DENTRO del servidor y el curl también corre
    # ahí: el secreto nunca viaja por la red ni aparece en esta terminal.
    comando = (
        f"cd {DIR_REMOTO} && "
        "TOKEN=$(grep -m1 '^ADMIN_TOKEN=' .env | cut -d= -f2- "
        "| sed \"s/[ ]*#.*//\" | tr -d '\\\"' | tr -d \"'\" | tr -d ' ') && "
        "[ -n \"$TOKEN\" ] && "
        "curl -s -m 120 -X POST -H \"X-Admin-Token: $TOKEN\" "
        "localhost:8000/admin/run-reminders"
    )
    print("Disparando el envío de recordatorios en el servidor...")
    r = remoto(args, comando, timeout=150)
    if r.returncode != 0 or not r.stdout.strip():
        print("[X] No se pudo disparar. Posibles causas:")
        print("    - falta ADMIN_TOKEN en el .env del servidor")
        print("    - la app está caída (revisa: python scripts/vm_ops.py ps)")
        if (r.stderr or "").strip():
            print(f"    detalle: {r.stderr.strip().splitlines()[-1]}")
        return 1
    try:
        datos = json.loads(r.stdout)
    except ValueError:
        print(f"[X] Respuesta inesperada de la app: {r.stdout.strip()[:300]}")
        return 1
    if "detail" in datos:  # p. ej. {"detail": "unauthorized"}
        print(f"[X] La app rechazó la petición: {datos['detail']}")
        print("    -> ¿El ADMIN_TOKEN del .env remoto coincide con el que usa la app?")
        return 1
    print("[OK] Corrida de recordatorios terminada:")
    print(f"     préstamos marcados vencidos : {datos.get('flipped', '?')}")
    print(f"     recordatorios planeados     : {datos.get('planned', '?')}")
    print(f"     enviados                    : {datos.get('sent', '?')}")
    print(f"     fallidos                    : {datos.get('failed', '?')}")
    if datos.get("failed"):
        print("     -> Hay fallidos: captura los status para ver el porqué:")
        print("        python scripts/vm_ops.py capturar")
    return 0


# --- capturar: parseo del tcpdump ------------------------------------------

CABECERA_PAQUETE = re.compile(r"^(\d{2}:\d{2}:\d{2})\.\d+ IP6? ", re.MULTILINE)
# Meta manda el JSON compacto, pero el patrón tolera espacios por si acaso.
MARCA_WEBHOOK = re.compile(r'\{"object"\s*:\s*"whatsapp_business_account"')


def _extraer_json(texto: str, inicio: int) -> str | None:
    """Devuelve el objeto JSON balanceado que empieza en `inicio`, o None si el
    paquete lo cortó a la mitad (cuerpo repartido en varios segmentos TCP)."""
    profundidad = 0
    en_cadena = False
    escape = False
    for i in range(inicio, len(texto)):
        c = texto[i]
        if en_cadena:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                en_cadena = False
        elif c == '"':
            en_cadena = True
        elif c == "{":
            profundidad += 1
        elif c == "}":
            profundidad -= 1
            if profundidad == 0:
                return texto[inicio:i + 1]
    return None


def _resumir_webhook(hora: str, cuerpo: dict) -> list[str]:
    """Convierte un webhook de Meta en líneas humanas: quién escribió qué, o
    qué status (enviado/entregado/leído/falló) reportó Meta y con qué error."""
    lineas: list[str] = []
    for entry in cuerpo.get("entry", []):
        for cambio in entry.get("changes", []):
            valor = cambio.get("value", {})
            nombres = {c.get("wa_id"): c.get("profile", {}).get("name")
                       for c in valor.get("contacts", [])}
            for msg in valor.get("messages", []):
                de = msg.get("from", "?")
                quien = f"{nombres.get(de) or 'desconocido'} (+{de})"
                if msg.get("type") == "text":
                    detalle = f"\"{msg.get('text', {}).get('body', '')}\""
                else:
                    detalle = f"[{msg.get('type', 'contenido no textual')}]"
                lineas.append(f"  {hora}  MENSAJE entrante de {quien}: {detalle}")
            for st in valor.get("statuses", []):
                estado = ESTADOS.get(st.get("status", ""), st.get("status", "?"))
                linea = f"  {hora}  STATUS {estado} -> +{st.get('recipient_id', '?')}"
                for err in st.get("errors", []):
                    codigo = err.get("code")
                    detalle = (err.get("error_data", {}).get("details")
                               or err.get("message") or err.get("title") or "")
                    linea += f"\n           error {codigo}: {detalle}"
                    pista = ERROR_HINTS.get(codigo)
                    if pista:
                        linea += f"\n           -> {pista}"
                lineas.append(linea)
    return lineas


def cmd_capturar(args: argparse.Namespace) -> int:
    n = args.segundos
    print(f"Capturando {n} s de tráfico webhook en la VM (interfaz lo, puerto 8000)...")
    print("Si quieres ver algo concreto, ENVÍA AHORA un mensaje de WhatsApp al bot")
    print("o dispara: python scripts/vm_ops.py reminders   (en otra terminal)\n")
    # timeout manda TERM al llegar al límite: tcpdump muere limpio y `timeout`
    # devuelve 124 — eso es el final normal de la captura, no un error.
    r = remoto(args, f"sudo timeout {n} tcpdump -l -i lo -A -s0 'tcp port 8000'",
               timeout=n + 45)
    if r.returncode not in (0, 124):
        exigir_ok(r, "correr tcpdump en la VM (¿está instalado? sudo apt install tcpdump)")

    texto = r.stdout
    cabeceras = list(CABECERA_PAQUETE.finditer(texto))
    webhooks = 0
    truncados = 0
    lineas: list[str] = []
    for idx, cab in enumerate(cabeceras):
        fin = cabeceras[idx + 1].start() if idx + 1 < len(cabeceras) else len(texto)
        paquete = texto[cab.start():fin]
        marca = MARCA_WEBHOOK.search(paquete)
        if not marca:
            continue
        crudo = _extraer_json(paquete, marca.start())
        if crudo is None:
            truncados += 1
            continue
        try:
            cuerpo = json.loads(crudo)
        except ValueError:
            truncados += 1
            continue
        webhooks += 1
        lineas.extend(_resumir_webhook(cab.group(1), cuerpo))

    print(f"Captura terminada: {len(cabeceras)} paquetes, {webhooks} webhooks de Meta.")
    if truncados:
        print(f"({truncados} webhooks llegaron partidos en varios paquetes y no se "
              "pudieron leer completos)")
    if lineas:
        print()
        print("\n".join(lineas))
    elif not webhooks:
        print("\nNo llegó ningún webhook durante la captura. ¿Enviaste un mensaje")
        print("al bot mientras corría? Vuelve a intentar con más tiempo:")
        print(f"    python scripts/vm_ops.py capturar --segundos {n * 2}")
    return 0


# ---------------------------------------------------------------------------

def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # acentos legibles en Windows

    parser = argparse.ArgumentParser(
        description="Operación remota de la VM de producción del loanbot.")
    parser.add_argument("--vm", default=VM_IP,
                        help=f"IP o usuario@ip de la VM (default {VM_USUARIO}@{VM_IP})")
    parser.add_argument("--llave", default=str(LLAVE_DEFAULT), type=pathlib.Path,
                        help=f"llave SSH privada (default {LLAVE_DEFAULT})")
    sub = parser.add_subparsers(dest="subcomando", required=True)

    p = sub.add_parser("logs", help="logs recientes del contenedor app")
    p.add_argument("--minutos", type=int, default=15, help="ventana hacia atrás (default 15)")
    p.add_argument("--grep", help="filtrar líneas con esta expresión regular (insensible a mayúsculas)")
    p.set_defaults(funcion=cmd_logs)

    p = sub.add_parser("ps", help="estado de contenedores + /health formateado")
    p.set_defaults(funcion=cmd_ps)

    p = sub.add_parser("db", help="ejecutar SQL en el Postgres de producción")
    p.add_argument("sql", help='consulta, p. ej. "select count(*) from loan"')
    p.add_argument("--escribir", action="store_true",
                   help="permitir sentencias que modifican datos (pide confirmación)")
    p.set_defaults(funcion=cmd_db)

    p = sub.add_parser("deploy", help="empaquetar el código local, subirlo y reconstruir")
    p.add_argument("--si", action="store_true", help="no pedir confirmación")
    p.set_defaults(funcion=cmd_deploy)

    p = sub.add_parser("reminders", help="disparar POST /admin/run-reminders en el servidor")
    p.set_defaults(funcion=cmd_reminders)

    p = sub.add_parser("capturar", help="espiar los webhooks de Meta con tcpdump (interfaz lo)")
    p.add_argument("--segundos", type=int, default=90, help="duración de la captura (default 90)")
    p.set_defaults(funcion=cmd_capturar)

    args = parser.parse_args()
    if not pathlib.Path(args.llave).exists():
        print(f"[X] No existe la llave SSH: {args.llave}")
        print("    -> ¿La generaste con gcloud? Debe estar en ~/.ssh/google_compute_engine")
        return 1
    return int(args.funcion(args))


if __name__ == "__main__":
    sys.exit(main())
