# Handoff — whatsapp-loan-bot

Fecha del corte: 2026-07-31. El código se verificó ese día sobre `6ee4a28`, en solo lectura,
sin enviar un mensaje y sin tocar producción. Para saber sobre qué estás parado hoy corre
`git log --oneline -5 main`: el número de arriba envejece solo, tu `git log` no.

Este documento es un prompt. Alan lo va a pegar tal cual al abrir una sesión nueva. Léelo
completo antes de correr nada.

**Dónde estás parado.**

| Dato | Valor |
|---|---|
| Repo | `C:\Users\Emerald\github\personal\whatsapp-loan-bot` (Windows 11, PowerShell 7) |
| Documento hermano | `docs/ESTADO-Y-PENDIENTES.md` — el inventario largo, con la evidencia de cada hueco. Este archivo es el resumen accionable de aquél |
| Punta de `main` al corte | `6ee4a28` (PRs #1..#5 mergeados). Verifica la de hoy con `git log --oneline -1 main` |
| VM | `ssh -i "$env:USERPROFILE\.ssh\google_compute_engine" Emerald@35.255.9.116` |
| SQL en la VM | `sudo docker compose exec -T postgres psql -U loanbot -d loanbot -c "SQL"` (tablas en **singular**) |

**Antes de correr cualquier cosa: estos comandos envían mensajes de WhatsApp de verdad.**
No los uses para "verificar" nada:

- `scripts/meta_ops.py enviar`
- `scripts/meta_smoke.py` — **manda la plantilla `hello_world` al número del admin**; el
  nombre "smoke test" engaña
- `scripts/vm_ops.py reminders` (dispara `POST /admin/run-reminders`)
- `scripts/seed_demo.py sembrar` y `scripts/seed_demo.py yo`
- dar de alta un préstamo por el bot: `_flow_nuevo` termina mandándole el primer
  recordatorio al deudor (`commands.py:690-693`)

Sí son inocuos: `vm_ops.py ps|logs`, `meta_ops.py token|numero|webhook`,
`meta_templates.py list`, `seed_demo.py estado`, `seed_demo.py limpiar`/`limpiar-yo` y
`demo_conversation.py`. `vm_ops.py db` es inocuo **solo con `SELECT`**: ejecuta el SQL que
le pases contra la base de producción.

**Y lo más importante, que no vas a deducir leyendo el código: la política de WhatsApp
prohíbe expresamente el giro de este bot.** La sección 4 de la política de mensajería de
WhatsApp Business lista entre lo prohibido el préstamo entre particulares y la cobranza de
deuda, y aclara que aplica sin importar qué licencias tenga el negocio. No hay excepción
que aplique, no hay arreglo técnico, y la sanción es el cierre de cuenta —con alcance a
toda la organización, y la cuenta técnica está a nombre de Alan—. El riesgo **ya está vivo
hoy** con el número de prueba; migrar al número real no lo estrena, lo hace más visible.
Léelo completo en `docs/ARRANQUE-GERARDO.md` sección 5 **antes de proponerle a Alan
cualquier cosa que aumente el alcance** (número real, más clientes, más volumen). Está
pendiente de decisión de Gerardo: no la tomes por él, y no la escondas.

---

## Contexto en 10 líneas

1. Vas a retomar un bot de WhatsApp que le sirve a un prestamista informal para llevar su
   libro de deudas: alta de préstamos, interés simple 10%, tabulador de cuotas,
   recordatorios diarios automáticos y un modo cliente donde el deudor consulta saldo,
   reporta pagos y pide prórrogas.
2. **Alan (+16026863712)** es el dueño del proyecto y quien opera el bot hoy: está en
   `ADMIN_PHONES`. **Gerardo (+528110111226)** es el prestamista para quien se construye
   esto y el súper admin que aprueba pagos y convenios: está en `SUPER_ADMIN_PHONES`. No
   existe nadie más. Detalle que confunde si no se dice: `_is_admin`
   (`commands.py:96-102`) une las dos listas, así que **Gerardo también recibe el menú de
   operador completo**; lo exclusivo del súper admin es `aprobar`/`rechazar`
   (`_is_super_admin`, `commands.py:105-110`). Y Gerardo es además `customer` #1, o sea
   deudor de su propio bot.
3. El stack es FastAPI + Postgres + APScheduler, con providers intercambiables de WhatsApp:
   Meta Cloud API (el de producción), Evolution (legacy) y console (offline).
4. Corre en una VM e2-micro de Google Cloud (35.255.9.116) con `docker compose` y Caddy
   por delante. Webhook público: `https://35-255-9-116.sslip.io/webhook`.
5. El código está sano: 130 pruebas en verde, ruff limpio, mypy strict limpio, cero
   TODO/FIXME en 5,582 líneas. La deuda no está en el código, está en la operación.
6. El producto funciona de punta a punta para quien ya viene conversando con el bot.
7. Lo que NO funciona: las 4 plantillas de utilidad de Meta siguen en PENDING, así que
   cada recordatorio falla con 132001 y cae a texto libre. Fuera de la ventana de 24 h el
   texto libre no llega y aun así se contabiliza como enviado.
8. El número de WhatsApp es el de PRUEBA gratis de Meta: máximo 5 destinatarios agregados a
   mano y caducidad de facto. Migrar a número real es prerrequisito de cualquier cliente
   nuevo (ver `docs/RUNBOOK-NUMERO-REAL.md`).
9. La base de producción **no tiene respaldo automático**. Hay un solo dump manual, en el
   mismo disco que la base. Ese es el pendiente técnico número uno (el de negocio es el
   riesgo de política, arriba).
10. En la base conviven 2 clientes reales y 6 de prueba, marcados y borrables con un
    comando. Nadie los ha dado de baja todavía.

---

## Reglas que no puedes romper

- **Todo en español (es-MX, tuteo).** Respuestas al usuario, documentación, copy del bot,
  mensajes de commit. Nunca voseo. Todo el copy vive en `app/src/loanbot/messages_es_mx.py`.
- **Mensajes de prueba SOLO a dos números**: Alan +16026863712 y Gerardo +528110111226.
  Jamás a otro número. Si un comando enviaría un mensaje a alguien más, no lo corras.
- **Nunca imprimas ni copies secretos.** `META_ACCESS_TOKEN`, `META_APP_SECRET`,
  `META_VERIFY_TOKEN`, `ADMIN_TOKEN`, `POSTGRES_PASSWORD`. Reporta a lo mucho si la
  variable existe y cuántos caracteres mide. Para usarlos en la VM: grep server-side de
  `~/loanbot/.env`, nunca traigas el valor al chat.
- **No corras `gh auth token`** ni ningún comando que imprima credenciales de GitHub.
- **Producción autorizada en modo autónomo, pero todo deploy corre la suite completa antes**:
  `cd app && uv run pytest`. Sin excepciones.
- **Un solo ambiente: todo es producción.** No propongas staging ni dev. Si necesitas datos
  para probar, siembra datos marcados y reversibles con `scripts/seed_demo.py`.
- Las migraciones son **solo aditivas** (`ALTER TABLE ADD COLUMN`). Cualquier migración no
  aditiva va a mano, con respaldo previo, y solo después de que exista respaldo automático.
- Todo el código de producción es Python. Los scripts de `scripts/` son stdlib puro; el app
  usa `uv`.

---

## Lo primero que debes hacer

Corre esto en orden antes de proponer nada. Son cinco pasos y te dejan orientado.

1. **Lee las reglas del proyecto.**
   `CLAUDE.md` (reglas operativas, lecciones pagadas de la API de Meta, tabla de
   herramientas) y `AGENTS.md` (estilo de código y comandos de desarrollo). Espera
   encontrar ahí los comandos exactos de setup, lint, typecheck y deploy.

2. **Lee el estado y los pendientes.**
   `docs/ESTADO-Y-PENDIENTES.md`: el inventario detallado, con la evidencia de cada hallazgo
   y la sección final de comandos de verificación. Este handoff es su resumen accionable;
   cuando se contradigan, gana el inventario. **`docs/ARRANQUE-GERARDO.md` sección 5 es
   lectura obligada** (ver el bloque de arriba). Complementos: `docs/ARQUITECTURA.md`,
   `docs/DEPLOY.md` y `docs/RUNBOOK-NUMERO-REAL.md`.

3. **Confirma que el repo está sano.** (Un solo `cd`: los tres comandos corren desde `app/`.)
   ```powershell
   cd app
   uv run pytest -q
   uv run ruff check src tests
   uv run mypy src
   ```
   Espera `130 passed` (10-15 s), `All checks passed!` y `Success: no issues found in 19
   source files`. Si algo falla, eso es lo primero que arreglas: el baseline verde es lo que
   hace seguro tocar producción.

4. **Mira la VM sin tocarla.**
   ```
   python scripts/vm_ops.py ps
   python scripts/vm_ops.py logs
   ```
   Espera `loanbot_app` y `loanbot_postgres` ambos `(healthy)` con `RestartCount=0`, y en
   los logs la corrida diaria de recordatorios de las 09:00 CDMX (15:00 UTC) con la línea
   `reminder run: ... planned=N sent=N failed=N`. Muy probablemente veas también el
   `ERROR ... (#132001) template ... does not exist in es_MX` seguido del fallback a texto
   libre: eso es lo esperado hoy, no una novedad.

5. **Mira el estado real de Meta.**
   ```
   python scripts/meta_ops.py token
   python scripts/meta_templates.py list
   ```
   El token debe decir `SYSTEM_USER` y caducidad "nunca" (si dice otra cosa, es un token
   temporal de 24 h y todo va a dar 403 #131005 — el fix es el System User, no la IP). En
   plantillas espera ver `recordatorio_previo`, `recordatorio_hoy`, `recordatorio_vencido` y
   `actualizacion_cuenta`, las cuatro `es_MX UTILITY` en **PENDING**. Si alguna ya salió
   APPROVED, ese es el mejor cambio del día y hay que decírselo a Alan de inmediato.

Opcional, si vas a tocar la base: `python scripts/seed_demo.py estado` te dice qué hay
sembrado y qué es real, sin modificar nada.

---

## Estado actual verificado

**Repo.** 19 módulos fuente, 5,582 líneas entre `src` y `tests`. 130 pruebas en verde en
~10 s. ruff y mypy strict limpios. Cero TODO/FIXME/HACK. Única deuda declarada: 26
`# type: ignore` (14 en `commands.py`, 12 en `crud.py`), todos por límites de tipado de
SQLModel. Módulos grandes: `commands.py` 936 líneas, `messages_es_mx.py` 555, `crud.py` 384,
`webhook.py` 262.

**Comandos que existen de verdad.** Admin (13, en `commands.py:296-323` más `salir` en
:263-265): menu/ayuda/hola/start —y los alias `/menu` y `/start`—, nuevo, lista, tabla,
recordar, pagado, cancelar, interes, pendientes, aprobar, rechazar, probar, salir. Cliente
(5; los cuatro primeros se detectan por substring en `commands.py:777-785`, `salir` se
intercepta antes en `:281-284`): saldo, tabla, pagué, arreglo, salir. **No existen**
historial, reporte, cartera, exportar, buscar, editar, borrar, refinanciar, abono, clientes,
resumen, hoy ni vencidos: todos devuelven "No entendí eso".

**VM.** e2-micro, Ubuntu 24.04, 955 MB de RAM **sin swap**, disco al 18%. `app` y `postgres`
healthy, `restart: unless-stopped`, docker y containerd enabled (el stack revive solo tras
un reinicio). Caddy con certificado Let's Encrypt válido hasta el 29/10/2026 y renovación
ACME automática. `/health` responde 200 con `{"status":"ok","db":true,"wa":true,
"provider":"meta"}`. Recordatorios configurados: `SEND_HOUR=9`,
`TIMEZONE=America/Mexico_City`, `PRE_DUE_DAYS=3`, `OVERDUE_EVERY_DAYS=2`. Pendiente de
reinicio por parche de `libc6`. Sin fail2ban, sin ufw, sin agente de monitoreo, sin cron de
respaldo, sin rotación de logs de Docker. `~/loanbot` es un clon de git abandonado con 15
archivos "modificados" porque el deploy es un tar por encima: **no hay forma de saber qué
commit corre en producción**.

**Base** (~8 MB). `customer` 8, `loan` 8, `payment` 3, `arrangement` 1, `reminderlog` 3,
`convstate` 0, `admin` 0 (la tabla `admin` está muerta: la autorización sale del `.env`).
Reales: #1 Gerardo García +528110111226 con préstamo #1 ACTIVE, y #2 Mónica Flores
+16026860372 con préstamo #2 CANCELLED. De prueba: #8..#12 con `notes='SEED_DEMO'` y
teléfonos ficticios +1555555-01XX, y #14 con `notes='PRUEBA_ADMIN'` (Alan dado de alta como
deudor, préstamo #14 ACTIVE que le genera recordatorios reales). Integridad referencial
limpia: 0 huérfanos. Las 4 FKs no tienen `ON DELETE`, así que borrar exige orden explícito.
`customer.phone_e164` tiene índice pero **no** es único.

**Meta.** Número de PRUEBA gratis (+1 555-671-2361), 5 destinatarios verificados a mano.
Token permanente de System User (verificar con `meta_ops.py token`). Las 4 plantillas es_MX
en PENDING: por eso cada recordatorio intenta plantilla, recibe 132001, cae a texto libre y
se contabiliza como enviado sin evidencia de entrega.

---

## Cola de trabajo priorizada

Ataca en este orden. Los primeros tres son los que hacen que el sistema pueda perder algo
sin que nadie se entere.

### 1. Respaldo automático de Postgres, fuera de la VM, con restauración probada — BLOQUEANTE
La base es la única fuente de verdad de quién debe cuánto y hoy solo existe
`~/backups/loanbot_20260731080724.sql` (8.6 kB, hecho a mano, en el mismo disco). El cron ya
está escrito en `docs/DEPLOY.md:129-133` y nunca se instaló. El escenario realista no es la
falla del disco de Google: es un `docker compose down -v` o el borrado de la VM.
**Listo cuando**: (a) el cron de `pg_dump | gzip` corre a las 03:00 con retención de 7 días
y `umask 077`; (b) existe una copia diaria FUERA de la VM (scp a la laptop de Alan o bucket
con lifecycle); (c) restauraste un dump en una base desechable y `\dt` muestra las 7 tablas;
(d) `docs/RESTAURACION.md` describe crear VM, instalar Docker+Caddy, restaurar el `.env`,
`docker compose up -d`, `psql < dump` y re-apuntar el webhook en Meta.

### 2. Monitor externo de `/health` — minutos de trabajo, mejor relación esfuerzo/beneficio
Hoy nadie se entera si el bot deja de responder. Los agentes de ops están inactivos y no hay
alerta de ningún tipo.
**Listo cuando**: `https://35-255-9-116.sslip.io/health` está dado de alta en un monitor
gratuito con chequeo cada 5 min y alerta a alan@tantia.tech, y la alerta salta también si el
cuerpo deja de contener `"wa":true`. Ojo con el hallazgo de la trampa: cada sonda dispara una
llamada a Graph, así que primero cachea esa sonda 60 s o parte la ruta en dos.

### 3. Leer los status callbacks de Meta y dejar de mentir en `reminderlog`
`parse_meta_inbound` (`webhook.py:124-162`) solo mira `value["messages"]` y nunca
`value["statuses"]`. Los `failed` con su JSON de error (131047 ventana cerrada, 131030 fuera
de la lista de prueba, 131026 no entregable) llegan al webhook y se tiran. Por eso el
diagnóstico estrella es `tcpdump` en loopback: el app está ciego a sus propios fallos de
entrega. Y `reminderlog` no guarda estado ni `wamid`, así que "sent=1" no significa
"entregado". Esto absorbe los hallazgos de "recordatorio falla en silencio",
"recordatorio marcado enviado sin entrega" y la mitad de "la bitácora miente".
**Listo cuando**: existe `parse_meta_statuses(payload)`, cada `status='failed'` se loguea a
nivel ERROR con código y título, `reminderlog` tiene (migración aditiva) columnas de
`provider_message_id`, estado y canal usado (plantilla o texto), y un `failed` asíncrono
reabre el recordatorio para el siguiente run.

### 4. Plantillas es_MX y número real — depende de Meta, empújalo en paralelo
Mientras las 4 plantillas sigan PENDING, el motor de recordatorios solo funciona con quien ya
venía conversando. Con el número de prueba puede que nunca aprueben.
**Listo cuando**: `meta_templates.py list` muestra las 4 en APPROVED, o queda escrito en
`docs/RUNBOOK-NUMERO-REAL.md` el siguiente paso concreto y quién lo bloquea. Pregúntale a
Alan antes de recrear o borrar plantillas. **Y antes de empujar el número real**: esa
migración es justo lo que vuelve visible el problema de política (sección 4: la cobranza de
deuda está prohibida). No la avances sin que Gerardo haya decidido — punto 1 de las
preguntas abiertas.

### 5. `try/except` por mensaje en el webhook
El bucle de `webhook.py:246-262` no tiene manejo de excepciones: cualquier error sale como
HTTP 500 y Meta reentrega. No hace falta estado corrupto — `str.isdigit()` acepta
superíndices que `int()` rechaza, y el patrón `isdigit()+int()` aparece en cuatro lugares
(`commands.py:146-148`, `:447` con `:453`, `:867-872` y `crud.py:134-135`). Reproducido: mandar `²`
en el paso de cuotas devuelve 500, igual que `aprobar p²`. Además, si el primer mensaje de
un lote truena, los demás nunca se procesan.
**Listo cuando**: cada mensaje se procesa en su propio `try/except` que loguea, limpia el
`ConvState` de ese teléfono, responde `M.UNKNOWN` y devuelve 200 siempre; y el patrón
`isdigit()+int()` está reemplazado por `try/except ValueError`. Prueba de regresión incluida.

### 6. Comando admin `abono <ref> <monto>`
Gerardo cobra en efectivo y en persona, y ese abono no tiene forma de entrar al sistema:
`crud.create_payment` solo se invoca desde el flujo del cliente (`commands.py:897`). El
deudor sigue siendo cobrado por el monto completo y `flip_overdue` lo marca vencido por una
deuda ya cubierta. Hay rodeos (`pagado` liquida todo, `interes` baja el total,
`cancelar`+`nuevo` reemite), pero desactualizan el libro.
**Listo cuando**: el admin puede registrar un abono parcial que se aprueba de inmediato
(el admin es la autoridad), reusando `_begin_select` para resolver la referencia y la lógica
de recálculo de `_decide_payment` (`commands.py:459-498`), con prueba en `test_flows_v2.py`.

### 7. Saldo del cliente con más de un préstamo
En `_client_engine` (`commands.py:787-792`) el menú por defecto usa `loans[0]` y muestra ese
saldo como si fuera el total: el cliente cree que debe menos. Los comandos explícitos sí
desambiguan. Hoy ningún cliente tiene dos préstamos, pero un segundo préstamo al mismo
deudor es rutina en este negocio.
**Listo cuando**: el menú suma el balance de todos los préstamos abiertos (o los lista si son
más de uno), y `test_flows_v2.py` cubre cliente con dos préstamos: menú, `pick` válido y
`pick` inválido — hoy `client_pick_loan` no tiene ni una prueba.

### 8. Higiene de la VM (un bloque de 15 minutos)
Swap de 2 GB (`fallocate`+`mkswap`+`swapon`+`fstab`) antes del próximo deploy, porque
`vm_ops.py deploy` compila la imagen EN la VM y ese es el pico que tumba un e2-micro sin
swap. Rotación de logs de Docker vía `logging` por servicio en `docker-compose.yml`
(max-size 10m, max-file 3) para que viaje en el deploy. `docker builder prune` libera ~257
MB. `chmod 600 ~/loanbot/.env`, `chmod 700 ~/backups`. `rm ~/loanbot.tgz` (ese tarball viejo
sí lleva dentro un `./.env` con secretos vivos; el deploy actual ya lo excluye) y mover
`~/loanbot/.env.bak.*` fuera del árbol del repo. En el repo, cambiar `.env` por `.env*` con
`!.env.example` en `.gitignore`. Reinicio pendiente por `libc6`: hazlo **después** del
respaldo, no antes.
**Listo cuando**: `swapon --show` muestra 2 G, `docker inspect` muestra las opciones de log,
`ls -la` confirma los permisos y `docker compose ps` + `curl /health` pasan tras el reinicio.

### 9. Trazabilidad del deploy
`vm_ops.py deploy` no deja rastro del SHA. `/health` reporta `version 0.1.0` fija y el clon
de git de la VM es decorativo. El rollback sí existe (`git checkout <sha>` +
`vm_ops.py deploy`); lo que falta es la etiqueta.
**Listo cuando**: el deploy escribe el SHA local en `~/loanbot/DEPLOYED_SHA` y `/health` lo
expone como campo `commit`.

### 10. Fricción del producto (barata, alto retorno con Gerardo)
- El menú promete, textual, `También entiendo frases como «préstamo nuevo» o «ver
  clientes».` y es falso: `_start` (`commands.py:292-293`) compara solo la primera palabra.
  O quitas la línea de `messages_es_mx.py:30` o buscas la palabra clave en cualquier
  posición.
- Una nota de voz o una foto del comprobante reciben silencio absoluto
  (`webhook.py:232-244`): contesta "por ahora solo leo texto" y avísale al súper admin que
  llegó un comprobante.
- La detección de intención por substring desvía: "no pagué nada todavía" abre el flujo de
  pago, "cuál es la fecha de mi pago" abre el de prórroga, "pagué 500" tira el 500 y lo
  vuelve a preguntar. Nada de esto escribe en la base sin confirmación, así que es confusión,
  no basura en la bandeja. Arregla en este orden: detectar negación, extraer el número del
  mismo mensaje, ampliar el diccionario y mover "fecha" a frases específicas.
- `_flow_nuevo` no reconoce "menu"/"lista" en ningún paso y los guarda como nombre del
  cliente; `_continue_flow` sí lo hace en el paso `ref` (`commands.py:558-564`). Extrae el
  escape a un helper.
- Al descartar un flujo caduco por TTL, contesta ("se me pasó el hilo, ibas a reportar un
  pago de $X, ¿lo retomamos?") en vez de callar. **No subas el TTL a la ligera**: alargarlo
  aumenta el bug opuesto, que un "hola" del día siguiente se coma como monto.
- Una línea en el menú del admin: "si también eres deudor, escribe *probar*". Aplica hoy a
  Gerardo, que es súper admin y a la vez customer #1.

### 11. Validaciones de dinero
`_parse_amount` (`commands.py:119-130`) solo exige finito y >0: `1e300` se acepta y produce
un mensaje de 300 dígitos. Un sobrepago de $99,999 contra una deuda de $1,000 liquida el
préstamo y el excedente desaparece por `max(0.0, ...)` en `_loan_balance`. Y un cliente puede
reportar el mismo pago tres veces: se crean tres solicitudes idénticas y si el súper admin
aprueba las tres, el saldo se reduce al triple.
**Listo cuando**: hay techo en `_parse_amount`, el paso de confirmación del cliente compara
contra `_loan_balance` y avisa del sobrepago, el mensaje al admin dice cuánto sobró, el
nombre se recorta a 80 caracteres, y `create_payment` detecta un PENDING equivalente de las
últimas 24 h (o `pendientes` marca los duplicados).

### 12. Limpieza antes del primer cliente real de Gerardo
6 de 8 clientes son de prueba. Están marcados y son reversibles, pero el préstamo #14 le
genera recordatorios reales a Alan y hay un pago y un convenio PENDING de demo en
`pendientes`.
**Listo cuando**: `docs/ARRANQUE-GERARDO.md` incluye el paso "corre
`python scripts/seed_demo.py limpiar` y `limpiar-yo`, verifica con `estado`" y ese paso se
ejecutó. Pregúntale a Alan qué hacer con Mónica Flores (#2, préstamo de $1 CANCELLED,
teléfono real sin dueño confirmado) antes de borrar nada.

### 13. Deuda menor, cuando sobre tiempo
`hmac.compare_digest` en `main.py:86` (el resto del código ya usa comparación de tiempo
constante). `pool_pre_ping=True, pool_recycle=1800` en `db.py:19`. Borrar código muerto:
`crud.get_arrangement`, `db.get_session` y decidir qué hacer con la tabla `Admin`, cuyo
docstring miente ("DB-backed; env list seeds it" — ni se lee ni se siembra). Pruebas de
`MetaClient` con `httpx.MockTransport` (0 pruebas hoy del único provider de producción).
Partir mensajes de más de ~3,800 caracteres en varios `Outgoing` (la tabla cruza el límite
de WhatsApp alrededor de las 105 cuotas; `lista`, alrededor de 49 préstamos). Responder 200
antes de mandar (BackgroundTasks) — pero recuerda que el único worker de uvicorn es hoy la
protección contra las carreras, así que ese cambio va junto con el dedupe por `wamid`.

---

## Trampas conocidas

- **El app está ciego a los fallos de entrega.** Un texto libre fuera de la ventana de 24 h
  devuelve HTTP 200 con id y "falla" después por webhook de status, que el app tira. El
  `ReminderLog` queda escrito como enviado y nunca se reintenta. **Probar con el número de
  Alan da señal falsa de salud** porque su ventana siempre está abierta. Para ver la verdad:
  `python scripts/vm_ops.py capturar` (tcpdump en loopback, porque el tráfico Caddy→app va
  en claro).
- **El ruteo es admin-first.** `handle_message` evalúa `_is_admin` antes de buscar al
  `Customer`, así que un admin dado de alta como deudor escribe "saldo" y recibe
  "No entendí eso". La puerta al motor de cliente es el comando `probar`, y `salir` regresa.
  Es diseño, no bug — pero el menú no lo dice.
- **`FLOW_TTL = 12 h` y el estado se descarta en silencio** (`commands.py:67` y `258-260`).
  El "sí" que llega tarde cae al menú genérico y el reporte nunca se registra.
- **La intención del cliente se detecta por substring** en orden fijo
  (`commands.py:777-785`): "fecha" en cualquier parte abre el flujo de prórroga, "pagu" abre
  el de pago aunque venga negado, y los números del mismo mensaje se ignoran.
- **Los modelos SQLModel no declaran `relationship()`**, así que los borrados necesitan
  flush explícito entre niveles de llave foránea, y en el orden correcto: pagos/convenios/
  recordatorios → préstamo → cliente. El único borrador correcto que existe está en
  `scripts/seed_payload.py:301-346`; cópialo, no lo reinventes.
- **El wa_id de México lleva el 1 legacy**: +52 811... → wa_id `5218110111226`. `phones.py`
  ya lo maneja. **No lo "arregles".**
- **La imagen de Docker no incluye `scripts/`.** Los CLIs de `scripts/` corren desde tu
  máquina contra la VM por SSH o contra Graph API por HTTPS; no los busques dentro del
  contenedor.
- **Las tablas de Postgres van en SINGULAR**: `customer`, `loan`, `payment`, `arrangement`,
  `reminderlog`, `admin`, `convstate`. Un `SELECT * FROM customers` falla y te hace perder
  cinco minutos.
- **El Bash tool es Git Bash, no PowerShell.** Sintaxis POSIX: `/dev/null`, diagonales
  normales, `$VAR`. Nada de here-strings de PowerShell ni continuación con backtick. Para
  cmdlets de Windows usa el tool de PowerShell, que tiene su propia sintaxis.
- **`base64` sobre ssh falla con payloads grandes.** Si vas a mandar un script o un archivo
  a la VM, escríbelo con heredoc o mándalo con `scp`; no lo encodees en la línea de comando.
- **La UI de Business/Developers de Meta cachea.** Recarga antes de creer una lista vacía.
  Y si un clic en un dropdown de React no hace nada, agranda el viewport antes de culpar al
  framework.
- **403 #131005 desde curl/Docker = token temporal**, no la IP. Los tokens de "Generar
  token" son de USUARIO (24 h) y solo sirven desde la sesión del navegador de Alan. Usa el
  permanente del System User.
- **131030** = destinatario fuera de la lista de prueba del número demo (máx 5). **131047** =
  mensaje libre fuera de la ventana de 24 h. **132001** = la plantilla no existe en ese
  idioma (lo que pasa hoy, porque siguen PENDING).
- El súper admin aprueba pagos sin verificar `loan.status`: se puede aprobar un pago contra
  un préstamo ya cancelado y el bot le manda al deudor el saldo de un préstamo muerto.
- **El docstring de `reminders.py` (líneas 9-11) miente**: dice que la fila de `ReminderLog`
  se escribe *solo si el envío tuvo éxito*, cuando el código hace lo contrario —
  *claim-before-send*: escribe la fila antes (`reminders.py:159`) y la borra si el envío
  falla en el momento (`:172`). Créele al código, no al docstring.
- **Un préstamo nuevo manda mensaje al instante.** `_flow_nuevo` termina devolviendo el
  primer recordatorio al deudor como plantilla (`commands.py:690-693`). Dar de alta un
  préstamo NO es una operación silenciosa: es un mensaje real a un teléfono real.

---

## Herramientas que ya existen

Úsalas. No hagas los pasos a mano y no quemes contexto explorando lo que un script ya
resuelve.

| Script | Para qué |
|---|---|
| `scripts/vm_ops.py` | `ps` `logs` `db` `deploy` `reminders` `capturar` contra la VM |
| `scripts/meta_ops.py` | `token` `numero` `webhook` `enviar` contra Graph API |
| `scripts/meta_templates.py` | crear / listar / borrar plantillas de la WABA |
| `scripts/meta_smoke.py` | smoke test de credenciales; helpers `read_env` / `graph`. **Manda** la plantilla `hello_world` al admin |
| `scripts/demo_conversation.py` | conversación simulada offline (provider console, sin red) |
| `scripts/seed_demo.py` | `sembrar` `yo` `estado` `limpiar` `limpiar-yo` — datos de demo marcados. **`sembrar` y `yo` envían mensajes reales**; el resto no |
| `scripts/seed_payload.py` | la lógica del sembrado; ahí vive el borrado con flush correcto |

| Subagente | Para qué |
|---|---|
| `.claude/agents/vm-prod.md` | operar la VM (SSH, docker, psql, logs) |
| `.claude/agents/meta-api.md` | trabajo contra Graph API y la consola de Meta |

Delega en los subagentes el trabajo mecánico para no quemar el contexto de la sesión
principal. Antes de explorar a mano, corre el script que ya lo hace. Lee archivos grandes por
rangos, no completos. Los docs de producto viven en `README.md`, `GUIA.md` y `docs/`: no los
dupliques.

Comandos de desarrollo (de `AGENTS.md`): `cd app && uv sync` para instalar,
`uv run uvicorn loanbot.main:app --reload` para dev, `uv run pytest` para la suite,
`uv run ruff check src tests` y `uv run mypy src` para lint y tipos.

**Para verificar cualquier afirmación de este documento** —los greps, las consultas SQL de
solo lectura, los comandos de la VM y el estado de Meta— usa la última sección de
`docs/ESTADO-Y-PENDIENTES.md` ("Cómo verificar cualquier cosa de este documento"): ahí está
cada comando ya escrito, con el resultado que debe dar. No los inventes de nuevo.

---

## Cómo entregas el trabajo

- Nunca trabajes directo sobre `main`: rama nueva, commits en español, PR. Los PRs #1..#5
  ya están mergeados; sigue ese patrón.
- **Antes de cualquier deploy y de abrir cualquier PR**: `cd app && uv run pytest` en verde,
  más `uv run ruff check src tests` y `uv run mypy src` limpios. Sin excepciones.
- El deploy es `python scripts/vm_ops.py deploy` (empaqueta sin `.git`/`.env`/`__pycache__`,
  sube por scp y reconstruye; las migraciones aditivas corren solas al boot).
- Después de un deploy, verifica con `python scripts/vm_ops.py ps` y `curl
  https://35-255-9-116.sslip.io/health` — **no** con `vm_ops.py reminders`, que envía.
- Si tocas copy del bot, va en `app/src/loanbot/messages_es_mx.py` y en español de México
  (tuteo). Si tocas el esquema, la migración es aditiva (`ALTER TABLE ADD COLUMN`).

---

## Preguntas abiertas para Alan

No asumas nada de esto. Pregunta antes de actuar.

1. **Riesgo de política — la pregunta que ordena a todas las demás.** ¿Gerardo ya leyó la
   sección 5 de `docs/ARRANQUE-GERARDO.md` y decidió si acepta que Meta prohíbe la cobranza
   de deuda? Las tres salidas son: aceptar el riesgo a sabiendas, quedarse en la escala de
   prueba sin migrar, o evaluar SMS como canal alterno. Mientras no haya respuesta, no
   empujes nada que aumente el alcance. Si la respuesta es "acepto el riesgo", entonces el
   respaldo de la base (punto 1 de la cola) deja de ser higiene y pasa a ser el plan de
   continuidad del negocio.
2. **Número real de WhatsApp**: ¿se migra ya del número de prueba de Meta, o se sigue
   operando con los 5 destinatarios verificados? De la respuesta depende si las plantillas
   pueden aprobarse alguna vez y si Gerardo puede cargar clientes reales. Depende de la
   pregunta 1.
3. **Copia de respaldo fuera de la VM**: ¿a dónde va? ¿scp a tu laptop, bucket de Cloud
   Storage (requiere ampliar el scope de la service account), o las dos cosas? ¿Y quién
   guarda la llave de cifrado, dado que el dump lleva teléfonos reales?
4. **Mónica Flores (customer #2, +16026860372, préstamo de $1 CANCELLED)**: ¿es un cliente
   real, una prueba tuya, o un número de alguien más? Si alguien escribe desde ese número, el
   bot lo saluda por su nombre. Hay tres salidas: dejarlo como historia, borrarlo, o
   reactivarlo (esto último hoy exige SQL a mano).
5. **Datos de demo**: ¿cuándo se corren `limpiar` y `limpiar-yo`? Mientras el préstamo #14
   siga ACTIVE te van a llegar recordatorios reales a tu celular.
6. **Comando `abono`**: ¿el abono que registra el admin se aprueba solo, o Gerardo quiere que
   pase por el mismo circuito de aprobación que los pagos reportados por el cliente?
7. **Tabla `admin`**: ¿se implementa la autorización desde base (permitiría dar de alta
   operadores sin redeploy) o se borra el modelo y los permisos se quedan solo por env?
8. **Reinicio de la VM** por el parche de `libc6`: ¿te aviso y lo hacemos juntos, o lo
   programo en una ventana de madrugada? El stack revive solo, pero conviene hacerlo después
   de que el respaldo esté corriendo.
9. **Alcance del siguiente sprint**: ¿la prioridad es que el sistema deje de mentir sobre las
   entregas (puntos 1-3 de la cola) o que Gerardo tenga los comandos que le faltan
   (puntos 6-7)? La respuesta cambia el orden de todo lo demás.
