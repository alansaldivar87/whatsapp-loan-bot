"""All user-facing text — neutral Mexican Spanish, tú (NO voseo).

Centralized so wording stays consistent and is easy to review. WhatsApp markdown:
*bold* uses single asterisks.
"""

from __future__ import annotations

import math
from datetime import date

# --- General ---
MENU = (
    "👋 *Bot de préstamos*\n\n"
    "Elige una opción:\n"
    "• *nuevo* — registrar un préstamo\n"
    "• *lista* — ver préstamos activos\n"
    "• *pagado* — marcar uno como pagado\n"
    "• *recordar* — enviar un recordatorio ahora\n"
    "• *cancelar* — cancelar un préstamo\n\n"
    "En cualquier momento escribe *salir* para cancelar lo que estés haciendo."
)

NON_ADMIN = (
    "Hola 👋 Soy un asistente automático de recordatorios. "
    "Por aquí no puedo atender mensajes."
)

UNKNOWN = "No entendí eso. Escribe *menú* para ver las opciones."

ABORTED = "Listo, cancelé la operación. Escribe *menú* para ver las opciones."

ASK_YES_NO = "Responde *sí* o *no*, por favor."

# --- Flow: nuevo ---
ASK_NAME = "¿Cómo se llama el cliente?"
ASK_PHONE = "¿Cuál es su número de WhatsApp? Incluye el código de país."
ASK_AMOUNT = "¿De cuánto es el préstamo? (en pesos, ej. 500)"
ASK_DUE = "¿Cuál es la fecha de vencimiento? (DD/MM/AAAA)"

BAD_PHONE = "No reconocí ese número. Incluye la lada o el código de país, o escribe *salir*."
BAD_AMOUNT = "El monto debe ser un número mayor a cero, ej. 500.  (o *salir*)"
BAD_DATE = "No reconocí la fecha. Usa DD/MM/AAAA, ej. 20/06/2026.  (o *salir*)"
DATE_IN_PAST = "Esa fecha ya pasó. Escribe una fecha futura (DD/MM/AAAA).  (o *salir*)"

NOT_CONFIRMED = "De acuerdo, no lo registré. Escribe *nuevo* para empezar otra vez."


def fmt_date(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def fmt_money(amount: float, currency: str = "MXN") -> str:
    # Whole amounts read naturally as "$500"; amounts with cents must keep them —
    # rounding $500.75 to $501 in a payment reminder is a real-money bug.
    # Guard isfinite first: int(inf)/int(nan) raise, so never call int() on a
    # non-finite value (defense-in-depth — _parse_amount already rejects these).
    if math.isfinite(amount) and amount == int(amount):
        return f"${amount:,.0f} {currency}"
    return f"${amount:,.2f} {currency}"


def confirm_new_loan(name: str, phone: str, amount: float, due: date) -> str:
    return (
        "Confirma el préstamo:\n\n"
        f"👤 {name}\n"
        f"📱 {phone}\n"
        f"💵 {fmt_money(amount)}\n"
        f"📅 vence {fmt_date(due)}\n\n"
        "Responde *sí* o *no*."
    )


def loan_created(pre_due_days: int) -> str:
    return (
        "✅ Préstamo registrado. "
        f"Le recordaré {pre_due_days} días antes y el día del vencimiento."
    )


# --- Flow: lista ---
LIST_EMPTY = "No tienes préstamos activos. Escribe *nuevo* para registrar uno."


def list_header() -> str:
    return "*Préstamos activos:*\n"


def list_line(loan_id: int, name: str, amount: float, due: date, overdue: bool) -> str:
    flag = "  ⚠️ VENCIDO" if overdue else ""
    return f"#{loan_id}  {name} · {fmt_money(amount)} · vence {fmt_date(due)}{flag}"


# --- Selecting a loan (pagado / cancelar / recordar) ---
ASK_REF_PAGADO = "¿Cuál préstamo quedó pagado? Escribe el número o el nombre (ej. *3* o *Juan*)."
ASK_REF_CANCELAR = "¿Cuál préstamo quieres cancelar? Escribe el número o el nombre."
ASK_REF_RECORDAR = "¿A quién le envío un recordatorio? Escribe el número o el nombre."


def not_found(ref: str) -> str:
    return (
        f"No encontré ningún préstamo activo que coincida con «{ref}». "
        "Escribe *lista* para verlos."
    )


def multiple_matches(lines: list[str]) -> str:
    body = "\n".join(lines)
    return (
        "Encontré varios. Escribe el *número* exacto:\n\n"
        f"{body}"
    )


def confirm_paid(name: str, amount: float, due: date) -> str:
    return (
        f"¿Confirmas que *{name}* pagó {fmt_money(amount)} (vencía {fmt_date(due)})?\n\n"
        "Responde *sí* o *no*."
    )


def confirm_cancel(name: str, amount: float, due: date) -> str:
    return (
        f"¿Seguro que quieres *cancelar* el préstamo de *{name}* "
        f"({fmt_money(amount)}, vence {fmt_date(due)})?\n\n"
        "Responde *sí* o *no*."
    )


def paid_done(name: str) -> str:
    return f"✅ Marqué el préstamo de *{name}* como pagado."


def cancel_done(name: str) -> str:
    return f"🗑️ Cancelé el préstamo de *{name}*."


def reminder_sent(name: str) -> str:
    return f"📤 Recordatorio enviado a *{name}*."


# --- Reminder messages to customers (also reused by the daily scheduler) ---
def reminder_pre_due(name: str, amount: float, due: date, days: int) -> str:
    return (
        f"Hola {name} 👋 Te recuerdo que tu pago de {fmt_money(amount)} "
        f"vence en {days} días ({fmt_date(due)}). ¡Gracias!"
    )


def reminder_due(name: str, amount: float, due: date) -> str:
    return (
        f"Hola {name} 👋 Te recuerdo que tu pago de {fmt_money(amount)} "
        f"vence *hoy* ({fmt_date(due)}). ¡Gracias!"
    )


def reminder_overdue(name: str, amount: float, due: date) -> str:
    return (
        f"Hola {name} 👋 Tu pago de {fmt_money(amount)} venció el {fmt_date(due)} "
        "y sigue pendiente. Por favor ponte al corriente. ¡Gracias!"
    )
