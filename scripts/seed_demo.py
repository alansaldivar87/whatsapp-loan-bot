#!/usr/bin/env python3
"""Datos de demostración en la base de producción, sembrables y borrables.

    python scripts/seed_demo.py sembrar   # crea 5 clientes de demo + su cartera
    python scripts/seed_demo.py estado    # qué hay sembrado ahora mismo
    python scripts/seed_demo.py limpiar   # borra TODO lo sembrado (y solo eso)

No hace falta un ambiente aparte: los datos viven en la misma base, marcados con
``customer.notes = 'SEED_DEMO'``. La app nunca escribe ese campo, así que
``limpiar`` no puede tocar un cliente real ni por accidente.

Los teléfonos de demo usan el rango ficticio +1 (555) 555-01XX, reservado por el
NANP y nunca asignado a una persona: aunque el escaneo diario intente
escribirles, Meta rechaza el envío y nadie recibe nada.

Solo stdlib, igual que ``vm_ops.py`` (de donde reusa la plomería SSH): la lógica
que toca la base viaja en ``seed_payload.py``, que se copia al contenedor del
app y corre con su intérprete, usando el ORM real en vez de SQL a mano.
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys

from vm_ops import (
    DIR_REMOTO,
    LLAVE_DEFAULT,
    VM_IP,
    confirmar,
    destino,
    exigir_ok,
    remoto,
)

PAYLOAD = pathlib.Path(__file__).resolve().parent / "seed_payload.py"
REMOTO_TMP = "/tmp/loanbot_seed_payload.py"
EN_CONTENEDOR = "/tmp/loanbot_seed_payload.py"


def _entregar_payload(args: argparse.Namespace) -> None:
    """Sube el payload a la VM y de ahí al contenedor (la imagen no trae scripts/)."""
    scp = subprocess.run(
        ["scp", "-q", "-o", "BatchMode=yes", "-i", str(args.llave),
         str(PAYLOAD), f"{destino(args)}:{REMOTO_TMP}"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120,
    )
    exigir_ok(scp, "subir el payload a la VM por scp")
    r = remoto(args, (
        f"cd {DIR_REMOTO} && "
        f"sudo docker compose cp {REMOTO_TMP} app:{EN_CONTENEDOR} && "
        f"rm -f {REMOTO_TMP}"
    ), timeout=90)
    exigir_ok(r, "copiar el payload al contenedor del app")


def _correr(args: argparse.Namespace, accion: str) -> int:
    r = remoto(args, (
        f"cd {DIR_REMOTO} && sudo docker compose exec -T app "
        f"/app/.venv/bin/python {EN_CONTENEDOR} {accion}"
    ), timeout=180)
    salida = (r.stdout or "").strip()
    if salida:
        print(salida)
    if r.returncode != 0:
        detalle = (r.stderr or "").strip()
        if detalle:
            # Cola del traceback: la causa real (p.ej. una violación de FK) va al
            # final, y una sola línea no alcanza para diagnosticar.
            print("\n".join(detalle.splitlines()[-12:]))
    return r.returncode


def _borrar_payload(args: argparse.Namespace) -> None:
    # -u root porque el contenedor corre como usuario sin permiso sobre /tmp ajeno.
    remoto(args, (
        f"cd {DIR_REMOTO} && sudo docker compose exec -T -u root app "
        f"rm -f {EN_CONTENEDOR}"
    ), timeout=60)


def cmd_accion(args: argparse.Namespace) -> int:
    if args.accion == "sembrar" and not args.si:
        print("Voy a ESCRIBIR en la base de producción: 5 clientes de demo con "
              "teléfonos ficticios (+1 555 555-01XX), sus préstamos, un pago "
              "aprobado, un pago pendiente y un convenio pendiente.")
        print("Todo queda marcado como SEED_DEMO y se borra con: "
              "python scripts/seed_demo.py limpiar")
        if not confirmar("¿Continuar?"):
            return 1
    if args.accion == "limpiar" and not args.si:
        print("Voy a BORRAR de producción todo lo marcado SEED_DEMO "
              "(clientes de demo, sus préstamos, pagos, convenios y recordatorios).")
        print("Los datos reales no se tocan: el borrado filtra por esa marca.")
        if not confirmar("¿Continuar?"):
            return 1

    _entregar_payload(args)
    try:
        codigo = _correr(args, args.accion)
    finally:
        _borrar_payload(args)

    if codigo == 0 and args.accion == "sembrar":
        print("\n[!] Recuerda: uno de los préstamos de demo está vencido, así que "
              "el escaneo de las 9:00 intentará escribirle cada pocos días.")
        print("    Van a números ficticios (Meta los rechaza, nadie los recibe), "
              "pero ensucian el conteo de 'failed'. Borra la demo cuando termines.")
    return codigo


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Sembrar/borrar datos de demostración en la base de producción.")
    parser.add_argument("accion", choices=["sembrar", "estado", "limpiar"])
    parser.add_argument("--vm", default=VM_IP, help="ip o usuario@ip de la VM")
    parser.add_argument("--llave", default=str(LLAVE_DEFAULT), type=pathlib.Path,
                        help="llave privada SSH")
    parser.add_argument("--si", action="store_true",
                        help="no preguntar confirmación (para automatizar)")
    args = parser.parse_args()
    return cmd_accion(args)


if __name__ == "__main__":
    sys.exit(main())
