#!/usr/bin/env python3
"""Datos de prueba, ejecutado DENTRO del contenedor del app.

No se corre a mano: lo entrega `scripts/seed_demo.py`, que lo copia al
contenedor y lo ejecuta con el intérprete del app (donde `loanbot` importa y la
conexión a Postgres ya está configurada).

Dos sembrados independientes, cada uno con su propia marca:

* ``SEED_DEMO``  — 5 clientes ficticios con toda la casuística de la cartera.
* ``PRUEBA_ADMIN`` — el propio admin dado de alta como deudor, para probar el
  lado cliente desde su celular real (con ``probar`` en WhatsApp).

Garantías de seguridad, porque esto escribe en la base de producción:

1. Cada fila sembrada lleva la marca en ``notes`` — tanto en el `customer` como
   en el `loan`. La app nunca escribe ese campo. El borrado filtra préstamos por
   ``loan.notes``, así que si el cliente marcado llegara a tener un préstamo
   real, ese préstamo no se toca (y el cliente tampoco se borra).
2. Los teléfonos de la demo usan el rango ficticio +1 (555) 555-01XX, reservado
   por el NANP y jamás asignado a una persona. Si el escaneo diario intentara
   escribirles, Meta rechaza el envío y nadie recibe nada. La excepción es
   ``PRUEBA_ADMIN``: ese sí es un número real, y es a propósito — es el del
   admin, que ya recibe mensajes del bot.
"""

from __future__ import annotations

import sys
from datetime import timedelta

from sqlmodel import Session, select

from loanbot import crud
from loanbot.amortization import loan_schedule
from loanbot.config import get_settings
from loanbot.db import engine
from loanbot.models import (
    ApprovalStatus,
    Arrangement,
    Customer,
    Loan,
    LoanStatus,
    Payment,
    PaymentFrequency,
    ReminderLog,
)
from loanbot.phones import to_e164
from loanbot.reminders import plan_reminders, today_in_tz

MARCA_DEMO = "SEED_DEMO"
MARCA_YO = "PRUEBA_ADMIN"


def _clientes(session: Session, marca: str) -> list[Customer]:
    rows = session.exec(
        select(Customer).where(Customer.notes == marca).order_by(Customer.id)  # type: ignore[arg-type]
    ).all()
    return list(rows)


def _prestamos(session: Session, marca: str) -> list[Loan]:
    """Filtra por la marca del préstamo, no por su dueño: así un cliente marcado
    que además tenga un préstamo real conserva ese préstamo intacto."""
    rows = session.exec(
        select(Loan).where(Loan.notes == marca).order_by(Loan.id)  # type: ignore[arg-type]
    ).all()
    return list(rows)


def _cliente(session: Session, nombre: str, telefono: str, marca: str) -> Customer:
    cliente = crud.get_or_create_customer(session, nombre, telefono)
    cliente.notes = marca  # la marca es lo único que hace reversible este sembrado
    session.add(cliente)
    session.commit()
    session.refresh(cliente)
    return cliente


def _marcar(session: Session, prestamo: Loan, marca: str) -> Loan:
    prestamo.notes = marca
    session.add(prestamo)
    session.commit()
    session.refresh(prestamo)
    return prestamo


def _silenciar_hoy(session: Session, ids: list[int]) -> int:
    """Reclama la fila de auditoría de los recordatorios que hoy tocarían a estos
    préstamos, con la misma función que usa el runner: ese (loan, kind, sent_on)
    es exactamente el candado de idempotencia, así que el escaneo no envía nada."""
    settings = get_settings()
    hoy = today_in_tz(settings)
    silenciados = 0
    for p in plan_reminders(session, settings, hoy):
        if p.loan_id in ids and crud.record_reminder(
            session, p.loan_id, p.kind, hoy, p.text
        ):
            silenciados += 1
    return silenciados


def sembrar(session: Session) -> int:
    previos = _clientes(session, MARCA_DEMO)
    if previos:
        print(f"[!] Ya hay {len(previos)} cliente(s) de demo sembrados. "
              "Corre 'limpiar' antes de volver a sembrar.")
        return 2

    settings = get_settings()
    hoy = today_in_tz(settings)
    tasa = settings.default_interest_rate
    creados: list[int] = []

    # 1) A plazos, primer abono en 3 días -> dispara el recordatorio PREVIO y luce
    #    el tabulador completo (4 cuotas quincenales).
    lucia = _cliente(session, "Lucía Herrera (demo)", "+15555550101", MARCA_DEMO)
    assert lucia.id is not None
    p1 = crud.create_loan(
        session, lucia.id, 6000.0, hoy + timedelta(days=3),
        interest_rate=tasa, installments=4, frequency=PaymentFrequency.QUINCENAL,
    )

    # 2) Cartera vencida: venció hace 12 días, con un convenio propuesto por el
    #    cliente esperando el visto bueno del super admin.
    ramon = _cliente(session, "Ramón Ortega (demo)", "+15555550102", MARCA_DEMO)
    assert ramon.id is not None
    p2 = crud.create_loan(
        session, ramon.id, 2500.0, hoy - timedelta(days=12),
        interest_rate=tasa, installments=1, frequency=PaymentFrequency.UNICO,
        status=LoanStatus.OVERDUE,
    )
    assert p2.id is not None
    crud.create_arrangement(
        session, p2.id, hoy + timedelta(days=7), ramon.phone_e164,
        note="Pide una semana más (demo)",
    )

    # 3) Abono parcial YA aprobado: el saldo bajó y el próximo recordatorio
    #    apunta a la cuota 2, no a la 1.
    beatriz = _cliente(session, "Beatriz Solís (demo)", "+15555550103", MARCA_DEMO)
    assert beatriz.id is not None
    p3 = crud.create_loan(
        session, beatriz.id, 4000.0, hoy + timedelta(days=10),
        interest_rate=tasa, installments=3, frequency=PaymentFrequency.MENSUAL,
    )
    assert p3.id is not None
    # El monto exacto de la cuota 1 sale del tabulador, no de aritmética a mano:
    # así `next_unpaid` avanza limpio a la cuota 2 sin centavos colgando.
    abono = crud.create_payment(
        session, p3.id, loan_schedule(p3)[0].amount, beatriz.phone_e164,
        note="Primera mensualidad (demo)",
    )
    assert abono.id is not None
    crud.decide_payment(session, abono.id, ApprovalStatus.APPROVED)

    # 4) Pago reportado por el cliente y PENDIENTE: es lo que sale en 'pendientes'
    #    y lo que el super admin aprueba o rechaza.
    ernesto = _cliente(session, "Ernesto Vidal (demo)", "+15555550104", MARCA_DEMO)
    assert ernesto.id is not None
    p4 = crud.create_loan(
        session, ernesto.id, 1800.0, hoy + timedelta(days=5),
        interest_rate=0.0, installments=1, frequency=PaymentFrequency.UNICO,
    )
    assert p4.id is not None
    crud.create_payment(
        session, p4.id, 1800.0, ernesto.phone_e164,
        note="Depósito reportado por el cliente (demo)",
    )

    # 5) Historial: préstamo liquidado, para que 'estado' no se vea vacío de pasado.
    sofia = _cliente(session, "Sofía Navarro (demo)", "+15555550105", MARCA_DEMO)
    assert sofia.id is not None
    p5 = crud.create_loan(
        session, sofia.id, 900.0, hoy - timedelta(days=20),
        interest_rate=0.0, installments=1, frequency=PaymentFrequency.UNICO,
        status=LoanStatus.PAID,
    )
    assert p5.id is not None
    liquidado = crud.create_payment(
        session, p5.id, 900.0, sofia.phone_e164, note="Liquidado (demo)",
    )
    assert liquidado.id is not None
    crud.decide_payment(session, liquidado.id, ApprovalStatus.APPROVED)

    for prestamo in (p1, p2, p3, p4, p5):
        _marcar(session, prestamo, MARCA_DEMO)
        assert prestamo.id is not None
        creados.append(prestamo.id)

    silenciados = _silenciar_hoy(session, creados)

    print(f"[OK] Sembrados 5 clientes y {len(creados)} préstamos "
          f"(ids {creados[0]}-{creados[-1]}).")
    print(f"     Recordatorios de hoy neutralizados: {silenciados}.")
    return 0


def yo(session: Session) -> int:
    """Da de alta al admin como deudor, para que pruebe el lado cliente con
    'probar' desde su propio WhatsApp. Sin un préstamo ACTIVE el modo cliente
    solo sabe contestar "no tienes ningún préstamo pendiente", así que aquí va
    uno completo: 3 cuotas quincenales con el interés de la casa."""
    previos = _clientes(session, MARCA_YO)
    if previos:
        c = previos[0]
        print(f"[!] El admin ya está dado de alta como deudor: #{c.id} {c.name} "
              f"{c.phone_e164}. Corre 'limpiar-yo' antes de volver a darlo de alta.")
        return 2

    settings = get_settings()
    crudo = settings.admin_phones[0] if settings.admin_phones else ""
    if not crudo:
        print("[X] ADMIN_PHONES está vacío en el .env del servidor: no sé a quién "
              "dar de alta.")
        return 1
    # El match del webhook es igualdad de cadena contra el E.164 canónico, así que
    # el teléfono tiene que pasar por el MISMO normalizador o 'probar' no lo halla.
    telefono = to_e164(crudo, settings.default_country)
    if telefono is None:
        print(f"[X] No pude normalizar el teléfono del admin ({crudo!r}) a E.164.")
        return 1

    existente = crud.find_customer_by_phone(session, telefono)
    if existente is not None:
        # Llegó aquí sin la marca: es una fila real (o de otro sembrado). No la toco.
        print(f"[!] Ya existe un cliente con ese teléfono: #{existente.id} "
              f"{existente.name} (notes={existente.notes!r}). No lo modifico.")
        return 2

    hoy = today_in_tz(settings)
    cliente = _cliente(session, "Prueba (admin como deudor)", telefono, MARCA_YO)
    assert cliente.id is not None
    prestamo = crud.create_loan(
        session, cliente.id, 3000.0, hoy + timedelta(days=5),
        interest_rate=settings.default_interest_rate, installments=3,
        frequency=PaymentFrequency.QUINCENAL,
    )
    _marcar(session, prestamo, MARCA_YO)
    assert prestamo.id is not None

    silenciados = _silenciar_hoy(session, [prestamo.id])
    cuota = loan_schedule(prestamo)[0]

    print(f"[OK] Admin dado de alta como deudor: cliente #{cliente.id} "
          f"{telefono}, préstamo #{prestamo.id}.")
    print(f"     $3,000 al {settings.default_interest_rate:g}% en 3 cuotas "
          f"quincenales de ${cuota.amount:,.2f}; la 1ª vence {cuota.due}.")
    print(f"     Recordatorios de hoy neutralizados: {silenciados}.")
    print("     Desde tu WhatsApp: 'salir' (por si hay un flujo abierto), luego "
          "'probar' para entrar en modo cliente, y 'salir' para volver a admin.")
    return 0


def _resumen(session: Session, marca: str, titulo: str) -> None:
    clientes = _clientes(session, marca)
    prestamos = _prestamos(session, marca)
    if not clientes and not prestamos:
        print(f"{titulo}: nada sembrado.")
        return
    ids = [p.id for p in prestamos if p.id is not None]
    pagos = list(session.exec(
        select(Payment).where(Payment.loan_id.in_(ids)).order_by(Payment.id)  # type: ignore[attr-defined,arg-type]
    ).all()) if ids else []
    convenios = list(session.exec(
        select(Arrangement).where(Arrangement.loan_id.in_(ids))  # type: ignore[attr-defined]
        .order_by(Arrangement.id)  # type: ignore[arg-type]
    ).all()) if ids else []
    recordatorios = list(session.exec(
        select(ReminderLog).where(ReminderLog.loan_id.in_(ids))  # type: ignore[attr-defined]
        .order_by(ReminderLog.id)  # type: ignore[arg-type]
    ).all()) if ids else []

    por_cliente = {c.id: c for c in clientes}
    print(f"{titulo}: clientes {len(clientes)} | préstamos {len(prestamos)} | "
          f"pagos {len(pagos)} | convenios {len(convenios)} | "
          f"recordatorios {len(recordatorios)}")
    print("-" * 78)
    for p in prestamos:
        c = por_cliente.get(p.customer_id)
        nombre = c.name if c else "?"
        telefono = c.phone_e164 if c else "?"
        print(f"  #{p.id:<3} {nombre:<26} {telefono:<14} "
              f"${p.principal:>9,.2f}  {p.installments}x {p.frequency.value:<9} "
              f"vence {p.due_date}  {p.status.value}")
    for pago in pagos:
        print(f"  pago p{pago.id} → préstamo #{pago.loan_id}  "
              f"${pago.amount:,.2f}  {pago.status.value}")
    for conv in convenios:
        print(f"  convenio c{conv.id} → préstamo #{conv.loan_id}  "
              f"nueva fecha {conv.proposed_due_date}  {conv.status.value}")


def estado(session: Session) -> int:
    _resumen(session, MARCA_DEMO, "Demo (SEED_DEMO)")
    print()
    _resumen(session, MARCA_YO, "Admin como deudor (PRUEBA_ADMIN)")
    return 0


def _limpiar(session: Session, marca: str) -> int:
    clientes = _clientes(session, marca)
    prestamos = _prestamos(session, marca)
    if not clientes and not prestamos:
        print(f"No hay nada marcado {marca} que borrar.")
        return 0
    ids = [p.id for p in prestamos if p.id is not None]

    borrados = {"pagos": 0, "convenios": 0, "recordatorios": 0,
                "prestamos": 0, "clientes": 0}
    # Los modelos no declaran relationships, así que el unit of work de SQLAlchemy no
    # deduce el orden de las llaves foráneas: hay que hacer flush entre cada nivel o
    # intenta borrar el customer antes que su loan y Postgres lo rechaza.
    if ids:
        for modelo, clave in ((Payment, "pagos"), (Arrangement, "convenios"),
                              (ReminderLog, "recordatorios")):
            filas = session.exec(
                select(modelo).where(modelo.loan_id.in_(ids))  # type: ignore[attr-defined]
            ).all()
            for fila in filas:
                session.delete(fila)
                borrados[clave] += 1
        session.flush()
        for prestamo in prestamos:
            session.delete(prestamo)
            borrados["prestamos"] += 1
        session.flush()

    conservados: list[str] = []
    for cliente in clientes:
        # Un préstamo sin marca colgando del cliente es un préstamo REAL: en ese caso
        # el cliente se queda (solo le quitamos la marca) para no perder su historia.
        restantes = session.exec(
            select(Loan).where(Loan.customer_id == cliente.id)
        ).all()
        if restantes:
            cliente.notes = None
            session.add(cliente)
            conservados.append(f"#{cliente.id} {cliente.name}")
            continue
        crud.clear_state(session, cliente.phone_e164)  # por si quedó en modo cliente
        session.delete(cliente)
        borrados["clientes"] += 1
    session.commit()

    print("[OK] Borrado: " + ", ".join(f"{v} {k}" for k, v in borrados.items()))
    if conservados:
        print("[!] Conservé estos clientes porque tienen préstamos NO marcados "
              "(reales): " + ", ".join(conservados))
    return 0


def limpiar(session: Session) -> int:
    return _limpiar(session, MARCA_DEMO)


def limpiar_yo(session: Session) -> int:
    return _limpiar(session, MARCA_YO)


def main() -> int:
    accion = sys.argv[1] if len(sys.argv) > 1 else "estado"
    acciones = {
        "sembrar": sembrar,
        "yo": yo,
        "estado": estado,
        "limpiar": limpiar,
        "limpiar-yo": limpiar_yo,
    }
    if accion not in acciones:
        print(f"Acción desconocida: {accion} (usa {'|'.join(acciones)})")
        return 1
    with Session(engine) as session:
        return acciones[accion](session)


if __name__ == "__main__":
    sys.exit(main())
