# Estado y pendientes

Corte del 2026-07-31. El código se verificó sobre `6ee4a28` (en ese momento, la punta de `main`). Todo lo que sigue se verificó en solo lectura: ningún mensaje de WhatsApp fue enviado, ningún secreto fue leído ni impreso, y no se cambió nada en producción. Para saber sobre qué commit estás parado hoy, corre `git log --oneline -1 main` en vez de creerle a esta línea.

---

## Qué funciona hoy

Esto no es un prototipo: hay un servicio corriendo, con HTTPS válido, base de datos real y una suite verde. Lo concreto:

- **El código está sano y probado.** 19 módulos fuente, 5,582 líneas entre `src` y `tests`. `cd app && uv run pytest -q` da **130 passed** (entre 10 y 15 s según la máquina), `uv run ruff check src tests` da "All checks passed!" y `uv run mypy src` da "Success: no issues found in 19 source files". Cero `TODO`/`FIXME`/`HACK` en todo el árbol.
- **El servicio está arriba y responde.** `https://35-255-9-116.sslip.io/health` contesta 200 en menos de un segundo con `{"status":"ok","db":true,"wa":true,"provider":"meta","version":"0.1.0"}`. Certificado Let's Encrypt válido hasta el 2026-10-29, con renovación ACME automática visible en los logs de Caddy.
- **El stack se levanta solo.** `app` y `postgres` reportan `(healthy)`, `RestartCount=0` en ambos, política `unless-stopped`, y `docker`/`containerd` están `enabled`: si la VM se reinicia, el bot vuelve sin intervención.
- **La conversación de admin funciona y es una función pura.** `handle_message` (commands.py) no hace I/O: devuelve `list[Outgoing]` y todo el envío ocurre en `webhook.py` y `reminders.py`. Eso es lo que permite probar 130 casos sin tocar Meta.
- **13 comandos de admin operativos** (commands.py:296-323, más `salir` en :263-265): `menu`/`ayuda`/`hola`/`start` —también `/start` y `/menu`—, `nuevo`, `lista`, `tabla`, `recordar`, `pagado`, `cancelar`, `interes`, `pendientes`, `aprobar`, `rechazar`, `probar`, `salir`. Y 5 de cliente: `saldo`, `tabla`, `pagué`, `arreglo`, `salir`. Ojo: `_is_admin` (commands.py:96-102) une `ADMIN_PHONES` **y** `SUPER_ADMIN_PHONES`, así que Gerardo también recibe el menú de operador completo; lo que solo él puede hacer es `aprobar`/`rechazar` (`_is_super_admin`, :105-110).
- **El tabulador de amortización está bien hecho.** `amortization.py` deriva las cuotas del `Loan` (nunca las guarda), trabaja en centavos enteros y la última cuota absorbe el redondeo — no hay deriva de decimales.
- **El motor de recordatorios tiene la parte difícil resuelta.** `reminders.py` está partido en planner puro (`plan_reminders`) y runner efectivo (`run_reminders`), con *claim-before-send* apoyado en la restricción única `uq_reminder_once_per_day (loan_id, kind, sent_on)` y liberación del claim si el envío falla en el momento. Está bien probado (test_reminders.py, 243 líneas).
- **El scheduler dispara.** Hoy 2026-07-31 corrió a las 15:00:00 UTC = 09:00 CDMX, exactamente como está configurado (`SEND_HOUR=9`, `TIMEZONE=America/Mexico_City`, `PRE_DUE_DAYS=3`, `OVERDUE_EVERY_DAYS=2`).
- **Las migraciones son aditivas y corren solas al boot** (3 columnas + 1 fixup idempotente en `migrations.py`).
- **Integridad referencial intacta.** Las 4 llaves foráneas existen sin `ON DELETE`, y hoy hay **0 filas huérfanas** en `payment`, `arrangement`, `reminderlog` y `loan`.
- **Las verificaciones de firma están bien hechas** en el webhook: `hmac.compare_digest` para la firma de Meta (webhook.py:167), para el verify token (:181) y para el token de Evolution (:226).
- **Existen herramientas de operación reales**, no pasos manuales: `scripts/vm_ops.py` (`ps`, `logs`, `db`, `deploy`, `reminders`, `capturar`), `scripts/meta_ops.py`, `scripts/meta_templates.py`, `scripts/meta_smoke.py`, `scripts/demo_conversation.py`, `scripts/seed_demo.py` (verbos reales: `sembrar`, `yo`, `estado`, `limpiar`, `limpiar-yo`).

Lo que **no** funciona todavía y hay que decirlo aquí para no vender humo: los recordatorios solo llegan de verdad a quien tenga la ventana de 24 h abierta (las plantillas siguen PENDING), y el sistema no sabe si un mensaje se entregó o no.

---

## Qué hay en producción ahora mismo

### VM

| Dato | Valor |
|---|---|
| Instancia | e2-micro, `us-central1-a`, proyecto 422425274702 |
| SO | Ubuntu 24.04.4 LTS, kernel 6.17.0-1021-gcp |
| IP | 35.255.9.116 (webhook: `https://35-255-9-116.sslip.io/webhook`) |
| Uptime | 18 h 47 min (arranque 2026-07-31 00:52 UTC), load 0.10 |
| RAM | 955 MB totales, entre 552 y 577 usados según la lectura, ~390-400 disponibles, **sin swap** |
| Disco | 29 GB, 4.8 GB usados (18 %) |
| Contenedores | `loanbot_app` 86.7 MiB, `loanbot_postgres` 32.8 MiB, CPU ~0.17 % |
| OOM-kills | 0 en 7 días |

Puertos abiertos hacia afuera: solo 22, 80 y 443. `127.0.0.1:8000` (app), `:5432` (postgres) y `:2019` (admin de Caddy) son loopback. `ufw` está **inactivo**; la única barrera es la regla de VPC de GCP, que no se pudo leer (la service account de la VM solo tiene scopes de logging/monitoring/pubsub/trace). `sshd` con `PasswordAuthentication no` y 2 llaves autorizadas. Reloj en UTC con NTP sincronizado. Hay un **reinicio pendiente** desde el 31/07 06:43 por parche de `libc6`.

### Base de datos

`postgres` "loanbot", 8,111 kB. Conteos: `customer` 8, `loan` 8, `payment` 3, `arrangement` 1, `reminderlog` 3, `convstate` 0, `admin` 0.

| id | Cliente | Origen | Préstamo |
|---|---|---|---|
| 1 | Gerardo García +528110111226 | real | #1 $100 al 0 %, vence 2026-07-31, **ACTIVE** |
| 2 | Mónica Flores +16026860372 | real | #2 $1 al 0 %, vence 2026-08-01, **CANCELLED** |
| 8 | Lucía | `SEED_DEMO` | #8 $6,000, 4× quincenal, vence 08-03, ACTIVE |
| 9 | Ramón | `SEED_DEMO` | #9 $2,500, **OVERDUE** desde 07-19 |
| 10 | Beatriz | `SEED_DEMO` | #10 $4,000, 3× mensual, vence 08-10, ACTIVE |
| 11 | Ernesto | `SEED_DEMO` | #11 $1,800, vence 08-05, ACTIVE |
| 12 | Sofía | `SEED_DEMO` | #12 $900, PAID |
| 14 | Prueba (Alan) +16026863712 | `PRUEBA_ADMIN` | #14 $3,000, 3× quincenal, vence 08-05, ACTIVE |

Es decir: **6 de 8 clientes son datos de prueba**, marcados y reversibles con `python scripts/seed_demo.py limpiar` y `limpiar-yo`. Los pagos p4 (APPROVED), p5 (PENDING) y p6 (APPROVED) y el convenio c2 (PENDING, préstamo #9) son de la demo. Hay huecos de id (`customer` 3..7 y 13, `reminderlog` 2..3) de borrados anteriores sin bitácora.

### Meta / WhatsApp

- Número **de prueba gratis** de Meta (+1 555-671-2361): máximo 5 destinatarios verificados a mano, con caducidad de facto.
- Las 4 plantillas de utilidad es_MX (`recordatorio_previo`, `recordatorio_hoy`, `recordatorio_vencido`, `actualizacion_cuenta`) siguen en **PENDING**. `python scripts/meta_templates.py list` lo confirma hoy; las únicas APPROVED de la cuenta son `hello_world` y las de demo de Jasper's Market, en en_US.
- Consecuencia medida hoy a las 15:00:00 UTC: Graph devolvió `404 (#132001) template name (recordatorio_hoy) does not exist in es_MX`, el app cayó a texto libre, ese POST dio 200 y el runner registró `flipped_overdue=0 planned=1 sent=1 failed=0`.
- El `.env` de la VM tiene 29 variables. Solo se verificó **presencia y longitud** (`META_ACCESS_TOKEN` 201, `META_APP_SECRET` 33, `META_VERIFY_TOKEN` 49, `ADMIN_TOKEN` 41, `POSTGRES_PASSWORD` 41). Ningún valor salió de la VM.

### Respaldos y observabilidad

No hay ninguno de los dos. Sin crontab de usuario ni de root, sin systemd timer de respaldo, sin ops-agent, sin monitor externo, sin alertas, sin `fail2ban`. El único dump es `~/backups/loanbot_20260731080724.sql` (8,638 bytes, hecho a mano hoy 08:07 UTC, en el mismo disco que la base). Los logs de Docker usan `json-file` sin `max-size` ni `max-file`.

---

## Pendientes

Cuatro bandas. **Bloqueante** = puede perder dinero o datos, dejar de funcionar sin que nadie se entere, o acabar con el proyecto completo. **Alto** = duele en cuanto Gerardo tenga clientes reales. **Medio** = pena antes de vendérselo a un tercero. **Bajo** = higiene y deuda.

---

### BLOQUEANTE

### La política de WhatsApp prohíbe expresamente el giro de este bot

**Qué falta.** Una decisión consciente de Gerardo y de Alan sobre si se acepta el riesgo, y un plan de salida si Meta cierra la cuenta. No falta código: falta una decisión de negocio que nadie ha tomado.

**Por qué importa.** La política de mensajería de WhatsApp Business, **sección 4**, lista entre lo prohibido los préstamos de nómina, los adelantos de sueldo, el **préstamo entre particulares** y la **cobranza de deuda**. Es exactamente el giro que este bot automatiza. La política agrega, textual, que las prohibiciones aplican *"irrespective of the global or local licenses, registrations, or other approvals your business may hold"*: no hay licencia ni registro que las levante.

Busqué la salida y no existe. La sección 5 de la misma política abre excepciones para tres giros (apuestas en línea, medicamentos de venta libre y alcohol) en países específicos; servicios financieros, préstamos y cobranza **no están ahí**. Verificado contra la fuente oficial por cuatro revisores independientes que intentaron refutarlo.

La sanción no es una multa ni una advertencia gradual: es el cierre de la cuenta, y la política se reserva prohibirle a la organización completa el uso futuro de los productos de Meta. **La cuenta técnica está a nombre de Alan**, así que el alcance no se queda en Gerardo.

**Evidencia.** [Política de mensajería de WhatsApp Business, secciones 4, 5 y 7](https://whatsappbusiness.com/policy/) y la [documentación de Meta que repite la prohibición](https://developers.facebook.com/documentation/business-messaging/whatsapp/policy-enforcement-violations/). El desarrollo completo, con las tres salidas posibles, está en `docs/ARRANQUE-GERARDO.md` sección 5.

**Matiz de alcance.** El riesgo **ya está vivo hoy**, con el número de prueba y con Gerardo como único usuario. Migrar al número real no lo estrena: lo hace más visible, porque un número comercial verificado con volumen real es justo lo que se revisa. Que lleve semanas sin pasar nada no es evidencia de que no aplique; es que nadie ha reportado la cuenta.

**Qué hacer.** No hay arreglo técnico. Las tres salidas, en orden de honestidad: (1) aceptar el riesgo a sabiendas de que un cierre puede ser sin aviso y sin recuperación —y entonces el respaldo de la base y la exportación de la cartera dejan de ser higiene y pasan a ser el plan de continuidad—; (2) no migrar a número real y quedarse en la escala de prueba, que limita el daño pero también el producto; (3) evaluar SMS como canal alterno para los avisos de cobranza, donde la restricción no aplica. Lo que **no** es una opción es seguir sin decidir mientras se cargan clientes reales.

**Corrección ya aplicada.** `GUIA.md` respondía *"¿Hay algún riesgo con WhatsApp? No."*. Era falso y ya está corregido en la rama de docs; si ves esa respuesta en algún lado, está viejo.

**Esfuerzo.** Cero de código. Una conversación con Gerardo, que es el paso 1 de `docs/ARRANQUE-GERARDO.md`.

---

### El libro de deudas no tiene respaldo automático

**Qué falta.** Un respaldo diario, automático, **fuera de la VM**, y una restauración probada al menos una vez.

**Por qué importa.** La base es la única fuente de verdad de quién debe cuánto. El escenario realista no es la falla del disco de Google: es un `docker compose down -v`, un borrado de la VM o un dedo suelto. Hoy eso pierde la cartera completa sin recuperación, y nadie se enteraría hasta necesitarla. El único dump existente vive en el mismo disco que pretende proteger.

**Evidencia.** En la VM: `crontab -l` → "no crontab for Emerald"; `sudo crontab -l` → "no crontab for root"; `systemctl list-timers --all` sin ninguna unidad de respaldo (solo `dpkg-db-backup.timer`, de paquetería); `ls -la ~/backups/` → un solo archivo, `loanbot_20260731080724.sql`, 8,638 bytes, sin comprimir, perms 664, del 2026-07-31 08:07 UTC. El cron está **documentado pero nunca instalado**: `docs/DEPLOY.md:129-133`.

Nota sobre un falso positivo de sesiones anteriores: ese dump trae 5 `CREATE TABLE` en vez de 7, pero **no está roto** — se tomó a las 08:07:24 y el contenedor se recreó a las 08:08:39 con la imagen que crea `payment` y `arrangement` al arrancar. Es un retrato fiel del esquema de ese momento.

**Qué hacer.** (1) Instalar el cron que ya está escrito en `docs/DEPLOY.md:132` (`pg_dump` + `gzip`, 03:00, retención 7 días) **agregándole `umask 077` al inicio de la línea**, que la versión documentada no trae — hoy el dump saldría en 664. (2) Agregar copia fuera de la VM: `scp` diario a la laptop de Alan o `gsutil cp` a un bucket con lifecycle de 30 días (requiere ampliar el scope `devstorage` a `read_write` o usar una key de service account). (3) Restaurar una vez sobre una base desechable y verificar con `\dt` que salgan las 7 tablas. (4) Cifrar el dump antes de sacarlo: contiene teléfonos reales de clientes.

**Esfuerzo.** Horas. Es un solo trabajo; no lo partas: un respaldo nunca restaurado no cuenta como respaldo.

**Matiz honesto de tamaño.** Hoy la base tiene 1 préstamo real activo y 1 cancelado; el resto es demo marcada. Perder el disco hoy duele poco. Esto es bloqueante por lo que protege mañana, y porque el costo de instalarlo es de horas mientras el costo de no tenerlo el día equivocado es la cartera entera.

---

### ALTO

### El app está ciego a sus propios fallos de entrega

**Qué falta.** Leer los `statuses` que Meta manda al webhook (`sent`/`delivered`/`read`/`failed` con su JSON de error) y guardar el `wamid` de cada envío para poder correlacionarlo.

**Por qué importa.** Es la causa raíz de que el tablero diga verde sin ninguna evidencia de entrega. Un mensaje de texto libre fuera de la ventana de 24 h devuelve **HTTP 200 con id** y falla después, por webhook, con 131047. El app nunca ve ese fallo: la fila de `reminderlog` queda escrita como enviada, el candado de idempotencia impide el reintento, y el recordatorio se pierde para siempre. Lo mismo con 131030 (fuera de la lista de prueba) y 131026 (no entregable). Por esto el diagnóstico de producción exige `tcpdump` en loopback: el único código que sí parsea los statuses es el capturador, que corre **fuera** del app.

**Evidencia.** `parse_meta_inbound` (webhook.py:124-162) solo consume `value.get("contacts")` y `value.get("messages")`; `grep 'statuses' app/src` = **0 resultados**. Las únicas apariciones en el repo son `app/tests/test_meta_webhook.py:77` (que codifica el descarte como comportamiento deseado, junto con `test_parse_meta_status_callback_yields_nothing:136` y `test_meta_status_callback_acked_without_dispatch:226`) y `scripts/vm_ops.py:378`. `run_reminders` solo revierte la fila con `crud.delete_reminder` cuando `send_outgoing` devuelve `False` de forma **síncrona** (reminders.py:168-173, con el borrado en :172).

**Caso real de hoy.** A las 15:00:00 UTC la plantilla falló con 132001, `wa.py` cayó a texto libre, el POST dio 200 y quedó `sent=1 failed=0` con `reminderlog` id=1 escrito. Ojo con la lectura: **no está probado que el mensaje no llegara** — el destinatario era Gerardo y su ventana pudo estar abierta. Que no se pueda saber *es* el hallazgo.

**Qué hacer.** (1) Agregar `parse_meta_statuses(payload)` que extraiga `(message_id, status, errors[])` y loguee a nivel ERROR cada `status='failed'` con código y título. (2) Migración aditiva a `reminderlog`: columnas `provider_message_id` y `delivery_status`. (3) Persistir el id que devuelve Graph al enviar. (4) Ante un `failed` asíncrono, borrar/reabrir la fila para que la siguiente corrida reintente.

**Esfuerzo.** Días. Absorbe los hallazgos "el recordatorio se marca enviado sin entrega" y la mitad de "la bitácora de recordatorios miente".

---

### Las 4 plantillas siguen sin existir en es_MX

**Qué falta.** Plantillas de utilidad aprobadas. Sin ellas, todo recordatorio depende de que el cliente haya escrito en las últimas 24 h.

**Por qué importa.** Hoy el motor de recordatorios —o sea, el producto— **solo funciona con quien ya venía conversando**. Para Gerardo y Alan parece que funciona porque su ventana suele estar abierta; para un deudor real que no escribió, el texto libre no llega (131047) y encima se contabiliza como enviado.

**Evidencia.** `python scripts/meta_templates.py list` devuelve hoy `actualizacion_cuenta`, `recordatorio_vencido`, `recordatorio_hoy` y `recordatorio_previo`, las cuatro es_MX UTILITY en **PENDING**. Log de producción del 2026-07-31 15:00:00 UTC: `(#132001) ... template name (recordatorio_hoy) does not exist in es_MX`. Nombres configurados en `config.py:55-60`; el fallback a texto libre está en `wa.py:49-57`.

**Qué hacer.** Revisar el estado con `meta_templates.py list`; si siguen PENDING o quedaron en otro idioma, recrearlas en es_MX y esperar. Mientras tanto, asumir por escrito que los recordatorios solo llegan a números con ventana abierta. **La aprobación depende de Meta y el número actual es de prueba: puede no llegar nunca sin migrar a número real** (ver "Decisiones que solo puede tomar Alan").

**Esfuerzo.** Horas de trabajo propio, días o semanas de espera ajena.

---

### Cualquier excepción en el motor sale como HTTP 500 y Meta reentrega

**Qué falta.** Un `try/except` por mensaje en el bucle del webhook.

**Por qué importa.** No hace falta un estado corrupto para tumbar el endpoint: **`str.isdigit()` es `True` para superíndices (`²`, `³`) pero `int()` los rechaza con `ValueError`**, y el código encadena ambos en cuatro lugares. Cualquiera puede provocar un 500 con un carácter. Meta reintenta los 500 (y desactiva la suscripción si persisten), no hay deduplicación por `message.id`, y si el primer mensaje de un lote truena, los demás nunca se procesan y el lote entero se reintenta contra estado que `crud` ya commiteó.

**Evidencia.** El bloque que ejecuta `handle_message` y los envíos (webhook.py:246-262) no tiene `try/except`; solo lo tiene el parseo de JSON (:199-203). Patrón `isdigit()+int()` en commands.py:146-148 (`_parse_installments`, el paso "cuántos pagos" del alta), commands.py:447 y :453 (`aprobar p²`), commands.py:867-872 (elegir préstamo en modo cliente) y crud.py:134-135 (referencia `#²`). Reproducido con `TestClient` contra el app real, firma HMAC válida: el texto `²` en el paso de cuotas → **500**; `aprobar p²` → **500**. Con dos mensajes en el mismo payload, el segundo nunca se procesó.

**Qué hacer.** Envolver el bucle de webhook.py:246-262 en `try/except` por mensaje: loguear la excepción con el remitente, limpiar el `ConvState` de ese teléfono, responder `M.UNKNOWN` y **devolver siempre 200**. De paso, reemplazar el patrón `isdigit()+int()` por `try/except ValueError` en los cuatro lugares.

**Esfuerzo.** Horas.

---

### El prestamista no puede registrar un abono

**Qué falta.** Un comando admin `abono <ref> <monto>`.

**Por qué importa.** En el negocio real Gerardo cobra en efectivo y en persona. Ese abono no tiene forma de entrar al sistema: el saldo, la cuota siguiente y el estado se derivan de `approved_paid_total`, así que el deudor sigue recibiendo recordatorios por el monto completo y `flip_overdue` lo marca vencido por una deuda ya cubierta. La única vía de entrada de un pago parcial es que el cliente lo reporte por WhatsApp.

**Evidencia.** `crud.create_payment` tiene **un solo llamador** en `app/src`: commands.py:897, dentro del flujo del **cliente** (los otros están en `app/tests` y `scripts/seed_payload.py:150,166,180`). El menú admin (`_start`, commands.py:296-323) solo expone `menu`, `nuevo`, `lista`, `pagado`, `cancelar`, `recordar`, `tabla`, `interes`, `pendientes`, `aprobar`, `rechazar`, `probar`. Ejecutado contra el motor: `abono`, `pago` y `registrar pago` devuelven `M.UNKNOWN`. Las consecuencias cuelgan de `reminders.py:86` y `crud.py:327-350`.

**Qué hacer.** Comando admin `abono <ref> <monto>` que llame a `crud.create_payment(..., reported_by=<admin>)` y lo apruebe de inmediato (el admin es la autoridad, no necesita aprobación). Reusar `_begin_select` para resolver la referencia y la lógica de recálculo de `_decide_payment` (commands.py:459-498), que ya maneja el des-vencimiento y el auto-PAID.

**Esfuerzo.** Horas.

**Matiz.** No es bloqueante: la falla es ruidosa e inmediata (`M.UNKNOWN` en el momento), el dinero está en el bolsillo de Gerardo y él lo sabe, y hay rodeos parciales reales — `pagado` liquida el préstamo completo (commands.py:711-714), `interes` baja el total y auto-liquida si el saldo llega a cero (commands.py:740-743), y `cancelar`+`nuevo` permite reemitir por el remanente. Lo que duele es que el libro queda desactualizado y el cliente recibe cobros equivocados.

---

### Un cliente con dos préstamos ve el saldo de uno solo

**Qué falta.** Que el menú por defecto del cliente sume todos sus préstamos abiertos.

**Por qué importa.** El bot le dice al deudor que debe menos de lo que debe. Un segundo préstamo al mismo cliente es rutina en este negocio.

**Evidencia.** En `_client_engine` (commands.py:787-792), cuando el mensaje no coincide con ninguna intención se arma el menú con `loans[0]` (el de vencimiento más próximo, porque `crud.loans_for_customer` ordena por `due_date`) y se etiqueta como "Tu saldo". Reproducido con el motor real: Ana con préstamo #1 de $1,000 y #2 de $2,000 escribe "hola" y recibe *"Hola Ana 👋 Tu saldo es \*$1,000 MXN\*..."*. Los comandos explícitos sí desambiguan bien vía `_client_dispatch` (`saldo` con dos préstamos abre el paso `pick` y `pick 2` responde correcto). Hueco de pruebas: `grep 'client_pick_loan' app/tests` = 0 resultados, y ninguna prueba da de alta dos préstamos al mismo cliente.

**Qué hacer.** En el menú por defecto, sumar el balance de todos los préstamos abiertos y mostrar el vencimiento más próximo, o listarlos si son más de uno. Agregar a `test_flows_v2.py` una prueba de cliente con dos préstamos que cubra menú, `pick` válido y `pick` inválido.

**Esfuerzo.** Horas.

**Alcance.** Hoy en producción ningún cliente tiene más de un préstamo (`SELECT customer_id, count(*) ... HAVING count(*)>1` → 0 filas), así que el daño es potencial.

---

### Nadie se entera si el bot deja de responder

**Qué falta.** Un monitor externo con alerta.

**Por qué importa.** Si el contenedor se cae, si Caddy muere y expira el certificado (vence el 2026-10-29) o si el token de Meta se invalida, la primera señal sería un cliente quejándose con Gerardo. Lo que se pierde en silencio, sobre todo, son los recordatorios automáticos.

**Evidencia.** `systemctl is-active google-cloud-ops-agent` → `inactive`; `stackdriver-agent` → `inactive`; `fail2ban` → `inactive`; ningún cron ni timer sondea nada. Y el endpoint ya sirve: `curl https://35-255-9-116.sslip.io/health` → 200 en 0.33 s con `{"db":true,"wa":true}`.

**Qué hacer.** Dar de alta `https://35-255-9-116.sslip.io/health` en un monitor gratuito (UptimeRobot, Better Stack o un Uptime Check de GCP, que cabe en el free tier) cada 5 min con alerta a alan@tantia.tech. Como el JSON trae `db` y `wa`, configurar que la alerta también salte si el cuerpo deja de contener `"wa":true`. **Antes o junto con esto, arreglar `/health` para que no golpee Graph en cada sonda** (ver banda baja): un monitor cada minuto son ~1,440 llamadas diarias a Graph.

**Esfuerzo.** Minutos. Es el hallazgo con mejor relación esfuerzo/beneficio de todo el documento.

---

### MEDIO

### El menú del admin promete lenguaje natural que el parser no entiende

**Qué falta.** Que el menú diga la verdad, o que el parser la cumpla.

**Por qué importa.** El bot promete y luego contesta "No entendí eso". Le pega directo a Gerardo, el usuario principal.

**Evidencia.** `messages_es_mx.py:30` dice, textual: `También entiendo frases como «préstamo nuevo» o «ver clientes».` `_start` (commands.py:292-293) hace `text.split(maxsplit=1)` y compara solo `_norm(parts[0])` contra una lista cerrada (commands.py:296-323). Ejecutado: "préstamo nuevo" → "No entendí eso"; "ver clientes" → "No entendí eso"; "quiero registrar un préstamo" → "No entendí eso"; "nuevo préstamo" sí funciona (el comando va primero).

**Qué hacer.** Quitar esa línea del `MENU`, o buscar la palabra clave en cualquier posición del texto antes de caer en `UNKNOWN` (como ya hace el motor de cliente en commands.py:777-785). Lo segundo es media hora y mejora mucho la experiencia.

**Esfuerzo.** Minutos.

---

### La detección de intención por substring desvía al cliente a flujos que no pidió

**Qué falta.** Manejo de negaciones, extracción del monto del mismo mensaje y un diccionario más amplio.

**Por qué importa.** El cliente informal se confunde y abandona.

**Evidencia.** Las intenciones se resuelven buscando fragmentos (`saldo`/`debo`/`estado`, `tabla`/`tabulador`/`plan`, `arregl`/`acuerd`/`prorrog`/`fecha`, `pagu`/`abon`) en cualquier parte del texto y en orden fijo (commands.py:777-785). Reproducido con el motor real: "cuál es la fecha de mi pago" → abre trámite de prórroga; "no pagué nada todavía" → abre flujo de pago; "ya no quiero el arreglo" → abre prórroga; "pagué 500" → abre el flujo pero **tira el 500** y lo vuelve a preguntar; "ya deposité 1500 al banco" y "estoy en el hospital, no puedo pagar" → menú genérico.

**Qué hacer, en este orden.** (1) Detectar negación (`no `, `todavía no`, `aún no`, `ya no`) y responder el menú. (2) Extraer el número del mismo mensaje: "pagué 500" debe saltar a confirmar $500. (3) Ampliar el diccionario (`deposit`, `transferí`, `mandé`, `ya te pagué`) y mover `fecha` a frases específicas ("cambiar fecha", "otra fecha", "más tiempo").

**Esfuerzo.** Horas.

**Alcance.** Entrar al flujo equivocado **no escribe nada en la base**: el cliente todavía tiene que teclear un monto (o una fecha futura válida) y confirmar con "sí" antes de que se cree el `Payment`/`Arrangement` PENDING, y `salir` aborta en cualquier momento. El daño es confusión, no solicitudes basura en la bandeja de Gerardo.

---

### Una nota de voz o una foto sin texto reciben silencio absoluto

**Qué falta.** Una respuesta a los mensajes sin texto.

**Por qué importa.** En este público, la nota de voz y la foto del comprobante son **la forma natural de reportar un pago**. Hoy el cliente manda el audio, el bot no contesta nada, el reporte no llega al súper admin y no queda ni registro visible.

**Evidencia.** webhook.py:232-244 filtra los mensajes cuyo texto viene vacío y responde `{"ok": true}` sin llamar a `handle_message`; el único rastro es un `logger.debug` y `main.py:27-30` fija `level=logging.INFO`, así que ni siquiera se emite. `_meta_extract_text` solo saca texto y caption; `parse_meta_inbound` no distingue tipo de media.

**Qué hacer.** Contestar con una línea del tipo "por ahora solo leo texto: escríbeme *saldo*, *pagué* o *arreglo*" y, para las imágenes, avisarle al súper admin que llegó un comprobante. Es copy en `messages_es_mx.py` más dos líneas en el webhook.

**Esfuerzo.** Horas.

---

### No hay forma de corregir el nombre de un cliente mal capturado

**Qué falta.** Que `get_or_create_customer` actualice el nombre, y un comando `editar`.

**Por qué importa.** El nombre equivocado aparece en todos los recordatorios, en `lista`, en los parámetros de las plantillas de Meta y en el estado de cuenta del cliente. Y como el `Customer` se reutiliza por teléfono, **ni siquiera `cancelar`+`nuevo` lo arregla**: la única salida es `psql` en producción.

**Evidencia.** `get_or_create_customer` (crud.py:31-42) busca por `phone_e164` y si existe hace `return existing`, descartando el nombre recién tecleado. Reproducido: dar de alta "Ana Uno" y luego "Ana DOS (nuevo nombre)" con el mismo teléfono devuelve `id=1` y `name == 'Ana Uno'`. No hay comando `editar` en `_start`. `crud.update_loan_terms` (crud.py:94) solo se llama desde `_confirm_interes` y `_decide_arrangement`.

**Qué hacer.** Arreglo mínimo (minutos): que `get_or_create_customer` actualice el nombre cuando llegue uno distinto. Arreglo completo (horas): comando admin `editar <ref>` con submenú (nombre / monto / fecha / tasa) apoyado en `update_loan_terms` y un `update_customer_name` nuevo.

**Esfuerzo.** Horas.

**Alcance.** Los términos del préstamo sí tienen rodeo: la tasa se corrige con `interes` (commands.py:395-422) y monto/fecha/cuotas/frecuencia con `cancelar`+`nuevo`. El hueco sin salida es específicamente el nombre.

---

### El atajo `pagado` del admin no le avisa al deudor

**Qué falta.** Un segundo `Outgoing` al cliente cuando el admin liquida el préstamo a mano.

**Por qué importa.** "Ya quedó" es justo el mensaje que más valora un cliente, y contrasta con el resto del diseño.

**Evidencia.** `_confirm_action` (commands.py:699-717) cambia el estado y devuelve un único `_reply(sender, ...)`. Reproducido: `pagado 1` + `si` → destinatarios `['+525512345678']` (solo el admin).

**Qué hacer.** En la rama `pagado`, añadir un `Outgoing` con `_client_update(settings, cust, ...)` y la plantilla `actualizacion_cuenta`, que ya existe. Son ~10 líneas más un texto en `messages_es_mx.py`.

**Esfuerzo.** Horas.

**No hacerlo para `cancelar`.** Ese comando existe para borrar altas equivocadas o duplicadas; avisarle a un deudor que "tu préstamo fue cancelado" —cuando quizá nunca supo que existía— confunde, y cada plantilla se cobra como conversación en Meta. Además, el camino normal **sí notifica**: cuando el cliente reporta el pago y el súper admin lo aprueba, `_decide_payment` manda `M.payment_paid_off_client` como plantilla (commands.py:481-498).

---

### El cliente puede reportar el mismo pago N veces

**Qué falta.** Deduplicación de solicitudes PENDING equivalentes.

**Por qué importa.** Es el único hueco del inventario que mueve dinero en la dirección equivocada: si el súper admin aprueba las tres, el saldo se reduce al triple del pago real.

**Evidencia.** `crud.create_payment` (crud.py:158-168) inserta sin ninguna consulta previa, y el paso `pago_confirm` (commands.py:888-905) crea el `Payment` sin buscar duplicados. `crud.pending_payments` (crud.py:202-212) los lista uno por uno sin marca. Reproducido: mismo cliente repite "pagué" → "500" → "sí" tres veces y `pending_payments` devuelve `[500.0, 500.0, 500.0]` sin advertencia. La idempotencia de `crud.decide_payment` (crud.py:175-188) protege contra aprobar dos veces **la misma** solicitud, no contra tres solicitudes distintas del mismo depósito.

**Qué hacer.** Antes de insertar, buscar un `Payment` PENDING del mismo préstamo con el mismo monto en las últimas 24 h; si existe, responder que el reporte ya está en revisión. Alternativa mínima: marcar los duplicados en el mensaje de `pendientes`.

**Esfuerzo.** Horas.

**Por qué no sube a alto.** Hay un humano aprobando en medio y los tres renglones idénticos son visibles en `pendientes`.

---

### Montos sin techo, y el excedente de un sobrepago desaparece

**Qué falta.** Techo en `_parse_amount`, comparación contra el saldo al confirmar, y recorte del nombre.

**Por qué importa.** Al aprobar $99,999 contra una deuda de $1,000, el préstamo se liquida y **no queda registrado en ningún lado cuánto hay que devolverle al cliente**.

**Evidencia.** `_parse_amount` (commands.py:119-130) solo exige finito y > 0: `1e300` se acepta y `fmt_money` arma un mensaje de 300 dígitos (medido). El paso `name` de `_flow_nuevo` (commands.py:578-583) acepta 600 caracteres sin recortar (medido). Sobrepago medido: préstamo de $1,000, pago de $99,999, al aprobar el bot responde "el préstamo de Beto quedó *liquidado*" y al cliente "🎉 ... tu préstamo está *liquidado*", sin mencionar el excedente; `_loan_balance` (commands.py:795-799) lo tapa con `max(0.0, ...)`.

**Qué hacer.** Techo razonable en `_parse_amount` (p. ej. 10,000,000); en el paso de confirmación del cliente, comparar contra `_loan_balance` y avisar "tu saldo es X, ¿seguro que pagaste Y?"; al aprobar un sobrepago, decirle al admin cuánto sobró; recortar el nombre a 80 caracteres.

**Esfuerzo.** Horas.

**Encuadre.** Ningún monto absurdo entra solo a la base: el súper admin tiene que aprobarlo. El daño del techo faltante es un flujo feo; el daño de dinero está en el excedente invisible.

---

### Se puede aprobar un pago contra un préstamo cancelado o liquidado

**Qué falta.** Verificar `loan.status` antes de decidir.

**Por qué importa.** Le manda al deudor una confirmación de saldo de un préstamo que ya no está vivo y deja un `Payment` APPROVED colgado.

**Evidencia.** `_decide_payment` (commands.py:459+) y `_decide_arrangement` (commands.py:501+) nunca miran `loan.status`. Reproducido: préstamo de $1,000, pago pendiente de $300, `crud.set_loan_status(..., CANCELLED)`, `aprobar p1` → al admin "✅ Aprobaste el pago p1 de Ana. Saldo restante: $700 MXN. Le avisé." y al cliente "✅ Tu pago de $300 MXN quedó confirmado. Tu saldo es *$700 MXN*", con el préstamo en `cancelled`.

**Qué hacer.** Al inicio de ambas funciones, si `loan.status` no está en `{ACTIVE, OVERDUE}`, responderle al admin que el préstamo ya está cerrado y no notificar saldo al cliente. Prueba en `test_flows_v2.py`.

**Esfuerzo.** Horas.

**Ventana real.** Angosta: `crud.loans_for_customer` (crud.py:79-91) y `crud.list_active_loans` (crud.py:118-126) filtran ACTIVE/OVERDUE, así que el cliente no puede reportar contra un préstamo cerrado. Hace falta que el admin lo cierre **entre** el reporte y la decisión. No hay daño contable, porque las consultas de cartera excluyen los cerrados.

---

### El flujo a medias caduca a las 12 h y se descarta sin avisar

**Qué falta.** Contestar algo al descartar un flujo caduco.

**Por qué importa.** El cliente contesta "sí" a una pregunta que el bot ya olvidó, recibe el menú genérico de saldo, y su reporte nunca se registra ni llega al súper admin.

**Evidencia.** `FLOW_TTL = timedelta(hours=12)` en commands.py:67; `handle_message` (commands.py:257-260) hace `clear_state` sin ninguna respuesta; el "sí" posterior no coincide con ninguna palabra clave del parser (commands.py:777-785) y cae en `M.client_menu` (:791). Comprobado offline.

**Qué hacer.** Al descartar un flujo caduco, responder "se me pasó el hilo, ibas a reportar un pago de $X, ¿lo retomamos?". Esa es la mitad barata y sin efectos secundarios.

**Esfuerzo.** Horas.

**No subas el TTL a la ligera.** Alargarlo a 24-48 h aumenta el bug opuesto (un "hola" del día siguiente tragado como monto), que es justo lo que el TTL previene. Y el barrido de `convstate` es cosmético: 0 filas hoy, y la tabla se auto-sana al siguiente mensaje.

---

### Si el contenedor está caído a las 09:00 CST por más de 1 h, ese día no hay recordatorios

**Qué falta.** Puesta al día automática al arrancar, y aviso.

**Por qué importa.** APScheduler descarta la ejecución y nadie se entera.

**Evidencia.** `misfire_grace_time=3600` en scheduler.py:37; el lifespan de `main.py:34-42` solo hace `init_db()` y `scheduler.start()`, sin comparar contra el último `reminderlog.sent_on`. Hoy el app arrancó a las 08:08 UTC y el job corrió a las 15:00 UTC: dentro de ventana por casualidad.

**Qué hacer.** Al arrancar, comparar la fecha de hoy contra el último `reminderlog.sent_on` y disparar la corrida pendiente (el claim-before-send ya la hace idempotente, no reenvía). Alternativa barata: cron del host a las 11:00 CST con `POST /admin/run-reminders` usando el `ADMIN_TOKEN` leído server-side.

**Esfuerzo.** Horas.

**Impacto acotado.** El tipo OVERDUE se reenvía cada `overdue_every_days` (reminders.py:106-109), así que el deudor sigue siendo cobrado al día siguiente. Lo que se pierde de forma irrecuperable es el aviso previo (PRE_DUE solo dispara con `delta == pre_due_days`) o el del mismo día. Y ya existe la puesta al día manual: `POST /admin/run-reminders` (main.py:80-89) y `python scripts/vm_ops.py reminders`.

---

### e2-micro de 955 MB sin swap, y los builds se hacen en la misma VM

**Qué falta.** 2 GB de swapfile.

**Por qué importa.** `vm_ops.py deploy` compila la imagen **en** la VM, y un build de Python con `uv` es justo el pico que tumba un e2-micro sin swap. Si el OOM killer mata a `postgres` a media escritura, el riesgo se combina con la falta de respaldo.

**Evidencia.** `free -m` → Mem 955/562/392, Swap 0 0 0 (lectura de esta sección; otras del mismo día dieron 552 y 577 usados — la RAM se mueve, el swap en 0 no); `swapon --show` vacío; `docker stats` → app 86.69 MiB, postgres 32.82 MiB; `docker system df` → Build Cache 984.4 MB (257.4 MB reclamables).

**Qué hacer.** `fallocate -l 2G /swapfile`, `chmod 600`, `mkswap`, `swapon`, línea en `/etc/fstab`, antes del próximo deploy. De paso, `docker builder prune` libera 257 MB.

**Esfuerzo.** Minutos.

---

### El único provider de producción (MetaClient) no tiene pruebas

**Qué falta.** `app/tests/test_meta_client.py`.

**Por qué importa.** Nada fija la forma del payload de `send_template` (`components`, `language.code`, orden del body), que es donde Meta responde con errores crípticos, ni el contrato 4xx→`False` del que depende `run_reminders` para liberar el claim.

**Evidencia.** `grep 'MetaClient' app/tests` = 0 resultados; `grep 'ConsoleClient' app/tests` = 0. Las 130 pruebas monkeypatchean `EvolutionClient.send_text` (test_webhook.py:107, test_reminders.py:184, test_meta_webhook.py:209 y :229).

**Qué hacer.** `test_meta_client.py` con `httpx.MockTransport`: afirmar el JSON exacto de `send_text`/`send_template`, que un 400 devuelva `False` sin lanzar, y que usar el cliente fuera de `async with` lance el `RuntimeError` de meta_client.py:53-57. Más una prueba de `ConsoleClient` sobre el outbox JSONL.

**Esfuerzo.** Horas.

**No es código a ciegas.** El contrato 4xx→`False` **sí está implementado** (meta_client.py:64-76 atrapa `httpx.HTTPError`, loguea el cuerpo y devuelve `False`), y `MetaClient` se ejercita en cada mensaje y en cada `/health` (`is_connected`, main.py:65-66): un payload roto se manifestaría en minutos. El riesgo es de regresión futura, no un fallo en curso.

---

### El webhook ignora si el envío de la respuesta falló

**Qué falta.** Usar el bool de `send_outgoing` y revertir el estado conversacional.

**Por qué importa.** `handle_message` ya commiteó el avance del flujo, así que el usuario queda esperando una pregunta que nunca llegó y su siguiente mensaje se interpreta contra un paso que no vio.

**Evidencia.** webhook.py:260 `await send_outgoing(client, out)` sin usar el retorno, contra reminders.py:168 `if await send_outgoing(client, out):`.

**Qué hacer.** Capturar el bool y, cuando sea `False` después de un paso que cambió el `ConvState`, revertir al paso anterior (o limpiarlo) para que el usuario no quede desincronizado.

**Esfuerzo.** Horas.

**Precisión.** El fallo **no es invisible**: `MetaClient._post_message` (meta_client.py:66-75) ya loguea a nivel ERROR el destino y el cuerpo del error de Graph, y `wa.py:53-56` loguea el WARNING del fallback. Ambos salen en `docker compose logs app`. La parte del "200 que falla async" pertenece al hallazgo de statuses, no a este.

---

### Un número inalcanzable se reintenta todos los días para siempre

**Qué falta.** Separar "intentado" de "entregado", con contador, backoff y rendición.

**Por qué importa.** El prestamista **nunca se entera** de que ese cliente no es alcanzable: Gerardo cree que lo está recordando. Con un número real, además, castiga la calidad de la línea.

**Evidencia.** Al fallar, reminders.py:170-173 borra la fila de `reminderlog` (el `crud.delete_reminder` está en :172) para liberar el reclamo, pero esa misma tabla alimenta el espaciado de vencidos (`crud.last_reminder_on`, crud.py:277-286, usado en reminders.py:106-109): sin fila, `last` vuelve a ser `None` y el préstamo reentra al plan mañana. Cada intento cuesta dos llamadas a Graph (plantilla y luego texto libre, wa.py:49-57).

**Qué hacer.** Conservar la fila con contador de intentos y estado en vez de borrarla; aplicar backoff, rendirse tras N fallos y exponer una lista de "clientes inalcanzables" para que el operador consiga otro número.

**Esfuerzo.** Días. Va junto con el hallazgo de statuses.

**Encuadre.** No es un bug suelto: es el precio explícito de un diseño documentado (reminders.py:171, "release the claim so the next run retries it"). Falta el freno, no el borrado. (El docstring del módulo, reminders.py:9-11, describe el diseño **anterior** —"writes a ReminderLog row only on success"— y ya no corresponde al código; ver la banda baja.) Y el conteo sí queda en el log (`failed=N`), aunque nadie lo mire — lo cual es el hallazgo de monitoreo.

---

### El tarball `~/loanbot.tgz` de la VM lleva dentro un `.env` real

**Qué falta.** Borrar el artefacto.

**Por qué importa.** Es un artefacto viejo con secretos vivos dentro, en un archivo world-readable.

**Evidencia.** `tar -tvzf ~/loanbot.tgz | grep .env` → `-rw-rw-rw- 0/0 2682 2026-07-30 23:14 ./.env`. Conteo (sin imprimir valores) de `META_ACCESS_TOKEN`/`ADMIN_TOKEN`/`POSTGRES_PASSWORD`/`META_APP_SECRET` con valor no vacío dentro de ese `.env`: 4. El tarball está en 644 en el home.

**Qué hacer.** `rm ~/loanbot.tgz`, `find ~ -name '*.tgz'` para buscar copias, y un paso de limpieza post-deploy en el runbook.

**Esfuerzo.** Minutos.

**Sobre rotar credenciales.** El deploy actual **ya excluye** el `.env` (`scripts/vm_ops.py:61`), así que es basura histórica, no un agujero recurrente. La VM tiene dos cuentas de usuario, ningún respaldo del home saliendo y cero indicio de que alguien lo leyera. Rotar el token de System User, `ADMIN_TOKEN` y `META_APP_SECRET` queda como **opcional**, no como respuesta a incidente (ver "Decisiones que solo puede tomar Alan").

---

### No existe runbook de reconstrucción

**Qué falta.** `docs/RESTAURACION.md`.

**Por qué importa.** `docs/DEPLOY.md` cubre desplegar, verificar y (en papel) respaldar, pero no **recuperar**. Ante la pérdida de la VM, los pasos existen solo en la cabeza de quien la armó.

**Evidencia.** `grep -ri 'restaur' docs/` → 0 resultados. `~/loanbot.tgz` es el paquete de deploy, no un respaldo. La service account de la VM no tiene `compute.read`, así que ni siquiera se pudo confirmar si el disco tiene snapshots (`gcloud compute disks describe` → PERMISSION_DENIED).

**Qué hacer.** (1) Verificar desde la consola de GCP si el disco tiene política de snapshots; si no, crearla (diaria, retención 14 días) — es la red de seguridad más barata. (2) Escribir `docs/RESTAURACION.md`: crear VM, instalar Docker + Caddy, restaurar `.env` desde copia sellada, `docker compose up -d`, `psql < dump`, re-apuntar el webhook en Meta. (3) Opcional: ensayarlo una vez en una VM desechable y anotar el tiempo real.

**Esfuerzo.** Media hora de escritura. El ensayo cronometrado es ceremonia de empresa para un bot de un prestamista; no lo priorices sobre el respaldo mismo.

---

### BAJO

### Código muerto: tabla `Admin`, `crud.get_arrangement`, `db.get_session`

Qué falta: borrarlos o implementarlos. Por qué importa: la tabla `Admin` se crea en cada boot y su docstring dice "DB-backed; env list seeds it", que es **falso en las dos afirmaciones** — induce a error a quien abra `psql` y crea que ahí se administran los permisos. Evidencia: `Admin` como modelo solo aparece en models.py:129 y su docstring models.py:13 (las demás coincidencias son la cabecera `X-Admin-Token`); `_is_admin`/`_is_super_admin` (commands.py:96-110) resuelven todo contra `settings.admin_phones`; la tabla está vacía en producción. `crud.get_arrangement` (crud.py:230) y `db.get_session` (db.py:35): 0 llamadores (webhook.py:247 y main.py:59,88 abren `Session(engine)` a mano). Qué hacer: borrar los dos helpers; para `Admin`, implementar autorización desde base (permitiría dar de alta operadores sin redeploy) o borrar el modelo. Dejarla como está es la peor opción. Esfuerzo: minutos.

### `/admin/run-reminders` compara el token con `!=`

Qué falta: `hmac.compare_digest`. Por qué importa: es una inconsistencia dentro del propio proyecto —webhook.py:167, :181 y :226 sí usan comparación de tiempo constante— en un endpoint expuesto públicamente vía Caddy. Evidencia: `main.py:86` → `if not x_admin_token or x_admin_token != settings.admin_token:`. Qué hacer: cambiar a `hmac.compare_digest(...)` manteniendo el guard de `None`. Esfuerzo: minutos. Riesgo real bajo (medir timing sobre HTTPS por internet no es práctico).

### `/health` hace una llamada a Graph en cada invocación

Qué falta: cachear o separar rutas. Por qué importa: si se conecta el monitor de uptime recomendado arriba, son ~1,440 llamadas diarias a Graph con el token de System User; y hoy cualquiera que alcance `/health` provoca tráfico saliente a Meta sin autenticarse (el Caddyfile es un `reverse_proxy` sin filtro de rutas). Evidencia: main.py:64-69 llama a `client.is_connected()` en la ruta pública; meta_client.py:123-137 hace `GET graph.facebook.com/{version}/{phone_number_id}`. Qué hacer: cachear la sonda 60 s, o `/health` barata (solo base) para el monitor y `/health/full` protegida por `X-Admin-Token`. Esfuerzo: minutos.

### El engine de SQLAlchemy no tiene `pool_pre_ping`

Qué falta: una línea. Por qué importa: cuando `postgres` se reinicia (típicamente durante un deploy) las conexiones del pool quedan muertas y la siguiente consulta lanza `OperationalError`; el caso feo es que esa petición sea la corrida diaria de recordatorios. Evidencia: db.py:19 `create_engine(_settings.database_url, echo=False, connect_args=_connect_args)`; `grep 'pool_pre_ping|pool_recycle|pool_size'` en `app/src` y `docker-compose.yml` = 0. Qué hacer: `create_engine(..., pool_pre_ping=True, pool_recycle=1800)` — sin efecto en SQLite. Esfuerzo: minutos. Matiz: SQLAlchemy invalida el pool al detectar la desconexión, así que en la práctica se pierde **una** petición, no el servicio.

### `menu` y `lista` a mitad del alta se guardan como datos del cliente

Qué falta: escape de navegación en `_flow_nuevo`. Por qué importa: fricción evitable para Gerardo. Evidencia: `_continue_flow` paso `ref` sí lo tiene (commands.py:556-564), `_flow_nuevo` no lo tiene en ningún paso (commands.py:574-696). Reproducido: `nuevo` → `menu` → el bot pregunta el WhatsApp (aceptó "menu" como nombre); luego `lista` → BAD_PHONE. Qué hacer: extraer el escape a un helper y aplicarlo al inicio de `_flow_nuevo`; prueba en `test_commands.py`. Esfuerzo: minutos. No queda atrapado: `salir` aborta desde cualquier paso (commands.py:263-265 para el admin, :281-284 para el cliente) y la pantalla de confirmación muestra el nombre antes de guardar.

### Mensajes que exceden el límite de 4,096 caracteres de WhatsApp

Qué falta: paginar o recortar. Por qué importa: Meta rechaza con 4xx, `MetaClient` loguea y devuelve `False`, y el admin no sabe por qué no le llegó la tabla. Evidencia medida: préstamo de $100,000 al 10 %, semanal — 100 cuotas → 3,912 chars; 110 → 4,292; 120 → 4,430. El umbral se cruza alrededor de **105 cuotas** (el tope de validación está en commands.py:149). `lista` revienta alrededor de 49 préstamos activos con nombres largos (~75 con cortos); `_render_list` (commands.py:326-340) concatena sin tope. Qué hacer: partir cuerpos de más de ~3,800 chars en varios `Outgoing` (la firma ya devuelve `list[Outgoing]`) o recortar la tabla a las próximas N cuotas. Esfuerzo: horas. Es un borde latente: un préstamo semanal a más de dos años está fuera del mapa del préstamo informal.

### 26 `# type: ignore` concentrados en dos módulos

Qué falta: un `TypedDict`/dataclass por flujo para el draft. Por qué importa: legibilidad, no bugs. Evidencia: `grep -c 'type: ignore'` → commands.py 14, crud.py 12, resto 0. En crud.py son ruido de SQLModel (`Loan.status.in_(...)`, `.order_by(...)`, joins); en commands.py son casts del draft (`int(draft["loan_id"])`). Qué hacer: sustituir el `dict[str, object]` por un tipo por flujo con validación explícita. Esfuerzo: días. **Corrección importante**: no enmascaran un `KeyError` vivo — cada clave la escribe el paso que fija el estado (commands.py:387-388, 419-420, 848, 852, 884, 913) y los pasos `confirm` solo se alcanzan desde ahí; `crud.load_draft` (crud.py:379-384) devuelve `{}` solo si el JSON está corrupto.

### El docstring de `reminders.py` describe el diseño que ya se cambió

Qué falta: dos líneas de docstring. Por qué importa: es la primera cosa que lee quien vaya a tocar el motor de recordatorios, y dice lo contrario de lo que hace el código. Evidencia: reminders.py:9-11 afirma que `run_reminders` «writes a ReminderLog row only on success so a failed send retries next run», pero la implementación actual es *claim-before-send*: escribe la fila **antes** de enviar (reminders.py:159) y la borra si el envío falla en el momento (:172). Quien confíe en el docstring va a razonar al revés sobre la idempotencia y sobre por qué un número inalcanzable se reintenta a diario. Qué hacer: reescribir esas líneas para que describan el claim-before-send y la liberación del reclamo. Esfuerzo: minutos.

### Logs de Docker sin rotación

Qué falta: `max-size`/`max-file`. Por qué importa: higiene, y los logs guardan el texto íntegro de los mensajes entrantes con teléfono. Evidencia: `docker inspect -f '{{.HostConfig.LogConfig.Type}} opts={{.HostConfig.LogConfig.Config}}'` → `json-file opts=map[]` en ambos; `/etc/docker/daemon.json` no existe; sin entrada de docker en logrotate; 927,591 bytes en 12 h (~1.85 MB/día) contra 24 GB libres. Qué hacer: fijar `logging` **por servicio en `docker-compose.yml`** (max-size 10m, max-file 3), que viaja en el deploy, en vez de `daemon.json` en la VM. Esfuerzo: minutos. A ese ritmo el disco tarda décadas: no es riesgo de caída.

### `.env` y dump legibles por cualquier usuario de la VM

Qué falta: `chmod`. Evidencia: `/home/Emerald/loanbot/.env perms=664`, `/home/Emerald/backups/loanbot_20260731080724.sql perms=664`, `~/backups` en `drwxrwxr-x`; el dump contiene teléfonos reales. Qué hacer: `chmod 600` al `.env`, `chmod 700` a `~/backups` y 600 a los dumps. Esfuerzo: minutos. Riesgo real hoy acotado (un solo usuario humano, sin login por contraseña). **La parte que sí importa va atada al respaldo**: el dump sale sin cifrar; cuando se instale el cron debe crearlo con `umask 077` y cifrarlo antes de sacarlo de la VM.

### Un respaldo del `.env` vive dentro del repo git de la VM

Qué falta: `.gitignore` con patrón, no ruta exacta. Por qué importa: `.gitignore` línea 2 ignora `.env` (ruta exacta), no `.env*`, así que cualquier `.env.bak.YYYYMMDD` queda descubierto. Evidencia: `~/loanbot/.env.bak.20260731080711` (2,525 bytes) aparece como `?? .env.bak.20260731080711` en `git status --porcelain` de la VM. Qué hacer: cambiar a `.env*` con excepción `!.env.example`, y mover el `.bak` a `~/secrets/` con `chmod 600` o borrarlo. Esfuerzo: minutos. La fuga desde la VM es teórica (ese clon está muerto, el deploy va por tarball, no hay credenciales de push); **el riesgo que importa es el mismo agujero en el repo local de Alan, que sí se commitea**.

### El `.env` de producción no tiene copia sellada fuera de las dos máquinas

Qué falta: copia cifrada en un gestor de contraseñas. Evidencia: existe en la VM (2,720 bytes) y en la laptop (raíz del repo, 3,102 bytes); `scripts/vm_ops.py` lo excluye del paquete a propósito (`EXCLUIR_NOMBRES = {'.env'}`), lo cual es correcto. Qué hacer: guardarlo cifrado en 1Password/Bitwarden o Secret Manager y anotar en el runbook de restauración de dónde sale cada variable. Nunca en git. Esfuerzo: minutos. Prioridad muy por debajo del respaldo de Postgres: el escenario requiere que fallen ambas máquinas a la vez, y todo es reemisible (el token permanente se regenera desde el System User, el verify token y `ADMIN_TOKEN` son cadenas que uno elige, y la contraseña de Postgres solo importa si sobrevive el volumen).

### Reinicio pendiente por parche de glibc

Qué falta: una ventana de reinicio. Evidencia: `/var/run/reboot-required` desde el 31/07 06:43; `/var/run/reboot-required.pkgs` → `libc6`; 3 paquetes actualizables (tzdata, tzdata-legacy, distro-info-data); `unattended-upgrades` enabled. Qué hacer: **primero instalar el respaldo fuera de la VM, después reiniciar** — hoy reiniciar es más arriesgado que el parche pendiente. El stack revive solo (docker/containerd enabled, `restart: unless-stopped`); verificar con `docker compose ps` y `curl /health`. Considerar `Unattended-Upgrade::Automatic-Reboot` con hora fija de madrugada; el downtime de un e2-micro es ~40 s. Esfuerzo: minutos.

### Puerto 22 abierto a internet, sin fail2ban y con ufw inactivo

Qué falta: restringir el firewall y auditar quién tiene acceso a nivel proyecto. Evidencia: `ss -tlnp` → `0.0.0.0:22 sshd`; 538 líneas de failed/invalid en 24 h; `ufw status` → inactive; `fail2ban` → inactive; 2 llaves en `~/.ssh/authorized_keys`; `PasswordAuthentication no`. `gcloud compute firewall-rules list` → *insufficient authentication scopes*. Qué hacer: desde la consola de GCP, restringir la regla del puerto 22 al rango de Alan o pasar a IAP TCP forwarding, y revisar quién tiene `roles/compute.osLogin`. Esfuerzo: horas. **Cambio en producción: requiere confirmación explícita de Alan.** Con contraseñas deshabilitadas, los 538 intentos son ruido de bots, no una vía de entrada; `fail2ban` solo aportaría journal más limpio. El punto legítimo es de auditoría: no se pudo leer la VPC ni las llaves del proyecto, y OS Login puede dar entrada a cualquiera con el IAM adecuado.

### No hay forma de saber qué commit corre en producción

Qué falta: escribir el SHA en el deploy. Evidencia: `git -C ~/loanbot status --porcelain` lista 15 archivos modificados; `HEAD` en `ffa4aff` (merge del PR #1, viejo); no existe `~/loanbot/DEPLOYED_SHA`; `/health` reporta `version 0.1.0` fija. El repo git de la VM quedó decorativo porque el deploy desempaca un tar encima. Qué hacer: que `vm_ops.py deploy` escriba el SHA local en `~/loanbot/DEPLOYED_SHA` y lo exponga en `/health` como campo `commit`; opcionalmente conservar `~/loanbot.prev.tgz`. Esfuerzo: minutos. **El rollback sí existe** y es el camino normal: la laptop tiene el historial completo, y `git checkout <sha>` + `python scripts/vm_ops.py deploy` deja corriendo la versión anterior en un comando. El hueco es de trazabilidad, no de capacidad de revertir.

### El webhook no deduplica por `wamid`

Qué falta: guardar el id del mensaje procesado y responder 200 antes de enviar. Evidencia: `parse_meta_inbound` (webhook.py:124-162) nunca lee `message['id']`; webhook.py:246-262 hace los envíos antes del `return`, con timeout de 20 s por llamada (meta_client.py:29). Qué hacer: responder 200 primero y encolar los envíos (`BackgroundTasks`) — eso es lo de valor; el dedupe por `wamid` pasa a ser **requisito** si algún día se suben los workers de uvicorn a más de uno. Esfuerzo: horas. **No produce préstamos duplicados**: `handle_message` es síncrona y entre `crud.create_loan` y `crud.clear_state` (commands.py:676-686) no hay ningún `await`, así que con un solo worker no hay ventana de intercalado; la reentrega llega con el estado ya limpio y produce "No entendí eso". El efecto real es ruido: respuestas repetidas en pasos que no avanzan estado.

### Un solo worker serializa todo

Qué falta: responder 200 y encolar los envíos. Evidencia: `app/Dockerfile:28` (uvicorn sin `--workers`, o sea 1); webhook.py:189 `async def webhook` llama en :253 al `handle_message` síncrono y en :255-260 hace los envíos antes de responder; timeout 20 s por llamada. Qué hacer: `BackgroundTasks`. Esfuerzo: horas. Con dos deudores reales y un mensaje entrante cada 48 h no tiene efecto observable. **Importante: esa serialización es hoy la única protección contra las carreras del dedupe y del teléfono sin unique.** Orden correcto: 200 + background primero, luego dedupe por `wamid` e índice único, y solo al final más workers.

### `customer.phone_e164` no es único

Qué falta: índice único. Evidencia: en la VM, `CREATE INDEX ix_customer_phone_e164 ON public.customer USING btree (phone_e164)` — sin UNIQUE; models.py:62 `Field(index=True)` sin `unique=True`; `find_customer_by_phone` (crud.py:45-49) devuelve `.first()`. Verificado: **0 duplicados hoy**. Qué hacer: es un candado para antes de vender el producto a un tercero, no ahora. Sería la **primera migración no aditiva** (contra la política de `migrations.py`), así que va a mano, con respaldo previo y después de que exista respaldo automático. Esfuerzo: horas. Ninguna ruta de la app puede crear duplicados hoy: `get_or_create_customer` reutiliza por teléfono y la carrera es imposible con `handle_message` síncrona y un solo worker. El riesgo se limita a inserciones manuales en `psql`.

### Sin política de retención, ni forma de exportar o borrar los datos de un cliente

Qué falta: retención, comandos de exportar/borrar, y media página de "qué se guarda". Evidencia: models.py:59-142 no tiene ningún campo de caducidad ni purga (incluidos `convstate.draft_json` y el texto íntegro de cada recordatorio en `reminderlog.message`); webhook.py:249-252 loguea en **INFO** `'inbound from=%s (%s) fromMe=%s text=%r'`, hacia logs sin rotación; `grep 'privacidad|retención|datos personales'` en README/GUIA/docs → 0 resultados (el único "retención" es la de los respaldos, DEPLOY.md:129). Qué hacer, por orden de valor: (1) bajar a DEBUG el logueo del texto entrante o loguear solo su longitud, y limitar los logs — minutos; (2) media página en `GUIA.md` sobre qué se guarda, dónde y por cuánto, que además es el insumo del **aviso de privacidad**, la única pieza con peso legal real en México para un particular que trata datos personales; (3) los comandos `exportar-cliente`/`borrar-cliente` pueden esperar a que alguien los pida. Esfuerzo: días para el paquete completo, minutos para lo primero.

### `reminderlog` mezcla "reclamado" con "entregado" y guarda el canal equivocado

Qué falta: columnas de estado y canal. Evidencia: reminders.py:159-167 escribe la fila antes de enviar y almacena `p.text` (texto libre) aunque el mensaje salga como plantilla; `scripts/seed_payload.py:88-100` (`_silenciar_hoy`) escribe filas a propósito, sin enviar, para silenciar el escaneo de la demo (en producción son las filas 4 y 5, del 18:54 UTC de hoy). Qué hacer: migración **aditiva** con columna de estado (reclamado / enviado / entregado / fallido) y de canal (plantilla o texto), y que el sembrado escriba "silenciado". Esfuerzo: horas. Alcance más chico de lo que suena: el runner ya revierte la fila con `crud.delete_reminder` ante un fallo síncrono (reminders.py:170-172), así que el único caso en que la base dice "enviado" sin entrega es el fallo asíncrono — y eso se arregla en el hallazgo de statuses. Las filas del sembrado desaparecen con `seed_demo.py limpiar`.

### Borrar un cliente con historial solo se puede a mano

Qué falta: un comando de operación `borrar-cliente <id>`. Evidencia: las cuatro FKs (`loan_customer_id_fkey`, `payment_loan_id_fkey`, `arrangement_loan_id_fkey`, `reminderlog_loan_id_fkey`) tienen `confdeltype='a'` (NO ACTION), sin `ON DELETE`; 0 huérfanos; el único borrador correcto está en `scripts/seed_payload.py:301-346`, con su comentario sobre el flush entre niveles. Qué hacer: extraer esa lógica a un comando genérico que muestre lo que va a borrar y pida confirmación. Esfuerzo: horas. Precisión: Postgres **no** deja el borrado "a medias" — la sentencia que viola la FK falla y, dentro de una transacción, no aplica nada; el borrado parcial solo pasa ejecutando DELETEs sueltos en autocommit y abandonando al primer error. La ausencia de CASCADE es una protección deliberada del libro de deudas, no un defecto.

### 6 de 8 clientes en producción son datos de prueba

Qué falta: un paso de limpieza en el checklist de arranque. Evidencia: `SEED_DEMO` (#8..#12, teléfonos ficticios, con un pago y un convenio PENDING que aparecen en `pendientes`) y `PRUEBA_ADMIN` (#14, Alan como deudor, préstamo ACTIVE que le genera recordatorios reales). `grep 'limpiar|SEED_DEMO|PRUEBA_ADMIN|demo'` sobre `docs/ARRANQUE-GERARDO.md` → 0 resultados. Qué hacer: agregar al checklist "antes de que Gerardo dé de alta a su primer cliente real, correr `limpiar` + `limpiar-yo` y confirmar con `estado`". Esfuerzo: minutos. No es un defecto: los datos están marcados, son reversibles con un comando, y `seed_demo.py:128-138` ya advierte ambos efectos al sembrar.

### Un admin que también es deudor no puede ver su propio saldo sin `probar`

Qué falta: una línea en el menú. Evidencia: `handle_message` evalúa `_is_admin` (commands.py:262) antes de buscar al `Customer` (:278) — es el **diseño documentado** en el docstring del módulo (commands.py:7-14), con `probar` como puerta al motor de cliente y `salir` para volver. Reproducido: número en `ADMIN_PHONES` dado de alta como cliente escribe "saldo" → "No entendí eso"; con `probar` primero sí entra. Dentro de modo cliente, `nuevo` y `lista` devuelven el menú de cliente (commands.py:266-273 intercepta antes que `_start`). Qué hacer: añadir a `M.MENU` "si también eres deudor, escribe *probar*" y, dentro del modo cliente, responder "estás en modo cliente; escribe *salir*" ante un comando de admin. Esfuerzo: minutos. No vale la pena rutear por contenido. **Aplica hoy al súper admin Gerardo**, que es `customer` #1 con préstamo #1 ACTIVE.

### El préstamo #2 de Mónica lleva días CANCELLED

Qué falta: una decisión (ver la sección de Alan) y, si se quiere revivirlo, un comando `reactivar`. Evidencia: `loan` id=2, customer_id=2, principal=1, status=CANCELLED, due_date=2026-08-01, notes vacío. En CANCELLED queda fuera de `lista`, de los recordatorios y del saldo; `crud.find_active_loans_by_ref` (crud.py:129-146) solo busca entre ACTIVE+OVERDUE, y las únicas transiciones a ACTIVE (commands.py:489-491, :514-521) parten de OVERDUE — o sea, revivirlo exige `UPDATE` a mano. Impacto hoy: nulo, es un peso al 0 % que no dispara nada. Lo que sí conviene: `customer` #2 tiene un **teléfono real (+16026860372) sin dueño confirmado**, y si alguien escribe desde ese número el bot lo saluda por su nombre (commands.py:772-773). Esfuerzo: minutos.

### Nota de capacidad y costo (no es un hueco)

La e2-micro sobra: disco al 18 %, RAM ~577/955 MB en el pico medido, base ~8 MB con 8 clientes, HTTPS gratis vía sslip.io + Let's Encrypt + Caddy. Aguanta crecer un orden de magnitud sin tocarla. **El cuello de botella es Meta, no la VM**: el número de prueba (5 destinatarios) y las plantillas pendientes. Corrección al costo que circulaba: **no es 0 USD/mes** — el free tier cubre la instancia y el disco estándar en us-central1, pero la IPv4 externa en uso (35.255.9.116) se factura aparte, del orden de 3 USD/mes. **Sin verificar contra la factura real**: la service account de la VM no tiene scope de billing.

---

## Decisiones que solo puede tomar Alan

Ninguna de estas la puede resolver un agente: requieren su criterio, su dinero o su acceso a consolas donde hay que aceptar términos.

1. **Migrar al número real de WhatsApp.** El número actual es el de prueba gratis de Meta: 5 destinatarios verificados a mano y caducidad de facto. Sin número real, el producto no se le puede dar a Gerardo con clientes de verdad, y la aprobación de plantillas puede no llegar nunca. Runbook ya escrito: `docs/RUNBOOK-NUMERO-REAL.md`. Implica método de pago en Meta y verificación de negocio.
2. **Presupuesto de mensajería.** Cada plantilla de utilidad se cobra como conversación. Antes de agregar notificaciones (como la de `pagado` al cliente), hay que decidir cuánto se está dispuesto a pagar por deudor por mes.
3. **Dónde vive la copia del respaldo fuera de la VM.** Laptop de Alan, bucket de Cloud Storage (implica ampliar scopes o crear una key de service account) o ambas. Es la decisión que desbloquea el único pendiente bloqueante.
4. **Snapshots del disco en GCP.** No se pudo verificar si existen; la service account de la VM no tiene `compute.read`. Alan sí puede verlo desde la consola y activarlos en dos clics.
5. **Restringir el puerto 22.** Limitar la regla de firewall a su rango de IP o pasar a IAP TCP forwarding. Es un cambio en producción con riesgo de auto-bloqueo: no se hace sin él presente.
6. **Rotar o no las credenciales por el tarball viejo.** No hay evidencia de que nadie lo leyera, y rotar el token de System User implica volver a Business Manager. Es su llamada de riesgo, no una emergencia.
7. **Qué hacer con el préstamo #2 de Mónica Flores.** Tres opciones: (a) dejarlo CANCELLED como historia — cero trabajo, cero riesgo; (b) borrarlo si fue una prueba, con el orden de `seed_payload.py:301-346`; (c) revivirlo, que hoy exige `UPDATE` a mano. Independientemente: **confirmar de quién es +16026860372** antes de que ese registro pueda recibir mensajes.
8. **Cuándo se borran los datos de demo.** `SEED_DEMO` y `PRUEBA_ADMIN` deben irse antes de que Gerardo dé de alta a su primer cliente real. Mientras estén, el préstamo #14 le genera recordatorios reales a Alan y el escaneo intenta escribirle a teléfonos ficticios.
9. **Si esto se vende o se queda como herramienta de Gerardo.** Cambia la prioridad de casi todo: el aviso de privacidad, el índice único de teléfono, el comando `editar`, la exportación/borrado de datos y el runbook de restauración solo pesan de verdad si hay un tercero.
10. **La ventana de reinicio de la VM.** Hay un parche de glibc pendiente. El orden recomendado es respaldo primero, reinicio después.

---

## Cómo verificar cualquier cosa de este documento

**Código, en la laptop** (`C:\Users\Emerald\github\personal\whatsapp-loan-bot`):

```powershell
cd app; uv run pytest -q          # 130 passed
cd app; uv run ruff check src tests
cd app; uv run mypy src
```

```powershell
# los greps que sostienen los hallazgos
rg 'statuses' app/src                    # 0 resultados
rg 'MetaClient|ConsoleClient' app/tests  # 0 resultados
rg -c 'type: ignore' app/src/loanbot/*.py
rg 'client_pick_loan' app/tests          # 0 resultados
```

**Conversación, sin tocar Meta:**

```powershell
python scripts/demo_conversation.py      # motor completo con provider console
```

**VM (solo lectura):**

```powershell
ssh -i "$env:USERPROFILE\.ssh\google_compute_engine" Emerald@35.255.9.116
python scripts/vm_ops.py ps
python scripts/vm_ops.py logs
python scripts/vm_ops.py db
```

```bash
# dentro de la VM
free -m; swapon --show                       # sin swap
crontab -l; sudo crontab -l                  # sin respaldos
systemctl list-timers --all | grep -i backup
ls -la ~/backups/
systemctl is-active google-cloud-ops-agent stackdriver-agent fail2ban
docker inspect -f '{{.HostConfig.LogConfig.Type}} opts={{.HostConfig.LogConfig.Config}}' loanbot_app
ls -la /var/run/reboot-required; cat /var/run/reboot-required.pkgs
tar -tvzf ~/loanbot.tgz | grep '\.env'
git -C ~/loanbot status --porcelain
cut -d= -f1 ~/loanbot/.env                   # SOLO nombres. Nunca los valores.
```

**Base de datos (solo `SELECT`):**

```bash
sudo docker compose exec -T postgres psql -U loanbot -d loanbot -c "\dt"
sudo docker compose exec -T postgres psql -U loanbot -d loanbot -c \
  "SELECT id, name, phone_e164, notes FROM customer ORDER BY id;"
sudo docker compose exec -T postgres psql -U loanbot -d loanbot -c \
  "SELECT id, customer_id, principal, status, due_date FROM loan ORDER BY id;"
sudo docker compose exec -T postgres psql -U loanbot -d loanbot -c \
  "SELECT phone_e164, count(*) FROM customer GROUP BY 1 HAVING count(*)>1;"   # 0 filas
sudo docker compose exec -T postgres psql -U loanbot -d loanbot -c \
  "SELECT * FROM reminderlog ORDER BY id;"
```

**Recordatorio fallido de hoy (el 132001 y el fallback):**

```bash
sudo docker compose logs app --since 24h | grep -E '132001|falling back|reminder run'
```

**Estado del servicio y de Meta:**

```powershell
curl https://35-255-9-116.sslip.io/health
python scripts/meta_ops.py token         # debe decir SYSTEM_USER, caduca "nunca"
python scripts/meta_templates.py list    # las 4 es_MX siguen PENDING
python scripts/seed_demo.py estado       # qué datos de demo quedan
```

**Diagnóstico de entrega (lo único que hoy revela los `statuses`):**

```powershell
python scripts/vm_ops.py capturar        # tcpdump en loopback, Caddy -> app
```

> Nunca corras `scripts/meta_ops.py enviar`, `scripts/meta_smoke.py`, `vm_ops.py reminders`, `seed_demo.py sembrar`, `seed_demo.py yo` ni `POST /admin/run-reminders` para "verificar": esos comandos **envían mensajes reales**. (`meta_smoke.py` manda la plantilla `hello_world` al número del admin pese a llamarse "smoke test"; `sembrar` y `yo` dan de alta préstamos, y cada alta dispara el primer contacto como plantilla; `seed_demo.py estado`, `limpiar` y `limpiar-yo` no envían nada. `vm_ops.py db` solo es de lectura si le pasas un `SELECT`.)
