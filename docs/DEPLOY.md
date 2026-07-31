# Despliegue de producción

Cómo está corriendo el bot **hoy**, y cómo operarlo: actualizar, verificar, respaldar.
Para la arquitectura interna ve [ARQUITECTURA.md](ARQUITECTURA.md); para migrar al
número real del negocio, [RUNBOOK-NUMERO-REAL.md](RUNBOOK-NUMERO-REAL.md).

## Topología actual

| Pieza | Valor en producción |
|---|---|
| Servidor | VM **Google Cloud e2-micro** (elegible para free tier), Ubuntu + Docker |
| IP pública | **35.255.9.116** (estática, reservada) |
| Stack | Docker Compose: `postgres` + `app` (FastAPI) |
| Exposición interna | El puerto **8000 de la app solo escucha en 127.0.0.1** — nada del stack es alcanzable desde internet directamente |
| Reverse proxy | **Caddy** en la VM, con **HTTPS automático (Let's Encrypt)** |
| URL pública | `https://35-255-9-116.sslip.io` |
| Webhook de Meta | `https://35-255-9-116.sslip.io/webhook`, registrado con verify token + firma `X-Hub-Signature-256` |
| Token de acceso | **Token permanente de System User** de Meta (no caduca) |

```mermaid
flowchart LR
    M["Meta Cloud API"] -- "HTTPS 443<br/>POST firmado" --> C["Caddy<br/>35-255-9-116.sslip.io"]
    subgraph VM["VM e2-micro (35.255.9.116)"]
        C -- "127.0.0.1:8000" --> A["app (FastAPI)"]
        A --> P[("postgres")]
    end
    A -- "HTTPS saliente<br/>texto + plantillas" --> M
```

### Por qué sslip.io

Meta exige que el webhook sea **HTTPS con certificado válido** — una IP pelona no
sirve. [sslip.io](https://sslip.io) es un DNS comodín gratuito: cualquier nombre con
una IP embebida resuelve a esa IP, sin registrar dominio ni configurar DNS. Así,
`35-255-9-116.sslip.io` → `35.255.9.116`, y Caddy puede emitir un certificado Let's
Encrypt real para ese nombre. Cero costo, cero mantenimiento. (Si algún día se compra
un dominio propio, basta cambiar el nombre en el Caddyfile y re-registrar el webhook.)

El Caddyfile es todo esto:

```
35-255-9-116.sslip.io {
    reverse_proxy 127.0.0.1:8000
}
```

Caddy consigue y renueva el certificado solo. En el firewall de la VM (reglas de red de
GCP) solo están abiertos 22 (SSH), 80 y 443.

### Por qué token de System User (y no el de "Generar token")

El botón **"Generar token"** de developers.facebook.com emite un token temporal de
**usuario** (24 h) que además Meta liga a la sesión del navegador: desde un servidor
responde `403 #131005` aunque sea "válido". **No sirve para producción.**

El token correcto es el **permanente de System User**: se crea en
business.facebook.com → Configuración del negocio → Usuarios → Usuarios del sistema,
se le asigna la app y la WABA con permisos de WhatsApp, y se genera un token **sin
caducidad** que funciona desde cualquier IP. Ese es el que vive en `META_ACCESS_TOKEN`.

Para validar credenciales sin adivinar:

```bash
python scripts/meta_smoke.py   # valida token+número y manda una plantilla de prueba
```

## Variables de entorno (.env)

El `.env` vive en la raíz del proyecto en la VM (nunca en git). Sin valores reales:

| Variable | Qué es |
|---|---|
| `WHATSAPP_PROVIDER` | `meta` en producción |
| `META_ACCESS_TOKEN` | Token **permanente de System User** (ver arriba) |
| `META_PHONE_NUMBER_ID` | ID numérico del número emisor (no es el teléfono) — cambia al migrar a número real |
| `META_WABA_ID` | ID de la cuenta de WhatsApp Business (gestión de plantillas) |
| `META_VERIFY_TOKEN` | Cadena inventada por el operador; Meta la repite en el handshake GET al registrar el webhook |
| `META_APP_SECRET` | App secret de la app de Meta; valida la firma `X-Hub-Signature-256` de cada POST. **Obligatorio**: sin él, cualquiera que conozca la URL podría forjar comandos |
| `META_API_VERSION` | Versión del Graph API (p. ej. `v25.0`) |
| `DATABASE_URL` | La fija Compose hacia el servicio `postgres`; no se toca a mano |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` | Credenciales de Postgres (contraseña larga y aleatoria) |
| `ADMIN_PHONES` | Números E.164 separados por coma que operan el bot |
| `SUPER_ADMIN_PHONES` | Número(s) del dueño; aprueban pagos y arreglos reportados por clientes |
| `ADMIN_TOKEN` | Secreto de `POST /admin/run-reminders` (`openssl rand -hex 24`). La app **no arranca** con el placeholder |
| `TIMEZONE` / `DEFAULT_COUNTRY` | `America/Mexico_City` / `MX` |
| `PRE_DUE_DAYS` / `OVERDUE_EVERY_DAYS` / `SEND_HOUR` | Calendario de recordatorios (3 / 2 / 9) |

## Cómo actualizar el código

No hay pipeline de CI hacia la VM: la actualización es copiar el código y reconstruir.
Las **migraciones de esquema corren solas al arrancar** la app, así que no hay paso
manual de base de datos.

```bash
# 1) Desde tu máquina: copia el código a la VM (ajusta usuario/ruta)
scp -r app docker-compose.yml usuario@35.255.9.116:~/loanbot/

# 2) En la VM: reconstruye y relanza (el .env de la VM no se toca)
ssh usuario@35.255.9.116
cd ~/loanbot
docker compose build app
docker compose up -d
docker compose ps            # espera "healthy" en postgres y app

# 3) Verifica
curl -s localhost:8000/health
# → {"status":"ok","db":true,"wa":true,"provider":"meta",...}
```

Si solo cambió el `.env` (p. ej. un token nuevo), basta `docker compose up -d` (o
`docker compose restart app`).

## Verificación tras cualquier cambio

```bash
curl -s localhost:8000/health          # db:true y wa:true
docker compose logs -f app             # mensajes entrantes y envíos en vivo
# Desde el WhatsApp de un admin: "menú" → debe responder el menú.
# Disparo manual del escaneo de recordatorios (idempotente — la 2a corrida no reenvía):
curl -s -X POST localhost:8000/admin/run-reminders -H "X-Admin-Token: <ADMIN_TOKEN>"
```

Si `/health` reporta `"wa": false`, casi siempre es el token (revisa que sea el de
System User, no uno temporal). El cuerpo del error de Graph queda en
`docker compose logs app`.

## Respaldos

Dump diario de Postgres desde cron del host (03:00, retención 7 días):

```cron
0 3 * * * docker exec loanbot_postgres pg_dump -U loanbot loanbot | gzip > ~/backups/loanbot-$(date +\%F).sql.gz && ls -t ~/backups/loanbot-*.sql.gz | tail -n +8 | xargs -r rm
```

Copia `~/backups` fuera de la VM periódicamente (`rsync`/`scp` a tu máquina). Con Meta
no hay "sesión de WhatsApp" que respaldar: las credenciales viven en `.env` — respalda
también ese archivo (en un lugar seguro, no en git).

## Chuleta de operación

```bash
docker compose ps                      # estado del stack
docker compose logs -f app             # logs del bot
docker compose restart app             # reiniciar solo el bot
docker compose up -d --build           # desplegar versión nueva
curl -s localhost:8000/health          # ¿db y wa OK?
python scripts/meta_templates.py list  # estado de aprobación de las plantillas
sudo systemctl status caddy            # el proxy HTTPS
```

## Costos aproximados

| Concepto | Costo |
|---|---|
| VM e2-micro (Google Cloud) | **$0** dentro del free tier (una e2-micro en regiones elegibles de EE. UU.); fuera de él, ~**$7 USD/mes** |
| IP estática | Incluida mientras está asociada a la VM encendida |
| HTTPS (sslip.io + Let's Encrypt + Caddy) | **$0** |
| Conversaciones de **servicio** (el cliente escribe al bot) | **Gratis hasta 1,000/mes** por WABA |
| Plantillas **utility** (recordatorios iniciados por el bot) | ~**$0.01–0.04 USD c/u** después del tramo gratuito |
| Chip del número del bot | ~$50 MXN una sola vez (solo recibe el SMS de alta) |

Orden de magnitud: una cartera de ~25 clientes con recordatorios normales cuesta
**unos pocos dólares al mes o nada**, según cuánto caiga en tramos gratuitos.
