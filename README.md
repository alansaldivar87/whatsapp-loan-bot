# whatsapp-loan-bot

Bot de recordatorios de préstamos por WhatsApp. El prestamista administra todo **desde
WhatsApp** (sin app ni panel web) y el bot envía recordatorios automáticos de vencimiento
a los clientes, todos los días a las 09:00.

> Idioma de los mensajes: **español mexicano (tú)**. Zona horaria: `America/Mexico_City`.

> 📖 **¿Eres el prestamista y solo quieres saber cómo usarlo?** Lee la
> **[Guía de uso (GUIA.md)](GUIA.md)** — sin tecnicismos, paso a paso, con el QR explicado
> clarito. Este README es la guía **técnica** de instalación y operación del servidor.

## Arquitectura

```
┌────────────────────────── VPS (Hetzner CX22, ~€4/mes) ──────────────────────────┐
│                                                                                  │
│  evolution-api (Baileys)  ──webhook──▶  app (FastAPI, Python)                    │
│   · sesión de WhatsApp          ◀──REST──┘  · flujo guiado de comandos           │
│   · QR una sola vez, reconexión             · préstamos y recordatorios          │
│                                             · job diario 09:00 (APScheduler)     │
│        │                                            │                            │
│      redis                                      postgres                         │
│                                                                                  │
│  Todos los puertos atados a 127.0.0.1 — nada expuesto a internet salvo SSH.      │
└──────────────────────────────────────────────────────────────────────────────────┘
```

- **Evolution API v2.2.3** (motor Baileys, no oficial): maneja la conexión de WhatsApp
  (QR/código de emparejamiento, reconexión, persistencia de sesión).
- **app (FastAPI)**: recibe mensajes por webhook, ejecuta el flujo guiado, guarda
  préstamos en Postgres y envía recordatorios (idempotentes — nunca duplica).

> ⚠️ **Riesgo conocido:** la automatización no oficial de WhatsApp conlleva riesgo de
> baneo (~15–30 % en 12 meses para mensajes proactivos). Con ~25 contactos guardados y
> volumen bajo el riesgo práctico está en el extremo bajo, y se mitiga (envíos espaciados
> con jitter, solo a contactos, sin ráfagas). Si algún día hace falta, la arquitectura
> permite migrar al API oficial de Meta cambiando configuración, sin reescribir lógica.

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
uv run pytest            # 78 pruebas, sin conexión a WhatsApp (riesgo de baneo: cero)
uv run ruff check .      # lint
uv run mypy src          # tipado estricto
uv run uvicorn loanbot.main:app --reload --port 8001   # API en http://localhost:8001
```

Verifica: `GET /health` → `{"status":"ok","db":true,"evolution":...,"version":...}`.
(`evolution: false` y `status: "degraded"` es normal si Evolution no está corriendo.)

## Levantar todo con Docker (local)

```powershell
# 1) copia .env.example a .env y llena los CHANGE_ME (contraseñas y ADMIN_PHONES)
# 2) inicia Docker Desktop
docker compose up -d --build      # postgres + redis + evolution + app
docker compose ps                 # espera a que todo esté "healthy"
pwsh .\infra\connect.ps1          # crea la instancia, fija el webhook y muestra el QR
docker compose logs -f app        # al escribirle al bot verás los mensajes en el log
```

Emparejar **sin cámara** (código en vez de QR): `pwsh .\infra\connect.ps1 -Number 52155…`
(el número del bot, solo dígitos con lada de país). Si el QR no aparece, el script
reinicia la instancia y reintenta; el último recurso es el Manager UI:
`http://localhost:8080/manager` (entra con `EVOLUTION_API_KEY`).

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
nano .env    # llena: POSTGRES_PASSWORD, EVOLUTION_API_KEY (openssl rand -hex 24),
             # ADMIN_TOKEN (openssl rand -hex 24), ADMIN_PHONES=+52... (el prestamista)
             # DATABASE_URL y EVOLUTION_BASE_URL se sobreescriben solos dentro de Docker.
docker compose up -d --build
docker compose ps            # espera "healthy" en los 4 servicios
```

### 4. Emparejar el WhatsApp del bot (una sola vez)

```bash
./infra/connect.sh 52155XXXXXXXX    # código de emparejamiento — ideal por SSH
# o sin argumento para QR dibujado en la terminal (requiere qrencode, ya instalado)
```

En el teléfono del bot: **WhatsApp → Ajustes → Dispositivos vinculados → Vincular un
dispositivo** (con código: «Vincular con el número de teléfono»). La sesión queda en el
volumen `evolution_instances` y **sobrevive reinicios y rebuilds** — no se vuelve a
escanear. El teléfono debe encenderse de vez en cuando para que WhatsApp mantenga la
sesión válida, pero el bot corre en el VPS 24/7, no en el teléfono.

### 5. Verificar

```bash
curl -s localhost:8000/health           # {"status":"ok","db":true,"evolution":true,...}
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
30 3 * * 0 docker run --rm -v loanbot_evolution_instances:/data -v ~/backups:/backup alpine tar czf /backup/evolution-session-$(date +\%F).tgz -C /data . && ls -t ~/backups/evolution-session-*.tgz | tail -n +8 | xargs -r rm
```

Copia `~/backups` fuera del servidor periódicamente (p. ej. `rsync` a tu máquina).

### Chuleta de operación

```bash
docker compose ps                      # estado de los 4 servicios
docker compose logs -f app             # logs del bot (mensajes entrantes, envíos)
docker compose logs -f evolution-api   # logs de WhatsApp (conexión, QR)
docker compose restart app             # reiniciar solo el bot
docker compose up -d --build           # desplegar una nueva versión (git pull antes)
curl -s localhost:8000/health          # ¿db y evolution OK?
./infra/connect.sh                     # re-emparejar si la sesión se cayó
```

Si `/health` reporta `"evolution": false`, la sesión de WhatsApp se cayó: corre
`./infra/connect.sh` y vuelve a vincular el teléfono.

## Configuración (.env)

| Variable | Qué es |
|----------|--------|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` | Credenciales de Postgres (compartido Evolution + app) |
| `EVOLUTION_API_KEY` | Llave que protege el REST de Evolution (`openssl rand -hex 24`) |
| `EVOLUTION_INSTANCE` | Nombre de la instancia de WhatsApp (`loanbot`) |
| `APP_WEBHOOK_URL` | A dónde manda Evolution los mensajes entrantes (`http://app:8000/webhook`) |
| `ADMIN_PHONES` | Números E.164 (separados por coma) que pueden operar el bot |
| `ADMIN_TOKEN` | Secreto del endpoint `/admin/run-reminders` — **la app no arranca con el placeholder** |
| `TIMEZONE` / `DEFAULT_COUNTRY` | `America/Mexico_City` / `MX` |
| `PRE_DUE_DAYS` / `OVERDUE_EVERY_DAYS` / `SEND_HOUR` | 3 / 2 / 9 — calendario de recordatorios |

## Estructura

```
app/src/loanbot/
  main.py             # FastAPI: lifespan (scheduler), /health, /admin/run-reminders
  webhook.py          # parseo del payload de Evolution → mensaje normalizado
  commands.py         # máquina de estados del flujo guiado (cerebro del admin)
  reminders.py        # planificador puro + ejecutor del escaneo diario
  scheduler.py        # job cron 09:00 (APScheduler)
  evolution_client.py # cliente REST de Evolution (envíos con throttle anti-ban)
  crud.py / models.py / db.py / config.py / phones.py / schema.py
  messages_es_mx.py   # TODOS los textos (español MX, tú) en un solo lugar
app/tests/            # 78 pruebas — todo offline, cero riesgo de baneo
infra/                # connect.ps1 (Windows) / connect.sh (VPS) / init.sql
docker-compose.yml    # postgres + redis + evolution-api + app
```
