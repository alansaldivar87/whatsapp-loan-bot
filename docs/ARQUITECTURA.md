# Arquitectura

Documento técnico para quien vaya a desarrollar, auditar o desplegar el bot. La visión
de producto está en el [README](../README.md); la operación del servidor en
[DEPLOY.md](DEPLOY.md).

## Vista general

Una sola aplicación FastAPI (Python 3.12, SQLModel sobre Postgres) recibe los mensajes
de WhatsApp por webhook, los procesa con un motor de comandos puro y responde por el
Graph API de Meta. Un scheduler embebido dispara el escaneo diario de recordatorios.
Todo corre en Docker Compose: `postgres` + `app`.

## Componentes

| Componente | Módulo | Responsabilidad |
|---|---|---|
| Webhook | `app/src/loanbot/webhook.py` | Handshake GET de Meta (verify token), **validación de firma `X-Hub-Signature-256`** (HMAC-SHA256 del cuerpo crudo con el app secret, comparación en tiempo constante), parseo defensivo de los payloads de Meta/Evolution a un `InboundMessage` normalizado, y despacho al motor de comandos. Siempre responde 200 ante payloads raros para evitar tormentas de reintentos. |
| Motor de comandos | `app/src/loanbot/commands.py` | Máquina de estados de los flujos guiados. `handle_message` es una **función pura**: (sesión de BD, settings, mensaje entrante) → lista de respuestas. Cero I/O de red adentro, lo que hace cada flujo testeable sin WhatsApp. Aquí viven los barandales: whitelist de admins, roles (admin / super admin / cliente), validación por campo, confirmación antes de cada cambio, `salir` siempre disponible, TTL de 12 h para flujos a medias. |
| Motor de recordatorios | `app/src/loanbot/reminders.py` | Partido en **planner puro** (`plan_reminders`: lee la BD y decide exactamente qué mandar hoy — sin red, sin escrituras) y **runner con efectos** (`run_reminders`: voltea préstamos vencidos a OVERDUE, envía con throttling y registra en `ReminderLog`). Idempotente por diseño (ver decisiones abajo). |
| Scheduler | `app/src/loanbot/scheduler.py` | APScheduler (`AsyncIOScheduler`) con un cron job diario a las `SEND_HOUR` en la zona configurada. El job se define **en código** y se re-registra en cada arranque (`replace_existing`), así no puede "perderse". `misfire_grace_time=3600`: si la app estaba caída a la hora de envío, dispara al volver dentro de la primera hora. |
| Adaptadores de proveedor | `wa.py` + `meta_client.py` / `evolution_client.py` / `console_client.py` | `make_wa_client(settings)` devuelve el cliente según `WHATSAPP_PROVIDER`. Los tres exponen la misma superficie (`async with`, `send_text`, `send_template` en meta, `is_connected`, `throttle_delay`), así que la lógica de negocio no sabe con qué proveedor habla. `meta` = producción (Graph API oficial), `console` = demo/pruebas offline (escribe a un archivo JSONL), `evolution` = legado no oficial (emparejamiento roto globalmente desde abril 2026). |
| Configuración | `config.py` | pydantic-settings sobre variables de entorno / `.env`. Falla **al arrancar** (no en runtime) si faltan credenciales de Meta con `WHATSAPP_PROVIDER=meta` o si `ADMIN_TOKEN` sigue en placeholder. |
| Textos | `messages_es_mx.py` | Todos los textos visibles (español MX, tú) en un solo módulo — un solo lugar que tocar para cambiar tono o idioma. |

## Flujo de un mensaje

```mermaid
sequenceDiagram
    autonumber
    participant U as Admin o cliente<br/>(WhatsApp)
    participant G as Meta Cloud API<br/>(graph.facebook.com)
    participant W as POST /webhook<br/>(FastAPI)
    participant E as Motor de comandos<br/>(handle_message, puro)
    participant DB as Postgres

    U->>G: mensaje de texto
    G->>W: POST firmado (X-Hub-Signature-256)
    W->>W: valida firma HMAC (rechaza 401 si no cuadra)
    W->>W: parseo defensivo → InboundMessage (E.164 normalizado)
    W->>E: handle_message(session, settings, msg)
    E->>DB: lee/escribe (rol, estado de flujo, préstamos, solicitudes)
    E-->>W: lista de Outgoing (a quién, qué texto)
    W->>G: send_text / send_template
    G->>U: respuesta del bot
```

Los recordatorios siguen el camino inverso: el scheduler (o `POST
/admin/run-reminders`) invoca `run_reminders`, que planea, reclama y envía por el mismo
adaptador de proveedor.

## Modelo de datos

```mermaid
erDiagram
    CUSTOMER ||--o{ LOAN : "tiene"
    LOAN ||--o{ PAYMENT : "abona"
    LOAN ||--o{ ARRANGEMENT : "renegocia"
    LOAN ||--o{ REMINDERLOG : "audita"
```

| Tabla | Qué guarda |
|---|---|
| `customer` | Cliente: nombre, `phone_e164` (canónico, indexado), notas. |
| `loan` | Préstamo: `principal`, moneda, **tasa de interés simple** (default 10%, editable por préstamo), **número de pagos** (default 1) y **frecuencia** (semanal / quincenal / mensual), fecha de vencimiento (del primer pago), `status` (`active` / `overdue` / `paid` / `cancelled`). El tabulador de cuotas (fecha, cuota, saldo) se deriva de estos campos. Se permite alta con fecha ya pasada: entra directo a la cadencia de vencidos (migración de cartera vencida). |
| `payment` | Pago reportado por un cliente (o registrado por un admin): monto, fecha, **estado de aprobación** (pendiente → aprobado/rechazado por el super admin). Solo los aprobados descuentan saldo. |
| `arrangement` | Arreglo de pago propuesto: nueva fecha, estado de aprobación. Solo al aprobarse ajusta el calendario del préstamo. |
| `reminderlog` | Una fila por recordatorio enviado, con **restricción única `(loan_id, kind, sent_on)`** — la garantía de idempotencia (ver abajo). |
| `admin` | Números autorizados a operar (respaldo en BD de la lista del entorno). |
| `convstate` | Progreso del flujo guiado por número (flow, step, draft JSON): un `nuevo` a medias sobrevive un reinicio de la app. TTL de 12 h. |

## Decisiones de diseño

### Por qué plantillas de Meta (y no texto libre)

El Cloud API solo entrega texto libre dentro de la **ventana de servicio de 24 h**
(abierta cuando el cliente escribió al bot hace menos de 24 h). Fuera de ella, un
`send_text` falla con el error 131047 de Graph. Un bot de cobranza necesita justo lo
contrario: escribirle primero a gente que quizá **nunca** ha escrito. La única vía
oficial son las **plantillas utility pre-aprobadas**; por eso hay tres —
`recordatorio_previo`, `recordatorio_hoy`, `recordatorio_vencido` (idioma `es_MX`,
gestionadas con `scripts/meta_templates.py`) — una por tipo de recordatorio, con el
monto, la fecha y el nombre como parámetros. Las tres invitan a **responder**: la
respuesta del cliente abre la ventana de 24 h y a partir de ahí la conversación fluye en
texto libre gratis (flujos `saldo` / `tabla` / `pagué` / `arreglo`).

### Claim-before-send (idempotencia de recordatorios)

El peor bug posible en cobranza es el doble cobro percibido: el mismo recordatorio dos
veces. La garantía es de dos capas:

1. **Planner**: nunca planea un `kind` ya registrado hoy para ese préstamo, y espacia
   los vencidos cada `OVERDUE_EVERY_DAYS`.
2. **Runner**: antes de enviar, **inserta** la fila en `reminderlog`. La restricción
   única `(loan_id, kind, sent_on)` hace que solo una corrida pueda "reclamar" cada
   recordatorio; si otra corrida ya lo reclamó, el insert falla y se salta el envío. Si
   el envío falla, el claim se libera para que la siguiente corrida reintente.

Esto cierra la carrera entre el job diario y el disparo manual
(`/admin/run-reminders`), y también entre procesos: el árbitro final es la base de
datos, no un lock en memoria (que además existe, `asyncio.Lock`, para evitar trabajo
desperdiciado dentro del mismo proceso).

### Normalización 521 (números mexicanos)

WhatsApp identifica a los usuarios mexicanos de celular con un `1` heredado tras la
lada de país: `521` + 10 dígitos. El E.164 real no lleva ese `1` (`+52` + 10 dígitos).
`phones.py` intenta el número tal cual y, si `52 1 XXXXXXXXXX` (13 dígitos) no valida,
reintenta sin el `1`. Todo — matching de admins, almacenamiento de clientes, envíos —
usa el E.164 canónico, así el mismo cliente nunca existe dos veces por una variante del
número.

### Motor de comandos puro

`handle_message` no toca la red: recibe el mensaje y devuelve las respuestas. Todo el
I/O de WhatsApp vive en el webhook y en el runner de recordatorios. Resultado: la suite
completa de pruebas corre offline, y un proveedor nuevo (o un canal nuevo, p. ej.
Telegram) solo necesita un adaptador, no tocar la lógica.

### Parseo defensivo del webhook

Los payloads de Meta varían por versión y tipo de mensaje (stickers, notas de voz,
callbacks de estatus sent/delivered/read). Cualquier cosa inesperada se ignora con
HTTP 200: un webhook que devuelve error entra en cola de reintentos del emisor, y un
sticker malformado no debe provocar una tormenta.

## Escalabilidad y roadmap multi-tenant

Hoy el sistema es **single-tenant**: una instancia = un prestamista (una cartera, un
número de WhatsApp, una lista de admins). Para venderlo a N prestamistas hay dos
caminos, con una base común:

**Base común (cualquier camino):**

- Tabla `tenant` (prestamista): nombre, plan, estado de facturación, configuración
  propia (tasa default, horario, textos). `customer`, `loan`, `admin`, etc. cuelgan de
  un `tenant_id`, con **aislamiento estricto por tenant en cada query** (idealmente
  reforzado con row-level security de Postgres, no solo con disciplina en el código).
- Resolución de tenant en el webhook: cada evento de Meta trae el `phone_number_id`
  del número receptor — esa es la llave natural de enrutamiento.
- **Billing**: medición por tenant (plantillas enviadas, conversaciones), integración
  de cobro (Stripe/similar) y suspensión automática por impago.
- Onboarding: alta de tenant + su número + sus plantillas sin tocar el servidor.

**Camino A — un número de WhatsApp por prestamista** (recomendado como producto):

- Cada tenant registra su propio número en la WABA (o en su propia WABA). Su marca, su
  identidad ante sus clientes, sus límites de envío independientes.
- El webhook enruta por `phone_number_id` → tenant. El envío usa las credenciales /
  phone id del tenant.
- Costo marginal: un chip por tenant y su alta en Meta (el runbook
  [RUNBOOK-NUMERO-REAL.md](RUNBOOK-NUMERO-REAL.md) es exactamente ese proceso).

**Camino B — número compartido con enrutamiento por conversación:**

- Un solo número atiende a los clientes de varios prestamistas; el tenant se infiere
  del cliente que escribe (su préstamo pertenece a un tenant).
- Más barato de operar, pero con colisiones reales: un mismo deudor con dos
  prestamistas es ambiguo, la marca es compartida y un bloqueo del número afecta a
  todos. Útil como plan de entrada; no como plan principal.

**Otros pendientes honestos del roadmap:**

- Migraciones de esquema formales (Alembic) en lugar de `create_all` al arranque.
- Panel web mínimo de solo lectura por tenant (la operación seguiría por WhatsApp).
- Métricas de cobranza (tasa de recuperación, días de atraso promedio) por tenant.
- Verificación del negocio en Meta por tenant para superar los límites de mensajería
  iniciales (250 conversaciones/día).
