# CLAUDE.md — reglas operativas del proyecto

Reglas aprendidas operando este bot en producción. Complementa `AGENTS.md` (estilo de
código y comandos de desarrollo). Léelas antes de tocar producción o la API de Meta.

## Reglas duras (no negociables)

1. **Todo en español** — respuestas al usuario, docs, mensajes del bot (es-MX, tú).
2. **Mensajes de prueba SOLO a estos números**: Alan +16026863712 y Gerardo
   +528110111226. Jamás a otro número.
3. **Todo el código de producción es Python** (stdlib para scripts; el app usa uv).
4. **Nunca imprimir secretos** (`META_ACCESS_TOKEN`, `ADMIN_TOKEN`...). Los scripts
   solo reportan longitud del token. Para usarlos en la VM: grep server-side de
   `~/loanbot/.env`, nunca traerlos al chat.
5. Cambios en producción autorizados en modo autónomo, pero un deploy siempre corre
   la suite completa antes (`cd app && uv run pytest`).

## Producción (VM Google Cloud)

- SSH: `ssh -i $env:USERPROFILE\.ssh\google_compute_engine Emerald@35.255.9.116`
- App en `~/loanbot`; stack: `sudo docker compose ...` (servicios `app`, `postgres`).
- Postgres: `sudo docker compose exec -T postgres psql -U loanbot -d loanbot -c "SQL"`.
  **Tablas en singular**: `customer`, `loan`, `payment`, `arrangement`, `reminderlog`,
  `admin`, `convstate`.
- HTTPS: Caddy → `127.0.0.1:8000` (app). Webhook público:
  `https://35-255-9-116.sslip.io/webhook`.
- Deploy = empaquetar (sin `.git`/`.env`/`__pycache__`/`*.db`), scp, rebuild:
  `python scripts/vm_ops.py deploy`. Las migraciones (aditivas) corren solas al boot.
- Diagnóstico estrella: el tráfico Caddy→app va en claro por loopback:
  `sudo tcpdump -i lo -A -s0 -l "tcp port 8000"` captura los status callbacks
  (sent/delivered/read/**failed + error JSON**) que el app no loguea.
  Automatizado: `python scripts/vm_ops.py capturar`.

## Meta WhatsApp Cloud API — lecciones pagadas

- **403 #131005 desde curl/Docker = token temporal**. Los tokens de "Generar token"
  son de USUARIO (24 h) y solo sirven desde la sesión del navegador de Alan. El fix
  NO es la IP: usa el token permanente del **System User** (Business Manager). Verifica
  con `python scripts/meta_ops.py token` (debe decir SYSTEM_USER, caduca "nunca").
- **131030** = destinatario no está en la lista de prueba del número demo (máx 5;
  desaparece con número real). Se agrega en API Setup y el dueño teclea el código.
- **131047** = mensaje libre fuera de la ventana de 24 h. El envío devuelve 200 + id
  y "falla" async por webhook. **Solución: plantillas de utilidad aprobadas** —
  `recordatorio_previo` / `recordatorio_hoy` / `recordatorio_vencido` (es_MX).
  Gestión: `python scripts/meta_templates.py create|list|delete`.
  En el código, cualquier `Outgoing` con `template=` sale como plantilla vía
  `wa.send_outgoing()`; el texto libre queda de fallback para otros providers.
- **wa_id de México lleva el 1 legacy**: +52 811... → wa_id `5218110111226`.
  `phones.py` ya lo maneja; no lo "arregles".
- La UI de Business/Developers cachea: recarga antes de creer una lista vacía.
  Dropdowns React: clic para enfocar + flecha ↓; si un clic no hace nada, agranda el
  viewport antes de culpar al framework.

## Herramientas (usa estas, no pasos manuales)

| Script | Para qué |
|---|---|
| `scripts/vm_ops.py` | `ps` `logs` `db` `deploy` `reminders` `capturar` en la VM |
| `scripts/meta_ops.py` | `token` `numero` `webhook` `enviar` contra Graph API |
| `scripts/meta_templates.py` | crear/listar/borrar plantillas de la WABA |
| `scripts/meta_smoke.py` | credenciales + helpers `read_env`/`graph`. **Ojo: ENVÍA** la plantilla `hello_world` al admin; el nombre "smoke test" engaña |
| `scripts/demo_conversation.py` | conversación simulada offline (provider console) |
| `scripts/seed_demo.py` | `sembrar` `yo` `estado` `limpiar` `limpiar-yo` datos de prueba en la base real |

Subagentes en `.claude/agents/`: `vm-prod` (operar la VM) y `meta-api` (Graph API).
Delega en ellos el trabajo mecánico para no quemar contexto de la sesión principal.

## Arquitectura en 5 líneas (dónde tocar qué)

- Textos → `app/src/loanbot/messages_es_mx.py` (TODO el copy vive ahí).
- Conversación admin+cliente → `commands.py` (función pura; regresa `list[Outgoing]`).
- Interés/tabulador → `amortization.py` (derivado del Loan, nunca se guarda).
- Recordatorios diarios → `reminders.py` (planner puro + runner con claim-before-send).
- Providers → `wa.py` (factory + `send_outgoing`), `meta_client.py`,
  `console_client.py`, `evolution_client.py`. DB → `models.py`/`crud.py`/`migrations.py`
  (migraciones SOLO aditivas: `ALTER TABLE ADD COLUMN`).

## Optimización de tokens

- Antes de explorar a mano, corre el script que ya lo hace.
- Lecturas de archivos grandes: por rangos, no completos.
- Tareas paralelas independientes (docs, CLIs, búsquedas) → subagentes en background.
- Los docs de producto viven en `README.md`, `GUIA.md`, `docs/` — no los dupliques.
