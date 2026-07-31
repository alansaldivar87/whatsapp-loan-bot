# Runbook: del número de prueba al número real del negocio

Hoy el bot manda mensajes desde el **número de prueba** que Meta regala con cada app de
WhatsApp. Sirve para desarrollar y demostrar, pero tiene un tope duro: **solo puede
escribirle a 5 destinatarios verificados a mano**. Para operar con clientes reales hay
que dar de alta un **número real del negocio** (el del dueño). Este runbook son los
pasos exactos.

> **Al terminar**: los límites del número de prueba desaparecen. El bot podrá escribirle
> a **cualquier** número de WhatsApp (con plantillas aprobadas), sin lista de
> verificados. Aplican los límites normales de mensajería de Meta (ver paso 6).

## Requisitos previos (júntalos antes de empezar)

- [ ] **Un número telefónico para el bot que NO tenga WhatsApp personal activo** — o
  cuyo dueño esté dispuesto a desconectarlo. Al registrarlo en el Cloud API, ese número
  **deja de funcionar en la app normal de WhatsApp** (y en WhatsApp Business app). Lo
  recomendado: un chip nuevo dedicado (~$50 MXN). Si el número ya tuvo WhatsApp, hay que
  eliminar la cuenta desde la app (Ajustes → Cuenta → Eliminar cuenta) antes del alta.
- [ ] **Acceso físico al SMS o llamada de ese número** durante el alta: Meta manda un
  código de verificación por SMS o llamada de voz. El chip debe estar en un teléfono que
  pueda recibirlo en ese momento.
- [ ] **Una tarjeta (crédito/débito) para el método de pago de la WABA.** Sin método de
  pago, Meta no entrega plantillas más allá del tramo gratuito.
  > ⚠️ **La tarjeta la teclea el dueño en persona, en su propia sesión. NUNCA un
  > asistente, automatización o persona de soporte.** Quien apoye con la migración debe
  > detenerse en esa pantalla y pedirle al dueño que capture los datos él mismo.
- [ ] Acceso de administrador al **Business Manager** del negocio
  (business.facebook.com) y a la app en **developers.facebook.com**.
- [ ] Acceso SSH al servidor (para actualizar el `.env` al final).

## Paso 1 — Dar de alta el número en la app de Meta

En [developers.facebook.com](https://developers.facebook.com) → tu app → **WhatsApp →
Configuración de la API**:

1. Baja a **"Paso 2: Configuración de producción"** (debajo de la sección del número de
   prueba) y elige **agregar un número de teléfono**.
2. Llena los datos del negocio que verán los clientes (nombre visible, categoría). El
   nombre visible debe corresponder al negocio; Meta puede pedir revisarlo.
3. Captura el número nuevo y elige verificación por **SMS** (o llamada). Teclea el
   código que llega al chip.
4. Define el **PIN de verificación en dos pasos** (6 dígitos) cuando lo pida.
   **Guárdalo**: se necesita si algún día el número se migra o se re-registra.

Al terminar, el número aparece en el selector de números de la página de Configuración
de la API, con su propio **Phone Number ID** (un ID numérico — ese es el dato que
usaremos en el paso 4).

## Paso 2 — Método de pago de la WABA

En [business.facebook.com](https://business.facebook.com) → **Configuración del
negocio → Pagos** (facturación de WhatsApp Business):

1. Agrega el método de pago a la cuenta que factura la WABA.
2. **Este es el momento en que el dueño teclea la tarjeta personalmente** (ver
   requisitos). Zona horaria y moneda de facturación: revisa que correspondan (México /
   MXN o USD, según prefiera contabilidad).

Sin este paso el número queda dado de alta pero los envíos de plantilla fallan en
cuanto se agota el tramo gratuito.

## Paso 3 — Plantillas en la WABA correcta

Las tres plantillas de recordatorio (`recordatorio_previo`, `recordatorio_hoy`,
`recordatorio_vencido`, idioma `es_MX`) viven **en la WABA, no en el número**:

- Si el número real quedó **en la misma WABA** que ya usaba el bot: no hay nada que
  hacer, las plantillas aprobadas siguen valiendo.
- Si se creó una **WABA nueva**: hay que re-crearlas y esperar su aprobación
  (usualmente minutos, hasta 24 h):

```bash
# con el .env ya apuntando a la WABA nueva (META_WABA_ID):
python scripts/meta_templates.py create   # crea las 3 (idempotente)
python scripts/meta_templates.py list     # espera a ver APPROVED en las tres
```

No sigas al paso 5 hasta que las tres digan `APPROVED`: los recordatorios a clientes
que nunca han escrito **solo** salen por plantilla aprobada.

## Paso 4 — Apuntar el servidor al número nuevo

En el servidor (ver [DEPLOY.md](DEPLOY.md)):

```bash
ssh usuario@35.255.9.116
cd ~/loanbot
nano .env
#   META_PHONE_NUMBER_ID=<el Phone Number ID del número real (paso 1)>
#   META_WABA_ID=<solo si cambió la WABA>
#   (el META_ACCESS_TOKEN de System User sigue igual: es de la cuenta, no del número;
#    verifica que el System User tenga acceso a la app/WABA nueva si esta cambió)
docker compose up -d          # relanza la app con el .env nuevo
curl -s localhost:8000/health # espera "wa": true
```

El webhook **no cambia**: está registrado a nivel app, no por número. No hay que tocar
verify token, firma ni la URL.

## Paso 5 — Lista de verificación final

- [ ] `curl -s localhost:8000/health` → `{"status":"ok","db":true,"wa":true,...}`.
- [ ] `python scripts/meta_smoke.py` pasa (token válido contra el número **nuevo**).
- [ ] `python scripts/meta_templates.py list` → las 3 plantillas `APPROVED`.
- [ ] Desde el WhatsApp de un admin: `menú` → responde el menú (y en el celular se ve
      que el chat ahora es con el **número real**, con el nombre del negocio).
- [ ] Registrar un préstamo de prueba a un número que **no** esté en la vieja lista de
      5 verificados y con vencimiento próximo.
- [ ] `recordar` a ese préstamo → la plantilla **llega** al cliente de prueba (esta es
      la prueba de que el tope de 5 destinatarios ya no existe).
- [ ] Responder desde el teléfono del cliente de prueba: `saldo` y `tabla` contestan.
- [ ] Reportar `pagué` desde el cliente → al super admin le llega el aviso →
      `aprobar p1` funciona y el cliente recibe la confirmación.
- [ ] Borrar/cancelar el préstamo de prueba.

## Paso 6 — Verificación del negocio (después, no urge)

**No es requisito para arrancar.** Un número real sin verificación del negocio puede
iniciar hasta **250 conversaciones por día** (el límite sube solo con buen uso). Para
carteras grandes o varios prestamistas conviene completar la **verificación del
negocio** en business.facebook.com → Configuración del negocio → Centro de seguridad
(documentos del negocio: acta/CSF, comprobante de domicilio, sitio o presencia
pública). Con ella los límites suben a 1,000+ conversaciones/día y el nombre visible
queda firme.

## Si algo sale mal

| Síntoma | Causa probable |
|---|---|
| El código SMS nunca llega | El chip no está en un teléfono encendido, o el número tiene WhatsApp activo aún (elimínalo primero desde la app) |
| Alta rechazada: "el número ya está en uso" | El número sigue registrado en WhatsApp/WhatsApp Business app — hay que eliminar esa cuenta primero |
| Envío de plantilla falla tras migrar | Plantillas aún `PENDING` en la WABA nueva (paso 3), o falta el método de pago (paso 2) |
| `wa: false` en `/health` tras cambiar `.env` | `META_PHONE_NUMBER_ID` mal copiado, o el System User no tiene acceso a la app/WABA nueva |
| Meta pide el PIN de dos pasos | Es el PIN del paso 1.4; si se perdió, se recupera/restablece desde la configuración del número en Meta (puede tardar) |
