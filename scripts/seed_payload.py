#!/usr/bin/env python3
"""Datos de demostración, ejecutado DENTRO del contenedor del app.

No se corre a mano: lo entrega `scripts/seed_demo.py`, que lo copia al
contenedor y lo ejecuta con el intérprete del app (donde `loanbot` importa y la
conexión a Postgres ya está configurada).

Dos garantías de seguridad, porque esto escribe en la base de producción:

1. Toda fila sembrada cuelga de un `customer` con ``notes = 'SEED_DEMO'``. La
   app nunca escribe ese campo, así que `limpiar` borra por esa marca sin
   posibilidad de tocar un cliente real.
2. Los teléfonos usan el rango ficticio +1 (555) 555-01XX, reservado por el
   NANP y jamás asignado a una persona. Si el escaneo diario intentara
   escribirles, Meta rechaza el envío y nadie recibe nada.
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
from loanbot.reminders import plan_reminders, today_in_tz

MARCA = "SEED_DEMO"


def _sembrados(session: Session) -> list[Customer]:
    rows = session.exec(
        select(Customer).where(Customer.notes == MARCA).order_by(Customer.id)  # type: ignore[arg-type]
    ).all()
    return list(rows)


def _prestamos_de(session: Session, clientes: list[Customer]) -> list[Loan]:
    ids = [c.id for c in clientes if c.id is not None]
    if not ids:
        return []
    rows = session.exec(
        select(Loan).where(Loan.customer_id.in_(ids)).order_by(Loan.id)  # type: ignore[attr-defined,arg-type]
    ).all()
    return list(rows)


def _cliente(session: Session, nombre: str, telefono: str) -> Customer:
    cliente = crud.get_or_create_customer(session, nombre, telefono)
    cliente.notes = MARCA  # la marca es lo único que hace reversible este sembrado
    session.add(cliente)
    session.commit()
    session.refresh(cliente)
    return cliente


def sembrar(session: Session) -> int:
    previos = _sembrados(session)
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
    lucia = _cliente(session, "Lucía Herrera (demo)", "+15555550101")
    assert lucia.id is not None
    p1 = crud.create_loan(
        session, lucia.id, 6000.0, hoy + timedelta(days=3),
        interest_rate=tasa, installments=4, frequency=PaymentFrequency.QUINCENAL,
    )

    # 2) Cartera vencida: venció hace 12 días, con un convenio propuesto por el
    #    cliente esperando el visto bueno del super admin.
    ramon = _cliente(session, "Ramón Ortega (demo)", "+15555550102")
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
    beatriz = _cliente(session, "Beatriz Solís (demo)", "+15555550103")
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
    ernesto = _cliente(session, "Ernesto Vidal (demo)", "+15555550104")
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
    sofia = _cliente(session, "Sofía Navarro (demo)", "+15555550105")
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
        assert prestamo.id is not None
        creados.append(prestamo.id)

    # El escaneo de hoy ya no tiene nada que enviarle a estos números ficticios:
    # reclamamos su fila de auditoría con la misma función que usa el runner, que
    # es exactamente el candado de idempotencia (loan, kind, sent_on).
    silenciados = 0
    for p in plan_reminders(session, get_settings(), hoy):
        if p.loan_id in creados and crud.record_reminder(
            session, p.loan_id, p.kind, hoy, p.text
        ):
            silenciados += 1

    print(f"[OK] Sembrados 5 clientes y {len(creados)} préstamos "
          f"(ids {creados[0]}-{creados[-1]}).")
    print(f"     Recordatorios de hoy neutralizados: {silenciados}.")
    return 0


def estado(session: Session) -> int:
    clientes = _sembrados(session)
    if not clientes:
        print("No hay datos de demo sembrados.")
        return 0
    prestamos = _prestamos_de(session, clientes)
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
    print(f"Clientes de demo: {len(clientes)} | préstamos: {len(prestamos)} | "
          f"pagos: {len(pagos)} | convenios: {len(convenios)} | "
          f"recordatorios: {len(recordatorios)}")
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
    return 0


def limpiar(session: Session) -> int:
    clientes = _sembrados(session)
    if not clientes:
        print("No hay datos de demo que borrar.")
        return 0
    prestamos = _prestamos_de(session, clientes)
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
    for cliente in clientes:
        session.delete(cliente)
        borrados["clientes"] += 1
    session.commit()

    print("[OK] Borrado: " + ", ".join(f"{v} {k}" for k, v in borrados.items()))
    return 0


def main() -> int:
    accion = sys.argv[1] if len(sys.argv) > 1 else "estado"
    acciones = {"sembrar": sembrar, "estado": estado, "limpiar": limpiar}
    if accion not in acciones:
        print(f"Acción desconocida: {accion} (usa sembrar|estado|limpiar)")
        return 1
    with Session(engine) as session:
        return acciones[accion](session)


if __name__ == "__main__":
    sys.exit(main())
