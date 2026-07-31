# scripts/ — herramientas de operación del loanbot

Todas corren con cualquier Python 3.12+ **sin instalar nada** (solo stdlib, no
hace falta el virtualenv del app). Leen credenciales de `.env` en la raíz del
repo y **jamás imprimen un secreto** — del token solo se muestra su longitud.

| Script | Qué hace | Necesita |
|---|---|---|
| `vm_ops.py` | Operar la VM de producción: logs, estado, SQL, deploy, recordatorios, espiar webhooks | llave SSH de la VM |
| `meta_ops.py` | Consultar/operar la Graph API de Meta: token, número, webhook, envíos de prueba | `.env` con credenciales de Meta |
| `meta_smoke.py` | Prueba de humo tras pegar un token nuevo: valida y envía `hello_world` al admin | `.env` con credenciales de Meta |
| `meta_templates.py` | Crear / listar / borrar las plantillas de recordatorio en la WABA | `.env` con credenciales de Meta |
| `demo_conversation.py` | Demo offline: conversa con el bot por HTTP y muestra el chat resultante | app local con `WHATSAPP_PROVIDER=console` |

## vm_ops.py — navaja suiza de la VM

```bash
python scripts/vm_ops.py ps                            # contenedores + /health formateado
python scripts/vm_ops.py logs --minutos 30             # logs recientes del app
python scripts/vm_ops.py logs --grep "webhook"         # logs filtrados (regex, sin mayúsculas)
python scripts/vm_ops.py db "select count(*) from loan"
python scripts/vm_ops.py db --escribir "update ..."    # escrituras: pide confirmación s/n
python scripts/vm_ops.py deploy                        # empaqueta, sube, build y espera /health
python scripts/vm_ops.py reminders                     # dispara POST /admin/run-reminders
python scripts/vm_ops.py capturar --segundos 60        # espía los webhooks de Meta en vivo
```

- Todos los subcomandos aceptan `--vm usuario@ip` y `--llave RUTA` para apuntar
  a otra máquina (default: `Emerald@35.255.9.116` con
  `~/.ssh/google_compute_engine`).
- `db` es de **solo lectura por default**: cualquier cosa que no sea
  `select`/`with`/`show`/`explain` exige `--escribir` y confirmación.
  Tablas: `customer`, `loan`, `payment`, `arrangement`, `reminderlog`,
  `admin`, `convstate`.
- `deploy` nunca toca el `.env` remoto (el paquete excluye `.git`,
  `__pycache__`, `.env` y `*.db`). Si `/health` no responde ok al final,
  lo dice y sugiere revisar logs.
- `reminders` lee el `ADMIN_TOKEN` del `.env` **dentro del servidor**; el
  secreto nunca viaja ni se muestra.
- `capturar` usa el truco probado de tcpdump en la interfaz `lo`: ahí pasa en
  claro el tráfico Caddy→app, incluidos los callbacks de status de Meta
  (sent/delivered/read/**failed** con código de error, p. ej. 131047 = ventana
  de 24 h) que el app no loguea en detalle. Ideal para responder "el envío dio
  200, ¿por qué no llegó?".

## meta_ops.py — Graph API sin abrir el navegador

```bash
python scripts/meta_ops.py token       # tipo (SYSTEM_USER vs USER), caducidad, permisos
python scripts/meta_ops.py numero      # número del bot + todos los de la WABA
python scripts/meta_ops.py webhook     # callback configurado, campos y apps suscritas
python scripts/meta_ops.py enviar --a +5218110111216                       # hello_world
python scripts/meta_ops.py enviar --a +52... --texto "hola"                # texto libre
python scripts/meta_ops.py enviar --a +52... \
    --plantilla recordatorio_hoy --params "Juan,$550 MXN,31/07/2026"
```

- `token` advierte en rojo si el token **no** es de System User: los tokens
  temporales de "Generar token" (24 h) fallan desde el servidor con 403
  #131005.
- `webhook` necesita `META_APP_ID` y `META_APP_SECRET` en `.env` para mostrar
  el callback; si faltan, se salta esa parte y te dice exactamente qué agregar.
- `enviar` traduce los errores típicos: **131030** (el destino no está en la
  lista de destinatarios de prueba) y **131047** (ventana de 24 h cerrada:
  solo plantillas). Ojo: "aceptado por Meta" no es "entregado" — el status
  real se ve con `vm_ops.py capturar`.

## meta_smoke.py y meta_templates.py

```bash
python scripts/meta_smoke.py                     # valida token + envía hello_world al admin
python scripts/meta_templates.py list            # plantillas y su estado de aprobación
python scripts/meta_templates.py create          # crea las 3 de recordatorio (idempotente)
python scripts/meta_templates.py delete NOMBRE
```

## demo_conversation.py

```bash
# con el app corriendo local con WHATSAPP_PROVIDER=console:
python scripts/demo_conversation.py
python scripts/demo_conversation.py --base-url http://127.0.0.1:8020
```
