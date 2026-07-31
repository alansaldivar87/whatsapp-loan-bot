# whatsapp-loan-bot

**Cobranza de préstamos informales por WhatsApp, en piloto automático.**

Si prestas dinero (tandas, préstamos personales, crédito de mostrador), el trabajo pesado
no es prestar: es **cobrar**. Este bot lo hace por ti: le recuerda a cada cliente su pago
por WhatsApp —antes de vencer, el día del vencimiento y cada pocos días si se atrasa—
sin que tú tengas que perseguir a nadie. Tú lo administras **desde tu propio WhatsApp**,
sin apps, sin panel web, sin computadora.

> Idioma de los mensajes: **español mexicano (tú)**. Zona horaria: `America/Mexico_City`.

> 📖 **¿Eres el prestamista y solo quieres saber cómo usarlo?** Lee la
> **[Guía de uso (GUIA.md)](GUIA.md)** — sin tecnicismos, paso a paso. Este README es la
> guía **técnica**; el detalle de despliegue y arquitectura vive en [`docs/`](docs/).

## Qué resuelve

| Problema del prestamista | Lo que hace el bot |
|---|---|
| "Se me pasa cobrarle a la gente" | Recordatorios automáticos diarios: 3 días antes, el día del vencimiento y cada 2 días si está vencido |
| "El cliente dice que no le avisaron" | Cada recordatorio queda registrado en la base de datos (auditable, nunca duplicado) |
| "Llevo las cuentas en una libreta" | Alta de préstamos con interés simple (10% por defecto, renegociable) y plan de pagos en abonos |
| "Mis clientes nuevos nunca me han escrito" | Los recordatorios salen por **plantilla aprobada de Meta**: llegan aunque el cliente jamás haya escrito al bot |
| "No quiero que cualquiera mueva mis cuentas" | Roles: los admin operan, y los pagos/arreglos que reportan los clientes **solo se aplican si el dueño (super admin) los aprueba** |

## Funciones

- **Todo por WhatsApp**: alta de préstamos con flujo guiado, lista de cartera, marcar
  pagado, recordatorio manual, cancelación — con confirmación antes de cada cambio.
- **Interés simple por préstamo**: 10% por defecto, ajustable por préstamo con
  `interes <ref> <tasa>`.
- **Abonos**: número de pagos (1 por defecto) y frecuencia semanal / quincenal / mensual.
  `tabla <ref>` muestra el tabulador de pagos (fecha, cuota y saldo) en tabla monoespaciada.
- **Alta de cartera vencida**: puedes registrar préstamos con fecha ya pasada; entran
  como VENCIDOS y el bot los cobra de inmediato con la cadencia de vencidos.
- **Recordatorios por plantilla oficial** (`recordatorio_previo` / `recordatorio_hoy` /
  `recordatorio_vencido`, `es_MX`): sin la restricción de la ventana de 24 h. El cliente
  puede responder a la plantilla y ahí arranca la conversación normal.
- **Autoservicio del cliente**: el cliente le escribe al bot y puede ver su `saldo`, su
  `tabla` de pagos, reportar un pago ("pagué") o proponer un arreglo de pago ("arreglo").
  Todo queda **PENDIENTE** hasta que el super admin lo apruebe.
- **Roles**: `ADMIN_PHONES` opera el bot; `SUPER_ADMIN_PHONES` (el dueño) resuelve
  solicitudes con `pendientes`, `aprobar p1` / `rechazar p1` (pagos) y `aprobar a1` /
  `rechazar a1` (arreglos). Sin super admin configurado, aprueban los admins.
- **Conversación fluida**: el bot entiende sinónimos y acentos ("préstamo nuevo",
  "ver clientes", "cobrar", saludos).
- **Idempotencia real**: reiniciar el servidor o correr el escaneo dos veces **no**
  duplica mensajes (restricción única en la base de datos + claim-before-send).

## Arquitectura (resumen)

```mermaid
flowchart LR
    A(("Prestamista<br/>(admin)")) <--> M
    C(("Cliente")) <--> M
    M["Meta WhatsApp Cloud API<br/>graph.facebook.com"]
    M -- "webhook firmado<br/>X-Hub-Signature-256" --> Y["Caddy<br/>(HTTPS automático)"]
    subgraph VM["Servidor (VM + Docker Compose)"]
        Y --> F["app (FastAPI)<br/>motor de comandos<br/>motor de recordatorios"]
        S["APScheduler<br/>job diario 09:00"] --> F
        F --> P[("Postgres")]
    end
    F -- "REST: texto y plantillas" --> M
```

- **Meta WhatsApp Cloud API** (`WHATSAPP_PROVIDER=meta`): el API oficial — sin riesgo de
  baneo, sin sesión que emparejar ni QR. Texto libre gratis dentro de la ventana de
  servicio de 24 h; recordatorios iniciados por el bot usan plantillas utility aprobadas.
- **app (FastAPI)**: recibe mensajes por webhook (firma HMAC obligatoria), ejecuta el
  motor de comandos (función pura, testeable sin red), guarda todo en Postgres y envía
  los recordatorios.
- **Proveedores intercambiables**: `meta` (producción), `console` (demo offline: los
  envíos se registran en un archivo) y `evolution` (motor no oficial legado, con el
  emparejamiento **roto a nivel mundial desde abril 2026** —
  [Baileys #2488](https://github.com/WhiskeySockets/Baileys/issues/2488); queda solo para
  simulaciones locales tras el perfil de compose `evolution`).

El detalle completo (componentes, modelo de datos, decisiones de diseño y roadmap
multi-tenant) está en **[docs/ARQUITECTURA.md](docs/ARQUITECTURA.md)**.

## Cómo lo opera el prestamista (todo por WhatsApp)

Solo los números en `ADMIN_PHONES` / `SUPER_ADMIN_PHONES` pueden dar órdenes. Un cliente
registrado entra a sus flujos de autoservicio; cualquier otro número recibe una respuesta
cortés y nada más.

| Comando | Quién | Qué hace |
|---|---|---|
| `menú` | admin | Muestra las opciones |
| `nuevo` | admin | Registra un préstamo (nombre → teléfono → monto → abonos → fecha → confirmación) |
| `lista` | admin | Lista los préstamos activos y vencidos |
| `tabla <ref>` | admin | Tabulador de pagos del préstamo (fecha, cuota, saldo) |
| `interes <ref> <tasa>` | admin | Cambia la tasa de interés simple del préstamo (default 10%) |
| `pagado` | admin | Marca un préstamo como pagado (por número o nombre, con confirmación) |
| `recordar` | admin | Envía un recordatorio (por plantilla) a un cliente ahora mismo |
| `cancelar` | admin | Cancela un préstamo (con confirmación) |
| `pendientes` | super admin | Lista pagos y arreglos reportados por clientes, en espera |
| `aprobar p1` / `rechazar p1` | super admin | Resuelve un pago reportado |
| `aprobar a1` / `rechazar a1` | super admin | Resuelve un arreglo de pago propuesto |
| `salir` | admin | Aborta cualquier flujo a medias, en cualquier momento |

Barandales integrados: confirmación antes de guardar/pagar/cancelar, validación de cada
campo (teléfono a E.164, monto > 0), desambiguación cuando varios clientes coinciden, y
los flujos a medias caducan solos a las 12 horas.

### Recordatorios automáticos (job diario a las `SEND_HOUR`)

- **3 días antes** del vencimiento de cada cuota (`PRE_DUE_DAYS`)
- **el día** del vencimiento
- **vencido**: cada 2 días (`OVERDUE_EVERY_DAYS`) hasta que se marque pagado

Idempotente: reiniciar el servidor o correr el job dos veces **no** duplica mensajes
(respaldado por una restricción única en la base de datos).

## Quickstart de desarrollo

Requisitos: Python 3.12+, [uv](https://docs.astral.sh/uv/), Docker.

```bash
cd app
uv sync                  # instala dependencias en .venv
uv run pytest            # suite completa, sin conexión a WhatsApp real
uv run ruff check .      # lint
uv run mypy src          # tipado estricto
uv run uvicorn loanbot.main:app --reload --port 8001   # API en http://localhost:8001
```

Verifica: `GET /health` → `{"status":"ok","db":true,"wa":...,"provider":"meta","version":...}`.
(`wa: false` y `status: "degraded"` es normal si aún no hay credenciales del proveedor.)

### Demo local sin WhatsApp (modo consola)

Para **ver el bot completo funcionando** sin token, sin chip y sin internet:
`WHATSAPP_PROVIDER=console` hace que cada envío se registre (y se escriba en
`demo_outbox.jsonl`) en vez de llamar a WhatsApp. La app real —FastAPI + base de
datos— corre igual; lo único simulado es el envío del mensaje.

```powershell
# Terminal 1 — desde la RAÍZ del repo (ahí vive .env). Levanta la app en modo consola:
$env:WHATSAPP_PROVIDER   = 'console'
$env:CONSOLE_OUTBOX_PATH = './demo_outbox.jsonl'
app\.venv\Scripts\python.exe -m uvicorn loanbot.main:app --port 8020

# Terminal 2 — reproduce una conversación de prestamista y muestra las respuestas del bot:
app\.venv\Scripts\python.exe scripts\demo_conversation.py
```

El script registra préstamos por el flujo guiado, muestra la `lista`, envía un
recordatorio manual, marca uno como `pagado`, dispara el escaneo diario de recordatorios
(y prueba que una segunda corrida no duplica nada) y muestra el rechazo cortés a un
número no autorizado. Todo contra la app real.

### Levantar todo con Docker (local)

```powershell
# 1) copia .env.example a .env y llena los CHANGE_ME + las variables META_*
# 2) inicia Docker Desktop
docker compose up -d --build      # postgres + app (el stack por defecto)
docker compose ps                 # espera a que todo esté "healthy"
docker compose logs -f app        # al escribirle al bot verás los mensajes en el log
```

**Conexión con WhatsApp (Meta Cloud API):** no hay QR ni emparejamiento. Se crea una app
*Business* en [developers.facebook.com](https://developers.facebook.com), se agrega el
producto *WhatsApp* y se copian `META_ACCESS_TOKEN`, `META_PHONE_NUMBER_ID`,
`META_WABA_ID` y `META_APP_SECRET` al `.env`. Para recibir mensajes, el webhook necesita
HTTPS público: en local, un túnel (`cloudflared tunnel --url http://localhost:8000`) y
registrar esa URL + `META_VERIFY_TOKEN` en la app de Meta (producto WhatsApp →
Configuration → Webhook, campo `messages`). El número de prueba gratuito de Meta puede
escribirle a hasta 5 números verificados — suficiente para todo el ciclo de demo.

Antes de levantar nada con credenciales nuevas, valida con el smoke test:

```bash
python scripts/meta_smoke.py
```

Valida el token contra el número, envía la plantilla `hello_world` al primer
`ADMIN_PHONES` y traduce los errores típicos de Graph (token vencido, destinatario no
verificado, ventana de 24 h cerrada) a una instrucción concreta. Nunca imprime el token.

Las tres plantillas de recordatorio se crean con:

```bash
python scripts/meta_templates.py create   # idempotente; `list` muestra el estado
```

<details>
<summary>Motor legado Evolution (solo simulaciones — emparejamiento roto desde abril 2026)</summary>

```powershell
docker compose --profile evolution up -d   # agrega evolution-api + redis
pwsh .\infra\connect.ps1                   # crea la instancia y fija el webhook
```
</details>

## Despliegue en producción

La instalación productiva actual (VM de Google Cloud + Docker Compose + Caddy con HTTPS
automático + webhook firmado de Meta) está documentada paso a paso en
**[docs/DEPLOY.md](docs/DEPLOY.md)**: topología, variables de entorno, procedimiento de
actualización, respaldos y costos.

Para migrar del número de prueba de Meta a un **número real del negocio**, sigue
**[docs/RUNBOOK-NUMERO-REAL.md](docs/RUNBOOK-NUMERO-REAL.md)**.

## Configuración (.env)

| Variable | Qué es |
|----------|--------|
| `WHATSAPP_PROVIDER` | `meta` (oficial, producción), `console` (demo offline) o `evolution` (legado) |
| `META_ACCESS_TOKEN` | Token del Graph API — en producción, **token permanente de System User** |
| `META_PHONE_NUMBER_ID` / `META_WABA_ID` | IDs numéricos del número emisor y de la cuenta WhatsApp Business |
| `META_VERIFY_TOKEN` | Cadena que tú inventas; Meta la repite en el handshake GET del webhook |
| `META_APP_SECRET` | Firma los POST del webhook (`X-Hub-Signature-256`) — **obligatorio con webhook público** |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` | Credenciales de Postgres |
| `ADMIN_PHONES` | Números E.164 (separados por coma) que operan el bot |
| `SUPER_ADMIN_PHONES` | Número(s) del dueño: aprueba pagos y arreglos reportados por clientes |
| `ADMIN_TOKEN` | Secreto del endpoint `/admin/run-reminders` — **la app no arranca con el placeholder** |
| `TIMEZONE` / `DEFAULT_COUNTRY` | `America/Mexico_City` / `MX` |
| `PRE_DUE_DAYS` / `OVERDUE_EVERY_DAYS` / `SEND_HOUR` | 3 / 2 / 9 — calendario de recordatorios |
| `EVOLUTION_API_KEY` / `EVOLUTION_INSTANCE` / `APP_WEBHOOK_URL` | Solo para el perfil legado `evolution` |

La lista completa con explicación por variable está en
[docs/DEPLOY.md](docs/DEPLOY.md#variables-de-entorno-env).

## Estructura

```
app/src/loanbot/
  main.py             # FastAPI: lifespan (scheduler), /health, /admin/run-reminders
  webhook.py          # GET handshake + validación de firma + parseo → mensaje normalizado
  commands.py         # máquina de estados de los flujos guiados (admin y cliente)
  reminders.py        # planificador puro + ejecutor del escaneo diario (claim-before-send)
  scheduler.py        # job cron diario (APScheduler)
  wa.py               # fábrica de cliente WhatsApp según WHATSAPP_PROVIDER
  meta_client.py      # cliente del Graph API oficial (texto + plantillas)
  console_client.py   # proveedor offline para demos y pruebas
  evolution_client.py # cliente REST de Evolution (legado)
  crud.py / models.py / db.py / config.py / phones.py / schema.py
  messages_es_mx.py   # TODOS los textos (español MX, tú) en un solo lugar
app/tests/            # suite completa — todo offline, sin tocar WhatsApp real
scripts/              # meta_smoke.py (validar credenciales), meta_templates.py
                      # (crear/listar plantillas), demo_conversation.py (demo consola)
docs/                 # ARQUITECTURA.md · DEPLOY.md · RUNBOOK-NUMERO-REAL.md
infra/                # connect.ps1 / connect.sh / init.sql — solo motor legado
docker-compose.yml    # postgres + app (evolution-api + redis tras el perfil `evolution`)
```

## Documentación

| Documento | Para quién | Qué contiene |
|---|---|---|
| [GUIA.md](GUIA.md) | El prestamista (no técnico) | Cómo usar el bot en el día a día |
| [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) | Desarrolladores | Componentes, modelo de datos, decisiones de diseño, roadmap multi-tenant |
| [docs/DEPLOY.md](docs/DEPLOY.md) | Quien opere el servidor | Despliegue productivo actual, actualización, respaldos, costos |
| [docs/RUNBOOK-NUMERO-REAL.md](docs/RUNBOOK-NUMERO-REAL.md) | Quien haga la migración | Pasar del número de prueba de Meta al número real del negocio |
