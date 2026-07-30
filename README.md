# whatsapp-loan-bot

Bot de recordatorios de préstamos por WhatsApp. El prestamista administra todo **desde
WhatsApp** (sin app ni panel web) y el bot envía recordatorios automáticos de vencimiento
a los clientes, todos los días a las 09:00.

> Idioma de los mensajes: **español mexicano (tú)**. Zona horaria: `America/Mexico_City`.

> 📖 **¿Eres el prestamista y solo quieres saber cómo usarlo?** Lee la
> **[Guía de uso (GUIA.md)](GUIA.md)** — sin tecnicismos, paso a paso. Este README es la
> guía **técnica** de instalación y operación del servidor.

## Arquitectura

```
┌───────────────────────────────── Servidor ──────────────────────────────────────┐
│                                                                                  │
│   Meta WhatsApp Cloud API  ──webhook──▶  app (FastAPI, Python)                   │
│   (API oficial, graph.facebook.com) ◀──REST──┘ · flujo guiado de comandos        │
│                                                · préstamos y recordatorios       │
│                                                · job diario 09:00 (APScheduler)  │
│                                                       │                          │
│                                                   postgres                       │
│                                                                                  │
│  El webhook requiere HTTPS público (túnel Cloudflare o reverse proxy); cada POST │
│  llega firmado (X-Hub-Signature-256) y la app rechaza firmas inválidas.          │
└──────────────────────────────────────────────────────────────────────────────────┘
```

- **Meta WhatsApp Cloud API** (proveedor por defecto, `WHATSAPP_PROVIDER=meta`): el API
  oficial — sin riesgo de baneo, sin sesión que emparejar ni QR. Texto libre gratis en la
  ventana de servicio de 24 h; recordatorios iniciados por el bot usan plantilla utility
  (~$0.008 USD c/u en México).
- **app (FastAPI)**: recibe mensajes por webhook, ejecuta el flujo guiado, guarda
  préstamos en Postgres y envía recordatorios (idempotentes — nunca duplica).
- **Evolution API** (legado, `WHATSAPP_PROVIDER=evolution`): el motor no oficial (Baileys)
  con el que nació el proyecto. Su emparejamiento está **roto a nivel mundial desde el
  cambio de protocolo de WhatsApp de abril 2026** ([Baileys #2488](https://github.com/WhiskeySockets/Baileys/issues/2488)).
  Queda solo para simulaciones locales, tras el perfil de compose `evolution`.

## Cómo lo usa el prestamista (todo por WhatsApp)

Solo los números en `ADMIN_PHONES` pueden dar órdenes; cualquier otro número recibe una
respuesta cortés y nada más. Comandos:

| Comando    | Qué hace |
|------------|----------|
| `menú`     | Muestra las opciones |
| `nuevo`    | Registra un préstamo (pregunta nombre → teléfono → monto → fecha → confirmación) |
| `lista`    | Lista los préstamos activos y vencidos |
| `pagado`   | Marca un préstamo como pagado (por número o nombre, con confirmación) |
| `recordar` | Envía un recordatorio manual a un cliente ahora mismo |
| `cancelar` | Cancela un préstamo (con confirmación) |
| `salir`    | Aborta cualquier flujo a medias, en cualquier momento |

Barandales integrados: confirmación antes de guardar/pagar/cancelar, validación de cada
campo (teléfono a E.164, monto > 0, fecha futura), desambiguación cuando varios clientes
coinciden, y los flujos a medias caducan solos a las 12 horas.

### Recordatorios automáticos (job diario a las `SEND_HOUR`)

- **3 días antes** del vencimiento (`PRE_DUE_DAYS`)
- **el día** del vencimiento
- **vencido**: cada 2 días (`OVERDUE_EVERY_DAYS`) hasta que se marque pagado

Idempotente: reiniciar el servidor o correr el job dos veces **no** duplica mensajes
(respaldado por una restricción única en la base de datos).

## Desarrollo local

Requisitos: Python 3.12+, [uv](https://docs.astral.sh/uv/), Docker.

```bash
cd app
uv sync                  # instala dependencias en .venv
uv run pytest            # 89 pruebas, sin conexión a WhatsApp real
uv run ruff check .      # lint
uv run mypy src          # tipado estricto
uv run uvicorn loanbot.main:app --reload --port 8001   # API en http://localhost:8001
```

Verifica: `GET /health` → `{"status":"ok","db":true,"wa":...,"provider":"meta","version":...}`.
(`wa: false` y `status: "degraded"` es normal si aún no hay credenciales del proveedor.)

## Levantar todo con Docker (local)

```powershell
# 1) copia .env.example a .env y llena los CHANGE_ME + las variables META_* (ver abajo)
# 2) inicia Docker Desktop
docker compose up -d --build      # postgres + app (el stack por defecto)
docker compose ps                 # espera a que todo esté "healthy"
docker compose logs -f app        # al escribirle al bot verás los mensajes en el log
```

**Conexión con WhatsApp (Meta Cloud API):** ya no hay QR ni emparejamiento. Se crea una
app *Business* en [developers.facebook.com](https://developers.facebook.com), se agrega el
producto *WhatsApp* y se copian `META_ACCESS_TOKEN`, `META_PHONE_NUMBER_ID`, `META_WABA_ID`
y `META_APP_SECRET` al `.env`. Para recibir mensajes, el webhook necesita HTTPS público:
en local, un túnel (`cloudflared tunnel --url http://localhost:8000`) y registrar esa URL
+ `META_VERIFY_TOKEN` en la app de Meta (producto WhatsApp → Configuration → Webhook,
campo `messages`). El número de prueba gratuito de Meta puede escribirle a hasta 5
números verificados — suficiente para todo el ciclo de demo.

<details>
<summary>Motor legado Evolution (solo simulaciones — emparejamiento roto desde abril 2026)</summary>

```powershell
docker compose --profile evolution up -d   # agrega evolution-api + redis
pwsh .\infra\connect.ps1                   # crea la instancia y fija el webhook
```
</details>

## Despliegue en producción (Hetzner CX22, Ubuntu 24.04)

### 1. Provisionar y asegurar el servidor (~30 min, una sola vez)

```bash
# En la consola de Hetzner: crea un CX22 con Ubuntu 24.04 y TU llave SSH.
ssh root@<IP>

adduser deploy && usermod -aG sudo deploy
rsync --archive --chown=deploy:deploy ~/.ssh /home/deploy/

# Solo llave SSH, nunca contraseña:
sed -i 's/^#\?PasswordAuthentication.*/PasswordAuthentication no/' /etc/ssh/sshd_config
sed -i 's/^#\?PermitRootLogin.*/PermitRootLogin no/' /etc/ssh/sshd_config
systemctl restart ssh

ufw allow OpenSSH && ufw --force enable     # SOLO el puerto 22 abierto
apt update && apt -y install fail2ban qrencode
systemctl enable --now fail2ban
```

### 2. Instalar Docker

```bash
ssh deploy@<IP>
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && exit   # vuelve a entrar para que aplique el grupo
```

### 3. Desplegar

```bash
ssh deploy@<IP>
git clone <url-del-repo> loanbot && cd loanbot
cp .env.example .env
nano .env    # llena: POSTGRES_PASSWORD, ADMIN_TOKEN (openssl rand -hex 24),
             # ADMIN_PHONES=+52... (el prestamista) y las variables META_*
             # DATABASE_URL se sobreescribe sola dentro de Docker.
docker compose up -d --build
docker compose ps            # espera "healthy" en postgres y app
```

### 4. Conectar WhatsApp (Meta Cloud API, una sola vez)

Ya no hay QR ni sesión que emparejar: la conexión son credenciales en `.env` + un
webhook registrado en Meta.

1. En [developers.facebook.com](https://developers.facebook.com): app *Business* →
   producto *WhatsApp* → registrar el número del bot (un chip dedicado; **no** la línea
   personal del prestamista — un número dado de alta en el Cloud API deja de funcionar
   en la app normal de WhatsApp).
2. Copiar al `.env`: `META_ACCESS_TOKEN` (token permanente de System User),
   `META_PHONE_NUMBER_ID`, `META_WABA_ID`, `META_APP_SECRET`; inventar `META_VERIFY_TOKEN`.
3. Exponer `https://<tu-dominio>/webhook` (Caddy/reverse proxy o túnel Cloudflare) y
   registrarla en Meta (WhatsApp → Configuration → Webhook, suscribir el campo
   `messages`) con ese mismo verify token.
4. Crear la plantilla utility de recordatorio en el Business Manager y ponerla en
   `META_REMINDER_TEMPLATE` (los mensajes proactivos fuera de la ventana de 24 h la
   requieren).

### 5. Verificar

```bash
curl -s localhost:8000/health           # {"status":"ok","db":true,"wa":true,"provider":"meta",...}
# Desde el WhatsApp del prestamista: envía "menú" → debe responder el menú.
# Registra un préstamo de prueba con vencimiento hoy y dispara el escaneo a mano:
curl -s -X POST localhost:8000/admin/run-reminders -H "X-Admin-Token: <ADMIN_TOKEN>"
# → {"flipped":0,"planned":1,"sent":1,"failed":0}; segunda llamada → "sent":0 (idempotente)
```

### 6. Respaldos (cron del host)

```bash
crontab -e    # respaldo diario 03:00, retención 7 días, en ~/backups
```

```cron
0 3 * * * docker exec loanbot_postgres pg_dump -U loanbot loanbot | gzip > ~/backups/loanbot-$(date +\%F).sql.gz && ls -t ~/backups/loanbot-*.sql.gz | tail -n +8 | xargs -r rm
```

(Con Meta no hay sesión de WhatsApp que respaldar — las credenciales viven en `.env`.
El respaldo semanal del volumen `evolution_instances` solo aplica al perfil legado.)

Copia `~/backups` fuera del servidor periódicamente (p. ej. `rsync` a tu máquina).

### Chuleta de operación

```bash
docker compose ps                      # estado del stack
docker compose logs -f app             # logs del bot (mensajes entrantes, envíos)
docker compose restart app             # reiniciar solo el bot
docker compose up -d --build           # desplegar una nueva versión (git pull antes)
curl -s localhost:8000/health          # ¿db y wa OK?
```

Si `/health` reporta `"wa": false` con proveedor `meta`, casi siempre es el token: los
temporales caducan a las 24 h (usa uno permanente de System User en producción). El
cuerpo del error de Graph queda en `docker compose logs app`.

## Configuración (.env)

| Variable | Qué es |
|----------|--------|
| `WHATSAPP_PROVIDER` | `meta` (oficial, producción) o `evolution` (legado, simulaciones) |
| `META_ACCESS_TOKEN` | Token del Graph API (temporal 24 h para demo; System User permanente en prod) |
| `META_PHONE_NUMBER_ID` / `META_WABA_ID` | IDs numéricos del número emisor y de la cuenta WhatsApp Business |
| `META_VERIFY_TOKEN` | Cadena que tú inventas; Meta la repite en el handshake GET del webhook |
| `META_APP_SECRET` | Firma los POST del webhook (`X-Hub-Signature-256`) — **obligatorio con webhook público** |
| `META_REMINDER_TEMPLATE` | Plantilla utility aprobada para recordatorios fuera de la ventana 24 h |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` | Credenciales de Postgres |
| `ADMIN_PHONES` | Números E.164 (separados por coma) que pueden operar el bot |
| `ADMIN_TOKEN` | Secreto del endpoint `/admin/run-reminders` — **la app no arranca con el placeholder** |
| `TIMEZONE` / `DEFAULT_COUNTRY` | `America/Mexico_City` / `MX` |
| `PRE_DUE_DAYS` / `OVERDUE_EVERY_DAYS` / `SEND_HOUR` | 3 / 2 / 9 — calendario de recordatorios |
| `EVOLUTION_API_KEY` / `EVOLUTION_INSTANCE` / `APP_WEBHOOK_URL` | Solo para el perfil legado `evolution` |

## Estructura

```
app/src/loanbot/
  main.py             # FastAPI: lifespan (scheduler), /health, /admin/run-reminders
  webhook.py          # GET handshake + parseo Meta/Evolution → mensaje normalizado
  commands.py         # máquina de estados del flujo guiado (cerebro del admin)
  reminders.py        # planificador puro + ejecutor del escaneo diario
  scheduler.py        # job cron 09:00 (APScheduler)
  wa.py               # fábrica de cliente WhatsApp según WHATSAPP_PROVIDER
  meta_client.py      # cliente del Graph API oficial (Meta Cloud API)
  evolution_client.py # cliente REST de Evolution (legado)
  crud.py / models.py / db.py / config.py / phones.py / schema.py
  messages_es_mx.py   # TODOS los textos (español MX, tú) en un solo lugar
app/tests/            # 89 pruebas — todo offline, sin tocar WhatsApp real
infra/                # connect.ps1 (Windows) / connect.sh (VPS) / init.sql — solo legado
docker-compose.yml    # postgres + app (evolution-api + redis tras el perfil `evolution`)
```
