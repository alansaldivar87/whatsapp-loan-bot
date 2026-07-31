"""All user-facing text — neutral Mexican Spanish, tú (NO voseo).

Centralized so wording stays consistent and is easy to review. WhatsApp markdown:
*bold* uses single asterisks; ``` fences render monospace (used for the tabulador).

Two voices live here:
- Admin texts: the lender operating the bot (menus, flows, approvals).
- Client texts: the borrower talking to the bot (saldo, tabla, pagué, arreglo).
"""

from __future__ import annotations

import math
from datetime import date

from loanbot.models import PaymentFrequency

# --- General ---
MENU = (
    "👋 *Bot de préstamos*\n\n"
    "Elige una opción:\n"
    "• *nuevo* — registrar un préstamo\n"
    "• *lista* — ver préstamos activos\n"
    "• *tabla* — ver el plan de pagos de un préstamo\n"
    "• *recordar* — enviar un recordatorio ahora\n"
    "• *pagado* — marcar uno como pagado\n"
    "• *interes* — renegociar la tasa (ej. *interes 3 5*)\n"
    "• *pendientes* — solicitudes de clientes por aprobar\n"
    "• *cancelar* — cancelar un préstamo\n\n"
    "También entiendo frases como «préstamo nuevo» o «ver clientes».\n"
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


def ask_interest(default_rate: float) -> str:
    rate = f"{default_rate:g}"
    return (
        f"¿Con qué tasa de interés? Escribe el porcentaje (ej. *{rate}*), "
        f"*0* si es sin interés, u *ok* para usar el {rate}% de siempre."
    )


ASK_INSTALLMENTS = (
    "¿En cuántos pagos lo va a abonar? Escribe el número (ej. *4*) "
    "u *ok* si es un solo pago."
)
ASK_FREQUENCY = (
    "¿Cada cuándo paga?\n"
    "• *semanal*\n"
    "• *quincenal*\n"
    "• *mensual*"
)
ASK_DUE = "¿Cuál es la fecha del primer pago? (DD/MM/AAAA)"

BAD_PHONE = "No reconocí ese número. Incluye la lada o el código de país, o escribe *salir*."
BAD_AMOUNT = "El monto debe ser un número mayor a cero, ej. 500.  (o *salir*)"
BAD_INTEREST = (
    "No reconocí la tasa. Escribe solo el número del porcentaje, "
    "ej. *10*, o *0* sin interés.  (o *salir*)"
)
BAD_INSTALLMENTS = "Escribe cuántos pagos serán, de 1 a 120, ej. *4*.  (o *salir*)"
BAD_FREQUENCY = "Responde *semanal*, *quincenal* o *mensual*.  (o *salir*)"
BAD_DATE = "No reconocí la fecha. Usa DD/MM/AAAA, ej. 20/06/2026.  (o *salir*)"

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


FREQ_LABEL = {
    PaymentFrequency.UNICO: "pago único",
    PaymentFrequency.SEMANAL: "semanal",
    PaymentFrequency.QUINCENAL: "quincenal",
    PaymentFrequency.MENSUAL: "mensual",
}


def confirm_new_loan(
    name: str,
    phone: str,
    amount: float,
    rate: float,
    total: float,
    installments: int,
    frequency: PaymentFrequency,
    cuota: float,
    due: date,
    already_overdue: bool,
) -> str:
    plan = (
        f"💵 {fmt_money(amount)} + {rate:g}% = *{fmt_money(total)}*\n"
        if rate > 0
        else f"💵 {fmt_money(amount)} (sin interés)\n"
    )
    if installments > 1:
        plan += (
            f"📆 {installments} pagos de {fmt_money(cuota)} "
            f"({FREQ_LABEL[frequency]})\n"
            f"📅 primer pago {fmt_date(due)}\n"
        )
    else:
        plan += f"📅 vence {fmt_date(due)}\n"
    warning = (
        "\n⚠️ Esa fecha ya pasó: entrará como *cartera vencida* "
        "y el bot lo cobrará como vencido.\n"
        if already_overdue
        else ""
    )
    return (
        "Confirma el préstamo:\n\n"
        f"👤 {name}\n"
        f"📱 {phone}\n"
        f"{plan}{warning}\n"
        "Responde *sí* o *no*."
    )


def loan_created(pre_due_days: int) -> str:
    return (
        "✅ Préstamo registrado. "
        f"Le recordaré {pre_due_days} días antes y el día del vencimiento."
    )


LOAN_CREATED_OVERDUE = (
    "✅ Préstamo registrado como *vencido* (cartera vencida). "
    "El bot lo cobrará con los recordatorios de vencidos."
)

# --- Flow: lista ---
LIST_EMPTY = "No tienes préstamos activos. Escribe *nuevo* para registrar uno."


def list_header() -> str:
    return "*Préstamos activos:*\n"


def list_line(loan_id: int, name: str, amount: float, due: date, overdue: bool) -> str:
    flag = "  ⚠️ VENCIDO" if overdue else ""
    return f"#{loan_id}  {name} · {fmt_money(amount)} · vence {fmt_date(due)}{flag}"


# --- Selecting a loan (pagado / cancelar / recordar / tabla / interes) ---
ASK_REF_PAGADO = "¿Cuál préstamo quedó pagado? Escribe el número o el nombre (ej. *3* o *Juan*)."
ASK_REF_CANCELAR = "¿Cuál préstamo quieres cancelar? Escribe el número o el nombre."
ASK_REF_RECORDAR = "¿A quién le envío un recordatorio? Escribe el número o el nombre."
ASK_REF_TABLA = "¿De cuál préstamo quieres la tabla? Escribe el número o el nombre."


def not_found(ref: str) -> str:
    return (
        f"No encontré ningún préstamo activo que coincida con «{ref}». "
        "Escribe *lista* para verlos, o *salir* para cancelar."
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


# --- Tabla / amortización ---
def amortization_message(
    name: str, total: float, rate: float, table: str
) -> str:
    rate_line = f" ({rate:g}% de interés)" if rate > 0 else ""
    return (
        f"*Plan de pagos de {name}*\n"
        f"Total a pagar: {fmt_money(total)}{rate_line}\n\n"
        f"```{table}```"
    )


# --- Interes (renegotiation) ---
USAGE_INTERES = (
    "Para renegociar la tasa escribe: *interes <préstamo> <tasa>*\n"
    "Ej. *interes 3 5* deja el préstamo #3 al 5%. La tasa puede ser 0."
)


def confirm_interest(
    name: str, old_rate: float, new_rate: float, new_total: float
) -> str:
    return (
        f"¿Cambio la tasa del préstamo de *{name}* de {old_rate:g}% a "
        f"*{new_rate:g}%*? Nuevo total a pagar: {fmt_money(new_total)}.\n\n"
        "Responde *sí* o *no*."
    )


def interest_done(name: str, new_rate: float, new_total: float) -> str:
    return (
        f"✅ Listo: el préstamo de *{name}* quedó al {new_rate:g}%. "
        f"Total a pagar: {fmt_money(new_total)}."
    )


def interest_paid_off(name: str) -> str:
    return (
        f"Con la nueva tasa, *{name}* ya cubrió todo lo que debía: "
        "marqué el préstamo como *liquidado*."
    )


BAD_INTEREST_CMD = "La tasa debe ser un número entre 0 y 100, ej. *interes 3 5*."

# --- Pendientes (approval queue) ---
PENDING_EMPTY = "No hay solicitudes pendientes. 🎉"


def pending_header() -> str:
    return "*Solicitudes pendientes:*\n"


def pending_payment_line(
    payment_id: int, client: str, amount: float, loan_id: int
) -> str:
    return (
        f"💰 *p{payment_id}* — {client} reporta pago de {fmt_money(amount)} "
        f"(préstamo #{loan_id})"
    )


def pending_arrangement_line(
    arrangement_id: int, client: str, proposed: date, loan_id: int
) -> str:
    return (
        f"🤝 *a{arrangement_id}* — {client} pide mover el pago al "
        f"{fmt_date(proposed)} (préstamo #{loan_id})"
    )


PENDING_FOOTER = (
    "\nResponde *aprobar p1* / *rechazar p1* (pagos) "
    "o *aprobar a1* / *rechazar a1* (arreglos)."
)

USAGE_APPROVE = (
    "Dime cuál solicitud, ej. *aprobar p3* o *rechazar a1*. "
    "Escribe *pendientes* para verlas."
)

ONLY_SUPER_ADMIN = (
    "Solo el dueño (super admin) puede aprobar o rechazar solicitudes. "
    "Escribe *pendientes* para verlas."
)


def request_not_found(ref: str) -> str:
    return (
        f"No encontré la solicitud pendiente «{ref}». "
        "Escribe *pendientes* para ver las que siguen abiertas."
    )


# Notifications the super admin receives when a client files a request.
def payment_request_admin(
    payment_id: int, client: str, amount: float, loan_id: int, balance: float
) -> str:
    return (
        f"💰 Nueva solicitud *p{payment_id}*: {client} reporta un pago de "
        f"{fmt_money(amount)} del préstamo #{loan_id} (saldo actual "
        f"{fmt_money(balance)}).\n\n"
        f"Responde *aprobar p{payment_id}* o *rechazar p{payment_id}*."
    )


def arrangement_request_admin(
    arrangement_id: int, client: str, proposed: date, loan_id: int, note: str | None
) -> str:
    extra = f"\n📝 «{note}»" if note else ""
    return (
        f"🤝 Nueva solicitud *a{arrangement_id}*: {client} pide mover el pago "
        f"del préstamo #{loan_id} al {fmt_date(proposed)}.{extra}\n\n"
        f"Responde *aprobar a{arrangement_id}* o *rechazar a{arrangement_id}*."
    )


# Acks to the admin after deciding.
def payment_decided_admin(payment_id: int, client: str, approved: bool,
                          balance: float, paid_off: bool) -> str:
    if not approved:
        return f"🚫 Rechazaste el pago p{payment_id} de {client}. Le avisé."
    if paid_off:
        return (
            f"✅ Aprobaste el pago p{payment_id}. El préstamo de {client} quedó "
            "*liquidado*. Le avisé."
        )
    return (
        f"✅ Aprobaste el pago p{payment_id} de {client}. "
        f"Saldo restante: {fmt_money(balance)}. Le avisé."
    )


def arrangement_decided_admin(
    arrangement_id: int, client: str, approved: bool, proposed: date
) -> str:
    if approved:
        return (
            f"✅ Aprobaste el arreglo a{arrangement_id}: el pago de {client} "
            f"se movió al {fmt_date(proposed)}. Le avisé."
        )
    return f"🚫 Rechazaste el arreglo a{arrangement_id} de {client}. Le avisé."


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


# =============================== CLIENT-FACING ===============================
def client_menu(name: str, balance: float, due: date, overdue: bool) -> str:
    state = (
        f"⚠️ tu pago venció el {fmt_date(due)}"
        if overdue
        else f"tu próximo pago vence el {fmt_date(due)}"
    )
    return (
        f"Hola {name} 👋 Tu saldo es *{fmt_money(balance)}* y {state}.\n\n"
        "Puedo ayudarte con:\n"
        "• *saldo* — cuánto debes y tus pagos\n"
        "• *tabla* — tu plan de pagos\n"
        "• *pagué* — reportar un pago que ya hiciste\n"
        "• *arreglo* — proponer una nueva fecha de pago"
    )


def client_no_loans(name: str) -> str:
    return (
        f"Hola {name} 👋 No tienes ningún préstamo pendiente por pagar. "
        "¡Gracias!"
    )


def client_saldo(
    name: str,
    total: float,
    paid: float,
    balance: float,
    pending_amount: float,
    due: date,
    overdue: bool,
) -> str:
    lines = [
        f"*Tu estado de cuenta, {name}:*",
        f"Total del préstamo: {fmt_money(total)}",
        f"Pagado y confirmado: {fmt_money(paid)}",
    ]
    if pending_amount > 0:
        lines.append(f"Pagos por confirmar: {fmt_money(pending_amount)}")
    lines.append(f"*Saldo: {fmt_money(balance)}*")
    lines.append(
        f"⚠️ Venció el {fmt_date(due)} — ponte al corriente o pide un *arreglo*."
        if overdue
        else f"Próximo vencimiento: {fmt_date(due)}."
    )
    return "\n".join(lines)


ASK_PAYMENT_AMOUNT = "¡Qué bien! 🙌 ¿De cuánto fue tu pago? (en pesos, ej. 500)"


def confirm_payment_report(amount: float) -> str:
    return (
        f"¿Confirmo que hiciste un pago de *{fmt_money(amount)}*?\n\n"
        "Responde *sí* o *no*."
    )


def payment_reported_client(amount: float) -> str:
    return (
        f"📨 Registré tu pago de {fmt_money(amount)} y lo mandé a confirmar. "
        "Te aviso en cuanto quede aplicado. ¡Gracias!"
    )


def payment_approved_client(amount: float, balance: float) -> str:
    return (
        f"✅ Tu pago de {fmt_money(amount)} quedó confirmado. "
        f"Tu saldo es *{fmt_money(balance)}*. ¡Gracias!"
    )


def payment_paid_off_client(amount: float) -> str:
    return (
        f"🎉 Tu pago de {fmt_money(amount)} quedó confirmado y tu préstamo está "
        "*liquidado*. ¡Gracias por tu puntualidad!"
    )


def payment_rejected_client(amount: float) -> str:
    return (
        f"😕 No pudimos confirmar tu pago de {fmt_money(amount)}. "
        "Si crees que es un error, responde por aquí para aclararlo."
    )


ASK_ARRANGEMENT_DATE = (
    "Entiendo 🤝 ¿Para qué fecha propones tu pago? (DD/MM/AAAA)"
)

ARRANGEMENT_DATE_PAST = (
    "Esa fecha ya pasó. Propón una fecha futura (DD/MM/AAAA).  (o *salir*)"
)


def confirm_arrangement_client(proposed: date) -> str:
    return (
        f"¿Propongo mover tu pago al *{fmt_date(proposed)}*?\n\n"
        "Responde *sí* o *no*."
    )


def arrangement_reported_client(proposed: date) -> str:
    return (
        f"📨 Listo, propuse tu pago para el {fmt_date(proposed)}. "
        "Te aviso en cuanto quede autorizado."
    )


def arrangement_approved_client(proposed: date) -> str:
    return (
        f"✅ Tu arreglo quedó autorizado: tu pago ahora vence el "
        f"*{fmt_date(proposed)}*. ¡Gracias!"
    )


ARRANGEMENT_REJECTED_CLIENT = (
    "😕 Tu propuesta de arreglo no fue autorizada por ahora. "
    "Responde por aquí si quieres proponer otra fecha."
)


# --- Parámetros de la plantilla `actualizacion_cuenta` ---
# El cuerpo aprobado es:
#   "Hola {{1}} 👋 Actualización de tu préstamo: {{2}} Tu saldo actual es de {{3}}.
#    Responde *saldo* para ver el detalle."
# {{2}} es una frase corta, sin saltos de línea ni asteriscos: Meta rechaza los
# parámetros con formato o con más de 4 espacios seguidos.
def update_param_payment_approved(amount: float) -> str:
    return f"confirmamos tu pago de {fmt_money(amount)}."


def update_param_payment_paid_off(amount: float) -> str:
    return f"confirmamos tu pago de {fmt_money(amount)} y tu préstamo quedó liquidado."


def update_param_payment_rejected(amount: float) -> str:
    return f"no pudimos confirmar tu pago de {fmt_money(amount)}."


def update_param_arrangement_approved(proposed: date) -> str:
    return f"tu arreglo fue autorizado y tu pago ahora vence el {fmt_date(proposed)}."


UPDATE_PARAM_ARRANGEMENT_REJECTED = "tu propuesta de arreglo no fue autorizada por ahora."


def client_pick_loan(lines: list[str]) -> str:
    body = "\n".join(lines)
    return (
        "Tienes más de un préstamo. ¿De cuál hablamos? "
        "Escribe el *número*:\n\n"
        f"{body}"
    )


CLIENT_UNKNOWN = (
    "No entendí 🙈 Puedo ayudarte con *saldo*, *tabla*, *pagué* o *arreglo*."
)

# --- Admin: probar como cliente ---
AS_CLIENT_ON = (
    "🧪 Modo cliente activado: te responderé como si fueras el cliente "
    "registrado con tu número. Escribe *salir* para volver a ser admin."
)
AS_CLIENT_NOT_CUSTOMER = (
    "Tu número no está registrado como cliente, así que no puedo simularlo. "
    "Registra un préstamo con tu número primero."
)
