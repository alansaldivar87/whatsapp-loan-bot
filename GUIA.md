# Guía de uso — Bot de cobranza de préstamos por WhatsApp

**Para el prestamista. Sin tecnicismos.**

Esta guía te explica cómo usar el bot en el día a día: cómo registrar préstamos con
interés y abonos, cómo ver quién te debe, qué hace el bot solito, y qué puede hacer tu
cliente por su cuenta.

No tienes que instalar nada ni aprender ninguna app: le escribes al bot por WhatsApp
como si fuera un contacto más.

> ¿Buscas cómo *instalarlo* en el servidor? Esa es otra guía, la técnica:
> [README.md](README.md). Esta de aquí es para **usarlo**.

---

## En 30 segundos

- El bot le manda recordatorios de pago a tus clientes por WhatsApp, **solito**: unos
  días antes, el día del vencimiento, y si se atrasan, cada par de días hasta que paguen.
- Los recordatorios **llegan aunque el cliente nunca te haya escrito**: van por el canal
  oficial de WhatsApp para empresas, con mensajes aprobados por WhatsApp.
- Cada préstamo lleva su **interés** (10% si no dices otra cosa) y puede pagarse en
  **abonos** semanales, quincenales o mensuales.
- Tus clientes también pueden escribirle al bot: consultar su **saldo**, ver su **tabla
  de pagos**, avisar que **ya pagaron** o pedir un **arreglo de pago** — pero **nada se
  aplica hasta que el dueño lo apruebe**.
- Solo los números autorizados pueden darle órdenes. A cualquier otro le contesta amable
  y ya.

---

## 1. Las dos "líneas" (esto es importante)

El sistema usa **dos números de WhatsApp distintos**. Tenlo claro y todo lo demás se
entiende solo:

1. **La línea del bot** 🤖
   Es el número desde el cual **salen los recordatorios** a tus clientes. Es un chip
   dedicado al bot, registrado una sola vez en el sistema **oficial** de WhatsApp para
   empresas (el mismo canal que usan bancos y tiendas). Tus clientes verán los
   recordatorios llegar **desde este número**.

2. **Tu línea de siempre** 👤
   Tu WhatsApp normal, desde donde tú le **das órdenes** al bot (registrar, listar,
   marcar pagado, aprobar…). Le escribes a la línea del bot como a cualquier contacto.

> ⚠️ **Tienen que ser dos números diferentes.** El número del bot queda registrado en el
> sistema para empresas de WhatsApp y **deja de servir en la app normal** — por eso no
> puede ser tu número personal. Un chip nuevo (~$50 pesos, una sola vez) y asunto
> arreglado. El chip después se guarda en un cajón: el número vive en la nube, no hay
> teléfono que deba estar prendido ni sesión que se pueda "cerrar".

---

## 2. Quién puede hacer qué (los roles)

| Rol | Quién es | Qué puede hacer |
|---|---|---|
| **Dueño (super admin)** | Tú, el dueño del negocio | Todo lo del admin, **y además** aprueba o rechaza los pagos y arreglos que reportan los clientes |
| **Admin (cobrador)** | Tú o la gente de tu confianza | Registrar préstamos, ver la lista, mandar recordatorios, marcar pagados, cancelar |
| **Cliente** | Quien te debe | Ver su saldo y su tabla de pagos, avisar que pagó, pedir un arreglo de pago |
| **Cualquier otro** | Un desconocido | Nada — recibe una respuesta cortés y ya |

La regla de oro: **nada que reporte un cliente se aplica solo**. Si un cliente avisa que
pagó o pide mover su fecha, queda **PENDIENTE** hasta que el dueño diga "aprobar". Si no
hay dueño configurado como super admin, aprueban los admins.

---

## 3. Cómo hablarle al bot

Desde tu WhatsApp, abre el chat con la línea del bot y escribe `menú` (o simplemente
salúdalo: "hola"). Te responde con todo lo que puede hacer.

El bot entiende lenguaje natural razonable: no tienes que memorizar comandos exactos.
"préstamo nuevo", "ver clientes", "cobrar", con o sin acentos — te entiende igual.

Reglas de oro:

- Escribe **salir** cuando quieras cancelar lo que estés haciendo y empezar de nuevo.
- Si dejas algo a medias y se te olvida, después de **12 horas** el bot lo descarta solo.
- Si escribes algo que no entiende, te lo dice y te recuerda el menú. No pasa nada,
  vuelves a intentar.
- Antes de guardar, marcar pagado o cancelar, el bot **siempre te pide confirmar**.

---

## 4. Como dueño / cobrador (admin)

### 4.1 Registrar un préstamo — `nuevo`

El bot te va preguntando **paso a paso**: nombre del cliente, su WhatsApp, el monto, en
cuántos pagos (1 si es pago único) y con qué frecuencia (semanal, quincenal o mensual),
y la fecha de vencimiento del primer pago. Al final te muestra el resumen y confirmas.

```
Tú:   nuevo
Bot:  ¿Cómo se llama el cliente?
Tú:   Juan Pérez
Bot:  ¿Cuál es su número de WhatsApp? (con lada, ej. 55 1234 5678)
Tú:   55 1234 5678
Bot:  ¿De cuánto es el préstamo? (en pesos, ej. 500)
Tú:   1000
Bot:  ¿En cuántos pagos? (escribe 1 si es pago único)
Tú:   4
Bot:  ¿Cada cuándo? (semanal / quincenal / mensual)
Tú:   semanal
Bot:  ¿Cuándo vence el primer pago? (DD/MM/AAAA)
Tú:   07/08/2026
Bot:  Confirma el préstamo:

      👤 Juan Pérez
      📱 +525512345678
      💵 $1,000 MXN + 10% de interés = $1,100 MXN
      📆 4 pagos semanales de $275 MXN
      📅 primer pago 07/08/2026

      Responde sí o no.
Tú:   sí
Bot:  ✅ Préstamo registrado.
```

Detalles que conviene saber:

- **Interés**: cada préstamo arranca con **10% de interés simple** sobre el monto
  prestado. Si con ese cliente acordaste otra tasa, la cambias en un segundo (ver 4.3).
- **Pagos**: si no quieres abonos, di que es **1 pago** y funciona como siempre: todo
  junto en una fecha.
- **Teléfono**: con lada (los 10 dígitos, ej. `55 1234 5678`), con espacios o sin ellos.
- **Monto**: un número mayor a cero. Puede llevar centavos (`1500.50`).
- **¿Fecha que ya pasó? Sí se puede.** Si estás pasando al bot tu cartera de siempre y
  alguien ya está atrasado, registra el préstamo con su fecha real (aunque ya haya
  pasado): entra como **VENCIDO** y el bot empieza a cobrarlo de inmediato con la
  cadencia de vencidos. Perfecto para arrancar con tu cartera vencida actual.

### 4.2 Ver tu cartera — `lista` y `tabla`

```
Tú:   lista
Bot:  Préstamos activos:

      #1  Juan Pérez · $1,100 MXN · 4 pagos semanales · próximo 07/08/2026
      #2  María López · $880 MXN · pago único · venció 12/07/2026  ⚠️ VENCIDO
```

El **#número** es el identificador de cada préstamo: úsalo en cualquier comando para ir
más rápido (`tabla 1`, `pagado 1`…). También puedes usar el nombre.

Para ver el **plan de pagos completo** de un préstamo:

```
Tú:   tabla 1
Bot:  Tabla de pagos — Juan Pérez ($1,000 + 10% = $1,100 MXN):

      No.  Fecha        Cuota      Saldo
      ---  ----------   --------   --------
       1   07/08/2026   $275.00    $825.00
       2   14/08/2026   $275.00    $550.00
       3   21/08/2026   $275.00    $275.00
       4   28/08/2026   $275.00    $0.00
```

### 4.3 Cambiar el interés de un préstamo — `interes`

La tasa es **por préstamo** y **renegociable**. Si con Juan acordaste 5%:

```
Tú:   interes 1 5
Bot:  ✅ Interés del préstamo #1 (Juan Pérez) actualizado a 5%.
      Total a pagar: $1,050 MXN.
```

### 4.4 Marcar como pagado — `pagado`

Cuando un cliente salda su préstamo, díselo al bot para que **deje de cobrarle**.

```
Tú:   pagado Juan
Bot:  ¿Confirmas que Juan Pérez pagó $1,100 MXN?
      Responde sí o no.
Tú:   sí
Bot:  ✅ Marqué el préstamo de Juan Pérez como pagado.
```

Puedes buscar por número (`pagado 1`) o por nombre (`pagado Juan`). Si hay varios
clientes que coinciden, el bot te muestra la lista y te pide el número exacto.

### 4.5 Mandar un recordatorio ahora mismo — `recordar`

Para darle un empujoncito a alguien fuera del horario automático:

```
Tú:   recordar Juan
Bot:  📤 Recordatorio enviado a Juan Pérez.
```

El cliente recibe **en ese momento** el mensaje que le toca según su situación (por
vencer, vence hoy, o vencido). Como va por mensaje aprobado del canal oficial, **le llega
aunque nunca le haya escrito al bot** — ideal justo después de registrar un préstamo,
para que el cliente sepa desde el día uno por dónde le van a cobrar.

### 4.6 Cancelar un préstamo — `cancelar`

Úsalo cuando un préstamo **se anula** (no que se pagó, sino que ya no va):

- **pagado** = el cliente cumplió, te pagó. ✅
- **cancelar** = el préstamo se anula / ya no aplica. 🗑️

En los dos casos el bot deja de mandar recordatorios de ese préstamo. Siempre con
confirmación antes.

### 4.7 Aprobar lo que reportan tus clientes — `pendientes` (dueño)

Cuando un cliente avisa que pagó o pide un arreglo, al dueño le llega un aviso al
momento, y en cualquier momento puede revisar la cola:

```
Tú:   pendientes
Bot:  Solicitudes pendientes:

      💵 Pagos reportados:
      p1  Juan Pérez · dice que pagó $275 MXN · hoy 10:32

      📅 Arreglos propuestos:
      a1  María López · propone pagar el 15/08/2026

Tú:   aprobar p1
Bot:  ✅ Pago de $275 MXN de Juan Pérez aplicado. Saldo restante: $825 MXN.

Tú:   rechazar a1
Bot:  ❌ Arreglo a1 rechazado. Le avisé a María López.
```

- `p1`, `p2`… son **pagos** reportados; `a1`, `a2`… son **arreglos** propuestos.
- Al aprobar o rechazar, **el bot le avisa al cliente** el resultado.
- Mientras algo está pendiente, **no cambia nada**: el saldo y los recordatorios siguen
  igual hasta que tú decidas.

---

## 5. Qué ve tu cliente

### 5.1 Los recordatorios que le llegan

Sin que tú hagas nada, el bot revisa todos los días a las **9:00 de la mañana** (hora del
centro de México) y manda lo que toque:

| Cuándo | Qué le llega |
|---|---|
| **3 días antes** de una cuota | Recordatorio "tu pago vence pronto" |
| **El día** del vencimiento | Recordatorio "tu pago vence hoy" |
| **Vencido** | Recordatorio de atraso **cada 2 días** hasta que se marque pagado |

Los mensajes son cordiales y van aprobados por WhatsApp (así es como pueden llegar
aunque el cliente nunca haya escrito). Se ven así:

```
Por vencer:
Hola Juan Pérez 👋 Te recordamos que tu pago de $275 MXN vence el 07/08/2026.
Si ya pagaste o necesitas un arreglo, responde a este mensaje. ¡Gracias!

Vence hoy:
Hola Juan Pérez 👋 Te recordamos que tu pago de $275 MXN vence *hoy* (07/08/2026).
Si ya pagaste o necesitas un arreglo, responde a este mensaje. ¡Gracias!

Vencido:
Hola Juan Pérez 👋 Tu pago de $275 MXN venció el 07/08/2026 y sigue pendiente.
Responde a este mensaje para ponerte al corriente o hacer un arreglo. ¡Gracias!
```

**Nunca duplica.** Aunque el sistema se reinicie, a un cliente no le llega el mismo
recordatorio dos veces el mismo día.

### 5.2 Lo que tu cliente puede hacer solo

Si el cliente **responde** al recordatorio (o le escribe al bot cuando quiera), entra a
una conversación normal donde puede:

| El cliente escribe | Qué pasa |
|---|---|
| `saldo` | Ve cuánto debe y cuándo es su próximo pago |
| `tabla` | Ve su tabla de pagos completa (fechas, cuotas, saldo) |
| `pagué` | El bot le pregunta cuánto pagó y lo registra como **pendiente de aprobación** |
| `arreglo` | El bot le pide la nueva fecha que propone y la deja **pendiente de aprobación** |

Ejemplo de cómo lo vive el cliente:

```
Juan: pagué
Bot:  ¿De cuánto fue tu pago?
Juan: 275
Bot:  Gracias. Registré tu reporte de pago de $275 MXN.
      Queda pendiente de confirmación; te aviso en cuanto se aplique.
```

Y en cuanto tú (el dueño) escribes `aprobar p1`, el bot le confirma a Juan que su pago
quedó aplicado y le dice su nuevo saldo.

> **Importante**: el cliente **no puede** cambiar nada por su cuenta. Reportar un pago o
> pedir un arreglo solo crea una solicitud; el saldo y las fechas cambian únicamente
> cuando el dueño aprueba.

---

## 6. Preguntas frecuentes

**¿Mis clientes se dan cuenta de que es un bot?**
Reciben mensajes redactados normales y amables desde la línea del negocio, por el canal
oficial de WhatsApp para empresas — como los avisos de un banco o una tienda. Si
responden, el bot los atiende al momento, a cualquier hora.

**¿Puedo registrar abonos o pagos parciales?**
Sí. Al registrar el préstamo eliges en cuántos pagos y cada cuándo (semanal, quincenal o
mensual). Cada cuota tiene su propia fecha y sus propios recordatorios, y los pagos que
reporta el cliente se van descontando del saldo cuando los apruebas.

**¿Puedo cobrar interés?**
Sí: interés simple por préstamo, 10% si no dices otra cosa, y lo cambias por préstamo
con `interes` (por ejemplo, `interes 3 5` deja el préstamo #3 al 5%).

**¿Puedo meter al bot los préstamos que ya tengo, aunque estén atrasados?**
Sí. Registra cada préstamo con su fecha real aunque ya haya pasado: entra como VENCIDO y
el bot lo empieza a cobrar de inmediato. Así arrancas con toda tu cartera, no solo con
los préstamos nuevos.

**¿Y si mi cliente nunca le ha escrito al bot? ¿Le llegan los recordatorios?**
Sí. Van como mensajes aprobados del canal oficial, que WhatsApp entrega aunque no exista
conversación previa. El cliente puede responder y ahí empieza la conversación normal.

**¿Puedo cambiar la hora de envío, los días de aviso o los textos?**
Sí, todo eso se configura. Tú me dices y lo ajusto.

**¿Cuánto cuesta tenerlo prendido?**
Muy poco. El chip del bot (~$50 pesos, una sola vez). Las conversaciones que inician tus
clientes son **gratis** hasta un límite mensual amplio (1,000 al mes); los recordatorios
que inicia el bot cuestan **centavos por mensaje** después de la parte gratuita. Con una
cartera de ~25 clientes, hablamos de unas decenas de pesos al mes. El servidor sale
gratis o ~$130 pesos al mes según el plan — te avisaría antes de cualquier cambio.

**¿Es seguro? ¿Cualquiera puede darle órdenes?**
No. Solo los números registrados como admin pueden operar el bot, y solo el dueño
aprueba pagos y arreglos. Los clientes únicamente ven **su propia** información. Cualquier
otro número recibe una respuesta cortés y nada más.

**¿Hay algún riesgo con WhatsApp?**
Sí, y hay que decirlo claro. El bot usa el canal **oficial** de Meta, así que no corres el
riesgo de las herramientas "hechizas", y tu línea personal no se toca (el bot tiene su
propio número). Pero la política de mensajería de WhatsApp Business, en su sección 4,
prohíbe expresamente la **cobranza de deuda** y el préstamo entre particulares, y aclara
que la prohibición aplica sin importar qué licencias tenga el negocio. Un cierre de cuenta
puede ser sin aviso y sin recuperación.

Es una decisión de negocio, no un detalle técnico. Está explicada a fondo —con la cita
textual, el alcance real y las opciones— en [docs/ARRANQUE-GERARDO.md](docs/ARRANQUE-GERARDO.md),
sección 5. Léela antes de invertir en el número real.

---

## 7. Si algo falla

| Síntoma | Qué hacer |
|---|---|
| El bot **no responde** a tus mensajes | Avísame y lo reviso en el servidor — no hay nada que tengas que hacer de tu lado. |
| **Dejó de mandar** recordatorios | Me avisas y lo reviso. Con el canal oficial no hay sesión que se "caiga"; suele ser cosa de minutos. |
| Te equivocaste escribiendo algo | Escribe **salir** y empiezas de nuevo. |
| El bot dice que no entendió | Escribe **menú** para ver las opciones otra vez. |
| Aparece **⚠️ VENCIDO** en alguien que ya te pagó | Se te pasó marcarlo: escribe **pagado** y selecciónalo. O revisa **pendientes** — quizá el cliente ya lo reportó y solo falta aprobar. |
| Un cliente dice que reportó un pago y "no pasa nada" | Escribe **pendientes**: seguro está esperando tu aprobación. |

Para cualquier cosa rara, **toma una captura de pantalla y me la mandas** — con eso lo
reviso rapidísimo.

---

## 8. Mini glosario

- **Canal oficial (Meta)**: el servicio de WhatsApp para empresas por el que manda
  mensajes el bot — el mismo que usan bancos y tiendas.
- **La línea del bot**: el chip dedicado del bot. Se registra una vez y después vive en
  la nube; el chip se guarda.
- **Admin**: número autorizado para operar el bot (registrar, listar, cobrar…).
- **Super admin (dueño)**: el único que aprueba o rechaza pagos y arreglos reportados.
- **Interés simple**: porcentaje fijo sobre el monto prestado (no se recalcula ni se
  acumula). $1,000 al 10% = se pagan $1,100 en total.
- **Cuota / abono**: cada uno de los pagos en que se divide un préstamo.
- **Arreglo de pago**: nueva fecha que propone un cliente para ponerse al corriente;
  vale solo si el dueño la aprueba.
- **PENDIENTE**: solicitud de un cliente (pago o arreglo) que espera la decisión del
  dueño; mientras tanto, nada cambia.
- **Lada**: el código de tu ciudad en el teléfono (ej. 55 para CDMX). Va antes del
  número.

---

¿Dudas? Mándame un mensaje y lo vemos. Esta guía la puedo actualizar cuando quieras.
