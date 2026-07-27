# Guía de uso — Bot de recordatorios de préstamos

**Para el prestamista. Sin tecnicismos.**

Esta guía te explica cómo usar el bot en el día a día: cómo se conecta la primera vez
(el famoso QR), cómo registrar préstamos, cómo ver quién te debe y qué hace el bot solito.

No tienes que instalar nada ni aprender ninguna app: le escribes al bot por WhatsApp
como si fuera un contacto más.

> ¿Buscas cómo *instalarlo* en el servidor? Esa es otra guía, la técnica: [README.md](README.md).
> Esta de aquí es para **usarlo**.

---

## En 30 segundos

- El bot le manda recordatorios de pago a tus clientes por WhatsApp, **solito**: unos días
  antes, el día del vencimiento, y si se atrasan, cada par de días hasta que pagues.
- Tú lo controlas **escribiéndole por WhatsApp**: para registrar un préstamo, ver la lista,
  marcar pagados, etc.
- Solo **tu número** puede darle órdenes. A cualquier otro le contesta amable y ya.

---

## 1. Las dos "líneas" (esto es importante)

El sistema usa **dos números de WhatsApp distintos**. Tenlo claro y todo lo demás se entiende solo:

1. **La línea del bot** 🤖
   Es el WhatsApp desde el cual **salen los recordatorios** a tus clientes. Vive en un
   teléfono (o un chip) y es la que se conecta una sola vez con el QR. Tus clientes verán
   los recordatorios llegar **desde este número**.

2. **Tu línea de administrador** 👤
   Es **tu WhatsApp de siempre**, desde donde tú le **das órdenes** al bot (registrar,
   listar, marcar pagado…). Le escribes a la línea del bot como a cualquier contacto.

> ⚠️ **Tienen que ser dos números diferentes.** En WhatsApp no puedes escribirte a ti
> mismo, así que el número que manda las órdenes no puede ser el mismo que el del bot.
>
> Lo más cómodo: que el bot tenga **su propia línea** (un chip barato o un teléfono
> viejito que tengas guardado). Así tú lo manejas desde tu WhatsApp normal. Si prefieres
> que el bot use tu número personal, entonces las órdenes tendrías que darlas desde otro
> teléfono. Tú dime cuál se te acomoda y yo lo dejo listo.

---

## 2. La conexión inicial — el QR (se hace UNA sola vez)

Esto es lo que conecta **la línea del bot** al servidor que lo mantiene prendido día y
noche. Es **exactamente** como conectar WhatsApp en una computadora (WhatsApp Web): apuntas
la cámara del celular a un código y listo.

**¿Por qué hay que hacerlo?** Para que el bot pueda mandar mensajes por esa línea aunque el
teléfono esté guardado en un cajón. El bot no vive en el teléfono: vive en el servidor. El
QR solo le da permiso de usar tu WhatsApp para mandar los recordatorios.

### Paso a paso (en el teléfono de la línea del bot)

1. Abre **WhatsApp**.
2. Entra a **Configuración** (en iPhone, abajo a la derecha; en Android, los tres puntitos
   ⋮ arriba a la derecha → *Ajustes*).
3. Toca **Dispositivos vinculados**.
4. Toca **Vincular un dispositivo**.
5. Te va a pedir tu huella, tu cara o tu PIN, para confirmar que eres tú. Ponlo.
6. Apunta la cámara al **código QR** que yo te voy a mostrar en la pantalla. En cuanto lo
   reconozca… **¡listo!** Ya quedó conectado.

### ¿No tienes la cámara a la mano? (opción con código)

Si lo hacemos a distancia y no puedes escanear, en el paso 4 toca **"Vincular con número
de teléfono"**: te va a pedir un **código de 8 caracteres** que yo te paso. Lo escribes y
queda igual.

### Después de conectar

- En tu lista de **Dispositivos vinculados** vas a ver al bot aparecer (algo como
  "Chrome" o un dispositivo de escritorio). Eso confirma que está conectado. ✅
- **No se vuelve a hacer.** Aunque se reinicie el servidor, la conexión se mantiene.
- ❗ **No le des "Cerrar sesión"** a ese dispositivo vinculado: eso desconecta al bot y
  habría que volver a escanear.
- El teléfono de la línea del bot necesita **prenderse de vez en cuando** (cada par de
  semanas) con internet un ratito, porque WhatsApp pide que el teléfono "siga existiendo".
  Pero el bot trabaja en el servidor 24/7, no en el teléfono.

---

## 3. Cómo "hablarle" al bot

Desde **tu WhatsApp de administrador**, abre el chat con la línea del bot y escribe:

```
menú
```

Te responde con todo lo que puede hacer:

```
👋 Bot de préstamos

Elige una opción:
• nuevo — registrar un préstamo
• lista — ver préstamos activos
• pagado — marcar uno como pagado
• recordar — enviar un recordatorio ahora
• cancelar — cancelar un préstamo

En cualquier momento escribe salir para cancelar lo que estés haciendo.
```

Reglas de oro:

- Escribe **salir** cuando quieras **cancelar** lo que estés haciendo y empezar de nuevo.
- Si dejas algo a medias y se te olvida, después de **12 horas** el bot lo descarta solo,
  para no confundir tu siguiente mensaje.
- Si escribes algo que no entiende, te contesta *"No entendí eso. Escribe menú…"*. No pasa
  nada, vuelves a intentar.

---

## 4. Registrar un préstamo — `nuevo`

El bot te va preguntando **paso a paso**. Un ejemplo de cómo se ve la plática:

```
Tú:   nuevo
Bot:  ¿Cómo se llama el cliente?
Tú:   Juan Pérez
Bot:  ¿Cuál es su número de WhatsApp? (con lada, ej. 55 1234 5678)
Tú:   55 1234 5678
Bot:  ¿De cuánto es el préstamo? (en pesos, ej. 500)
Tú:   1500
Bot:  ¿Cuál es la fecha de vencimiento? (DD/MM/AAAA)
Tú:   30/06/2026
Bot:  Confirma el préstamo:

      👤 Juan Pérez
      📱 +525512345678
      💵 $1,500 MXN
      📅 vence 30/06/2026

      Responde sí o no.
Tú:   sí
Bot:  ✅ Préstamo registrado. Le recordaré 3 días antes y el día del vencimiento.
```

Lo que el bot revisa por ti (si algo está mal, te lo vuelve a pedir, no se rompe):

- **Teléfono**: tiene que traer lada (los 10 dígitos, ej. `55 1234 5678`). Puedes
  escribirlo con espacios o sin ellos.
- **Monto**: un número **mayor a cero**. Puede llevar centavos (`1500.50`).
- **Fecha**: en formato **DD/MM/AAAA** y que sea **a futuro** (no una fecha que ya pasó).

> Si te equivocas en cualquier paso, escribe **salir** y empiezas de nuevo con `nuevo`.

---

## 5. Ver tus préstamos — `lista`

```
Tú:   lista
Bot:  Préstamos activos:

      #1  Juan Pérez · $1,500 MXN · vence 30/06/2026
      #2  María López · $800 MXN · vence 12/06/2026  ⚠️ VENCIDO
```

- El **#número** (ej. `#1`) es el identificador de cada préstamo: lo puedes usar para
  marcar pagado o cancelar más rápido.
- **⚠️ VENCIDO** significa que esa fecha ya pasó y el cliente sigue debiendo.
- Aquí solo aparecen los préstamos **activos y vencidos**. Los que ya marcaste como pagados
  o cancelados desaparecen de la lista.

---

## 6. Marcar como pagado — `pagado`

Cuando un cliente te pague, díselo al bot para que **deje de molestarlo**.

```
Tú:   pagado
Bot:  ¿Cuál préstamo quedó pagado? Escribe el número o el nombre (ej. 3 o Juan).
Tú:   Juan
Bot:  ¿Confirmas que Juan Pérez pagó $1,500 MXN (vencía 30/06/2026)?

      Responde sí o no.
Tú:   sí
Bot:  ✅ Marqué el préstamo de Juan Pérez como pagado.
```

- Puedes buscar por **número** (`pagado 1`) o por **nombre** (`pagado Juan`). Incluso puedes
  escribirlo todo junto en un solo mensaje.
- Si hay **varios** clientes que coinciden con el nombre, el bot te muestra la lista y te
  pide el **número exacto**.

---

## 7. Mandar un recordatorio ahora mismo — `recordar`

Por si quieres "darle un empujoncito" a alguien fuera del horario automático.

```
Tú:   recordar
Bot:  ¿A quién le envío un recordatorio? Escribe el número o el nombre.
Tú:   Juan
Bot:  📤 Recordatorio enviado a Juan Pérez.
```

El cliente recibe **en ese momento** el recordatorio que le toque según su situación
(por vencer, hoy, o vencido).

---

## 8. Cancelar un préstamo — `cancelar`

Úsalo cuando un préstamo **se anula** (no que se pagó, sino que ya no aplica).

```
Tú:   cancelar
Bot:  ¿Cuál préstamo quieres cancelar? Escribe el número o el nombre.
Tú:   2
Bot:  ¿Seguro que quieres cancelar el préstamo de María López ($800 MXN, vence 12/06/2026)?

      Responde sí o no.
Tú:   sí
Bot:  🗑️ Cancelé el préstamo de María López.
```

**¿Cuál es la diferencia con `pagado`?**

- **pagado** = el cliente cumplió, te pagó. ✅
- **cancelar** = el préstamo se anula / ya no va. 🗑️

En los dos casos el bot **deja de mandar recordatorios** de ese préstamo.

---

## 9. Los recordatorios automáticos (lo que el bot hace solo)

Sin que tú hagas nada, el bot revisa todos los días a las **9:00 de la mañana** (hora de
México) y manda recordatorios:

| Cuándo | Qué pasa |
|---|---|
| **3 días antes** del vencimiento | Recordatorio "por vencer" |
| **El día** del vencimiento | Recordatorio "vence hoy" |
| **Vencido** | Le recuerda **cada 2 días** hasta que marques pagado o cancelado |

**Nunca duplica.** Aunque el sistema se reinicie, a un cliente no le llega el mismo
recordatorio dos veces el mismo día.

Así se ven los mensajes que **recibe tu cliente** (desde la línea del bot):

```
Por vencer:
Hola Juan Pérez 👋 Te recuerdo que tu pago de $1,500 MXN vence en 3 días (30/06/2026). ¡Gracias!

El día:
Hola Juan Pérez 👋 Te recuerdo que tu pago de $1,500 MXN vence hoy (30/06/2026). ¡Gracias!

Vencido:
Hola Juan Pérez 👋 Tu pago de $1,500 MXN venció el 30/06/2026 y sigue pendiente. Por favor ponte al corriente. ¡Gracias!
```

> ¿Quieres otra hora, otros días, u otro tono en los mensajes? Se puede ajustar. Dime cómo
> lo quieres y yo lo cambio.

---

## 10. Preguntas frecuentes

**¿Mis clientes se dan cuenta de que es un bot?**
Reciben el mensaje desde **tu número** (la línea del bot), redactado normal y amable. Se ve
como un mensaje cualquiera tuyo.

**¿Puedo registrar abonos o pagos parciales?**
Por ahora el bot maneja el préstamo completo: lo marcas como **pagado** cuando se salda. Si
necesitas llevar abonos parciales, dímelo y lo agregamos más adelante.

**¿Puedo cambiar la hora de envío, los días de aviso o los textos?**
Sí, todo eso se configura. Tú me dices y lo ajusto.

**¿Cuánto cuesta tenerlo prendido?**
La única renta es la del servidorcito donde vive el bot: alrededor de **€4–5 al mes**
(unos $90–100 pesos). Nada de licencias ni mensualidades extra.

**¿Es seguro? ¿Cualquiera puede darle órdenes?**
No. **Solo el número que registramos como administrador** (el tuyo) puede operar el bot. Si
otra persona le escribe, recibe una respuesta cortés y nada más.

**¿Hay algún riesgo con WhatsApp?**
El bot usa una conexión **no oficial** de WhatsApp (la misma tecnología de muchas
herramientas parecidas). Existe un riesgo de que WhatsApp limite la cuenta si detecta
"spam". Con tus ~25 clientes y mensajes espaciados, el riesgo práctico es **bajo**, pero por
si las dudas conviene usar una línea que no te duela perder. Si algún día crece mucho, se
puede migrar al servicio **oficial** de WhatsApp sin rehacer todo.

---

## 11. Si algo falla

| Síntoma | Qué hacer |
|---|---|
| El bot **no responde** a tus mensajes | Revisa que el teléfono de la línea del bot tenga internet. Si sigue sin contestar, avísame. |
| **Dejó de mandar** recordatorios | Lo más probable es que se haya cerrado la sesión de WhatsApp. Me avisas y lo reconecto (volvemos a escanear el QR — 1 minuto). |
| Te equivocaste escribiendo algo | Escribe **salir** y empiezas de nuevo. |
| El bot dice **"No entendí eso"** | Escribe **menú** para ver las opciones otra vez. |
| Aparece **⚠️ VENCIDO** en alguien que ya te pagó | Se te pasó marcarlo: escribe **pagado** y selecciónalo. |

Para cualquier cosa rara, **toma una captura de pantalla y me la mandas** — con eso lo
reviso rapidísimo.

---

## 12. Mini glosario

- **QR**: el código cuadrado que escaneas con la cámara para conectar la línea del bot
  (igual que WhatsApp Web).
- **Vincular**: conectar la línea del bot al servidor. Se hace una sola vez.
- **Servidor**: la "computadora" siempre prendida donde vive el bot (para que funcione
  aunque tu teléfono esté apagado).
- **Administrador**: tú. El único número autorizado para darle órdenes al bot.
- **Lada**: el código de tu ciudad/país en el teléfono (ej. 55 para CDMX). Va antes de los
  8 dígitos del número.

---

¿Dudas? Mándame un mensaje y lo vemos. Esta guía la puedo actualizar cuando quieras.
