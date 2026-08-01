# Lo que necesito de ti para arrancar con todos tus clientes

Hoy el bot ya funciona, pero manda desde un **número de prueba de Meta** que solo puede escribirle a 5 personas dadas de alta a mano. Para cobrarle a toda tu cartera hace falta migrar a un número real del negocio. Este documento es la lista de lo que depende de ti, lo que hago yo, lo que cuesta y en qué orden va.

---

## 1. Lo que solo tú puedes hacer (Gerardo)

### 1.1 Decidir si aceptas el riesgo de la política de Meta
**Qué es:** la política de WhatsApp Business prohíbe expresamente la cobranza de deuda y el préstamo entre particulares. Está explicado en la sección 5 de este documento.
**Por qué:** es la decisión número uno del proyecto. Todo lo demás cuesta dinero y tiempo; esto no.
**Costo:** $0. **Tiempo:** leer la sección 5 y decidir.
**Importante:** decide esto **antes** de comprar el chip.

### 1.2 Conseguir un chip nuevo dedicado al bot
**Qué es:** una línea telefónica que **no** tenga WhatsApp activo. No puede ser tu línea personal.
**Por qué:** al registrar el número en el sistema de Meta, ese número **deja de funcionar en la app normal de WhatsApp y en WhatsApp Business**. Meta lo dice explícito: los números registrados "no pueden usarse con WhatsApp Messenger". El chip sigue sirviendo para llamadas y SMS; lo único que pierde son las apps de WhatsApp.
**Costo:** ~$150 MXN una sola vez (chip Telcel ~$79, Telcel Express $129, más recarga de activación ~$50; hay opciones más baratas en otros operadores).
**Tiempo:** una vuelta a la tienda.
**Si el chip ya tuvo WhatsApp:** hay que eliminar esa cuenta **antes** del alta, desde la app: Configuración → Cuenta → Eliminar mi cuenta. Es irreversible: borra el historial, te saca de los grupos y elimina el respaldo de Google Drive.
Fuentes: [Meta – business phone numbers](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-phone-numbers/phone-numbers) · [WhatsApp – eliminar cuenta](https://faq.whatsapp.com/2138577903196467)

### 1.3 Estar disponible con el chip en la mano el día del alta
**Qué es:** Meta manda un código de 6 dígitos por SMS o llamada a ese número. Alguien tiene que teclearlo en ese momento.
**Por qué:** el código caduca en pocos minutos. No se puede pedir hoy y usar mañana.
**Costo:** $0. **Tiempo:** ~30 a 45 minutos, contigo y conmigo al mismo tiempo.
**Nota:** el código lo puedo teclear yo si tú me lo dictas en ese instante. Lo que no se puede es agendar el chip para otro día. Si algo falla se puede reintentar, pero Meta tolera máximo 10 intentos de registro por número cada 72 horas.

### 1.4 Guardar el PIN de 6 dígitos
**Qué es:** justo después del código, Meta pide inventar un PIN de verificación en dos pasos.
**Por qué:** es obligatorio para volver a registrar el número si algún día se mueve de servidor o de proveedor.
**Costo:** $0. **Tiempo:** un minuto.
**Ojo:** ese PIN **no se recupera, se restablece**. Meta nunca te lo muestra de vuelta. Guárdalo en un gestor de contraseñas, no en un papel, y compártemelo cuando haga falta re-registrar.

### 1.5 Teclear la tarjeta — ESTO NO SE DELEGA
**Qué es:** el método de pago de la cuenta de WhatsApp Business, en business.facebook.com → Configuración del negocio → Pagos.
**Por qué:** sin método de pago los recordatorios **no salen**. Falla con el error 131042 ("hay un error con tu método de pago"). No es que se agote un tramo gratis: desde el 1 de julio de 2025 Meta cobra por mensaje y ya no existe ninguna franquicia gratuita de plantillas. El primer recordatorio ya se cobra.
**Costo:** solo el consumo mensual (ver sección 4). **Tiempo:** 5 minutos.
**Regla dura:** la tarjeta la tecleas **tú, en tu propia sesión**. Ni yo, ni un asistente, ni soporte de Meta. Yo me detengo en esa pantalla y te la paso. Antes de eso yo te doy el acceso de finanzas en la cuenta de negocio, para que la tarjeta caiga en la cuenta correcta.
Fuentes: [Meta – precios](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing) · [Meta – códigos de error](https://developers.facebook.com/documentation/business-messaging/whatsapp/support/error-codes)

### 1.6 Decidir el nombre visible y la categoría del negocio
**Qué es:** el nombre que verán tus clientes en su WhatsApp cuando les llegue un mensaje. Hoy dice "Test Number".
**Por qué:** es tu marca frente a tus clientes. Debe corresponder al negocio real y Meta puede someterlo a revisión.
**Costo:** $0. **Tiempo:** el que tardes en decidirlo. Piénsalo antes del día del alta.

### 1.7 Decidir quién opera el bot y quién aprueba
**Qué es:** dos listas. Los **operadores** registran préstamos, ven la cartera y mandan recordatorios. Los **aprobadores** son los únicos que pueden aprobar o rechazar los pagos y los arreglos que reportan los clientes.
**Por qué:** hay un default peligroso. Si la lista de aprobadores queda vacía, **cualquier operador puede aprobar pagos**, incluidos los suyos.
**Costo:** $0. **Tiempo:** una decisión.
**Sé honesto contigo:** separar los roles protege las **aprobaciones**, no toda la cartera. Un cobrador que solo sea operador todavía puede marcar un préstamo como pagado (se salda al instante), cancelarlo y cambiarle la tasa. Si quieres que un cobrador no pueda saldar deuda por su cuenta, eso hoy requiere cambio de programa.

### 1.8 Recabar el consentimiento (opt-in) de tus clientes
**Qué es:** una casilla firmada en el pagaré o contrato que diga el nombre de tu negocio y que el cliente acepta recibir avisos de cobranza por WhatsApp.
**Por qué:** Meta solo permite escribirle a alguien que (a) te dio su número y (b) te dio permiso expreso de escribirle.
**Costo:** $0. **Tiempo:** modificar tu formato y recabarlo de los clientes que **ya** tienes, antes de cargarlos al sistema.
Fuente: [Meta – opt-in](https://developers.facebook.com/documentation/business-messaging/whatsapp/getting-opt-in)

### 1.9 Dos decisiones de producto (no bloquean nada)
- **Tasa de interés por defecto:** hoy 10%, interés simple sobre el monto prestado. No es una jaula: en cada préstamo el bot te pregunta la tasa, y después se puede cambiar.
- **Calendario de cobranza:** aviso 3 días antes del vencimiento, vencidos cada 2 días, envío diario a las 9:00 hora del centro. ¿Así cobras tú? Si no, se ajusta.

### 1.10 Verificación del negocio — NO urge
**Qué es:** subir acta constitutiva o constancia de situación fiscal, comprobante de domicilio y presencia pública.
**Por qué:** no hace falta para arrancar. Sirve para subir los límites de envío y dejar firme el nombre visible.
**Cuándo:** después, cuando el volumen lo pida.

---

## 2. Lo que hago yo (Alan)

- Dar de alta el número en la consola de Meta y conectar el bot al número nuevo. El sistema que recibe los mensajes no cambia: no hay que rehacerlo.
- Completar los datos del perfil de negocio que hoy están incompletos (nombre legal, país, sitio web). Esa cuenta está a mi nombre, así que me toca a mí.
- Volver a mandar las 4 plantillas a aprobación y avisarte cuando Meta responda.
- Limpiar los datos de prueba que hoy están en la base antes de cargar tu cartera real.
- Agregar al sistema el registro de cuándo y cómo firmó cada cliente su consentimiento (hoy no hay dónde guardarlo).
- Corregir la guía de uso: le falta un paso y tiene una tabla de costos vieja.
- Operar, monitorear y respaldar el servidor.

---

## 3. Lo que ya está listo

- **El bot corre y está sano.** Servidor con HTTPS y certificado que se renueva solo.
- **Los recordatorios diarios se disparan solos** a las 9:00 hora del centro, todos los días, sin que nadie los prenda. Verificado hoy mismo.
- **No duplica mensajes.** Aunque el servidor se reinicie o el proceso corra dos veces, cada cliente recibe un solo recordatorio por día.
- **La conversación completa funciona en español**, tanto del lado tuyo (registrar, listar, cobrar, aprobar) como del lado del cliente (saldo, tabla, reportar pago, pedir arreglo).
- **Interés y tabulador de pagos** calculados automáticamente.
- **La llave de acceso a Meta es permanente**, no hay que renovarla cada 24 horas.

**Lo que todavía NO está listo, con claridad:**
1. Las 4 plantillas siguen **en revisión (PENDING)** con Meta. Mientras no se aprueben, el recordatorio a un cliente que no te haya escrito en las últimas 24 horas **no llega**, y el sistema lo reporta como enviado. Ya lo vimos en vivo hoy.
2. Seguimos en el número de prueba: máximo 5 destinatarios.

---

## 4. Lo que va a costar

### Costos fijos (mensuales, en dólares)

| Concepto | Costo | Fuente |
|---|---|---|
| Dirección IP del servidor (Google Cloud) | **~$3.65 USD/mes** ($0.005 por hora) | [Google Cloud](https://cloud.google.com/vpc/network-pricing) |
| Servidor (la máquina) | **$0** dentro del nivel gratuito de Google | [Google free tier](https://cloud.google.com/free/docs/free-cloud-features) |
| Certificado HTTPS | **$0** | — |
| Chip del bot | **~$150 MXN**, una sola vez | — |

**Por confirmar:** el disco del servidor puede ser de un tipo que el nivel gratuito no cubre. Si es así, hay que sumar **~$3 USD/mes**. Es una consulta que tengo pendiente; no quiero afirmarlo sin verificarlo.

### Costo variable: los mensajes

Meta cobra **$0.0085 USD (MX$0.1565) por cada recordatorio entregado**. Es la tarifa oficial para México, categoría "utilidad", vigente desde el 1 de julio de 2026. México es su propio mercado, no cae en la tarifa cara del resto de Latinoamérica.
Fuente: [rate card oficial de Meta](https://developers.facebook.com/docs/whatsapp/pricing#rate-cards)

**Todo lo que el cliente conteste, y todo lo que el bot le responda en las 24 horas siguientes, hoy es gratis.**

| Clientes | 3 recordatorios al mes | Costo mensual |
|---|---|---|
| 20 | 60 mensajes | **$0.51 USD** (MX$9.39) |
| 50 | 150 mensajes | **$1.28 USD** (MX$23.48) |
| 100 | 300 mensajes | **$2.55 USD** (MX$46.95) |

Ese cálculo supone préstamos mensuales, al corriente. La realidad de un negocio de cobranza es más movida:

- Préstamo **quincenal** al corriente: ~6 mensajes por cliente al mes.
- Préstamo **semanal con mora normal**: ~13 a 20 mensajes por cliente al mes.
- Además, el bot manda mensaje al dar de alta un préstamo y cada vez que apruebas o rechazas un pago.

**Escenario alto y realista con 100 préstamos:** ~2,100 mensajes al mes ≈ **$17 a $19 USD/mes**. El techo absoluto que puede alcanzar el sistema es ~$27 USD/mes.

### Total esperado

| Escenario | Total mensual |
|---|---|
| 100 clientes, préstamos mensuales al corriente | **~$6.20 USD/mes** |
| 100 clientes, semanales con morosidad | **~$21 a $23 USD/mes** |

Dicho llano: **la mensajería no es un riesgo de tu negocio**. La IP del servidor cuesta más que todos los mensajes juntos.

### Dos advertencias honestas

1. **A partir del 1 de octubre de 2026** (en dos meses) Meta empieza a cobrar también los mensajes de conversación, que hoy son gratis. Las tarifas exactas para México las publica a más tardar el 1 de septiembre. **Por confirmar** cuánto sube; hay que rehacer este cálculo en septiembre.
   Fuente: [Meta – cambios de precio](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/non-template-messages)
2. **No verificado:** si aplica el IVA del 16% sobre estas tarifas. Solo lo vi en fuentes de terceros, no en la documentación de Meta.

---

## 5. Las reglas de Meta que hay que respetar

### La grande: Meta prohíbe la cobranza de deuda

La política de mensajería de WhatsApp Business, sección 4, lista textualmente entre lo prohibido:

> "Payday loans, paycheck advances, peer-to-peer lending, debt collection, and bail bonds."

Y agrega, en frase aparte:

> "These prohibitions apply irrespective of the global or local licenses, registrations, or other approvals your business may hold."

En español: préstamos de nómina, adelantos de sueldo, préstamo entre particulares, **cobranza de deuda** y fianzas. Y aclara que la prohibición aplica **sin importar qué licencias o registros tenga tu negocio**.

Busqué la salida y no existe. La sección 5 de la misma política sí abre excepciones para tres giros (apuestas en línea, medicamentos de venta libre y alcohol) en países específicos. Servicios financieros, préstamos y cobranza **no están ahí**.

**Un matiz que sí importa:** la etiqueta "peer-to-peer lending" es discutible para tu caso — normalmente designa una plataforma que empareja muchos inversionistas con muchos deudores, no a una persona que presta su propio dinero. Esa se podría pelear. La que **no** se puede pelear es "debt collection": lo que hace el bot es recordarle a la gente que te debe que te pague.

**Alcance:** el riesgo ya está vivo hoy, con el número de prueba. Migrar no lo estrena, lo hace más visible. Y la política dice que si cierran una cuenta por violaciones, pueden prohibir el uso futuro de los productos de Meta a la organización completa — hoy la cuenta técnica está a mi nombre, así que también me alcanza a mí.

**Corrección de algo que te dije antes:** la guía del proyecto dice "¿Hay algún riesgo con WhatsApp? No." Eso está mal y ya lo estoy corrigiendo. La respuesta correcta es esta sección.

**Tus opciones:**
1. Aceptar el riesgo a sabiendas de que un cierre puede ser sin aviso y sin recuperación.
2. Pedirle por escrito a un socio autorizado de Meta (los llaman Solution Partners) una lectura formal de tu caso antes de invertir en el número real.
3. Evaluar SMS como canal alterno para los avisos de cobranza.

**Por confirmar:** no encontré ningún caso público de Meta aplicando esta regla a un prestamista chico, ni confirmación de que un socio autorizado pueda conseguir una excepción por escrito. No te lo puedo presentar como hecho.

Fuente: [Política de mensajería de WhatsApp Business, secciones 4, 5 y 7](https://whatsappbusiness.com/policy/) · [Documentación de Meta que repite la prohibición](https://developers.facebook.com/documentation/business-messaging/whatsapp/policy-enforcement-violations/)

### Las otras reglas, más simples

- **Solo puedes escribirle a quien te dio permiso.** De ahí la casilla del punto 1.8.
- **Para iniciar una conversación necesitas una plantilla aprobada.** No hay atajo. Si el cliente no te ha escrito en las últimas 24 horas, solo le llega un mensaje pre-aprobado por Meta. Por eso las 4 plantillas en revisión son bloqueantes.
- **Los recordatorios no pueden sonar a venta.** Nada de "aprovecha", ofertas ni promociones. Solo el dato: cuánto debes, cuándo vence. Si Meta lee un mensaje como promocional, lo recategoriza y cuesta 3.6 veces más.
- **Si tus clientes te bloquean o te reportan, la calidad del número baja** y Meta puede restringirlo. El consentimiento firmado es tu defensa.
- **El número nuevo arranca con un tope de 250 clientes distintos por día** iniciados por el bot. Es el arranque de cualquier número nuevo, no un castigo, y sube con el tiempo. De sobra para tu cartera. *Por confirmar:* si ese tope aplica igual mientras el negocio no esté verificado.

---

## 6. Cómo lo vas a usar el día a día

Todo se escribe como texto normal, desde tu WhatsApp, al chat del bot. Entiende sinónimos ("préstamo nuevo", "ver clientes", "cobrar") y siempre te pide confirmar antes de guardar, pagar o cancelar.

### Tus comandos

| Escribes | Hace |
|---|---|
| `menú` | Te muestra las opciones |
| `nuevo` | Registra un préstamo, paso a paso |
| `lista` | Tu cartera activa y vencida, cada préstamo con su número |
| `tabla 1` | El plan de pagos del préstamo #1 |
| `interes 1 5` | Deja el préstamo #1 al 5% |
| `pagado Juan` o `pagado 1` | Marca saldado (pide confirmar) |
| `recordar Juan` | Manda un recordatorio ahora mismo |
| `cancelar 1` | Anula el préstamo (distinto de pagado) |
| `pendientes` | La cola de pagos y arreglos que reportaron tus clientes |
| `aprobar p1` / `rechazar p1` | Resuelve un pago reportado |
| `aprobar a1` / `rechazar a1` | Resuelve un arreglo propuesto |
| `salir` | Aborta cualquier flujo a medias |

Un flujo abandonado se cancela solo a las 12 horas.

### Ejemplo: registrar un préstamo

```
Tú:  nuevo
Bot: ¿Cómo se llama el cliente?
Tú:  Juan Pérez
Bot: ¿Cuál es su número de WhatsApp?
Tú:  8112345678
Bot: ¿De cuánto es el préstamo?
Tú:  5000
Bot: ¿Con qué tasa de interés? Escribe el número,
     *ok* para usar el 10% de siempre, o *0* para sin interés.
Tú:  ok
Bot: ¿En cuántos pagos?
Tú:  4
Bot: ¿Cada cuándo? (semanal / quincenal / mensual / único)
Tú:  quincenal
Bot: ¿Cuándo es el primer pago?
Tú:  15 de agosto
Bot: Confírmame: Juan Pérez, $5,000 al 10%, 4 pagos
     quincenales desde el 15 de agosto. ¿Lo guardo? (sí / no)
Tú:  sí
```

**Dos cosas que tienes que saber antes de sentarte a capturar tu cartera:**

1. **Al confirmar, el bot le escribe al cliente en ese momento.** No es un paso aparte. Si vas a capturar 25 préstamos de una sentada, salen 25 mensajes de inmediato.
2. **Sí puedes registrar préstamos ya vencidos.** Entran como cartera vencida y el bot los empieza a cobrar de una vez, cada 2 días. Es el camino para migrar tu cartera existente completa, no solo lo nuevo.

### Lo que hace el cliente solo

Le contesta al recordatorio y puede escribir `saldo` (cuánto debe y cuándo es el próximo pago), `tabla` (su plan de pagos), `pagué` (el bot le pregunta el monto) o `arreglo` (propone nueva fecha).

**Regla de oro:** nada de lo que el cliente reporte cambia su saldo ni sus fechas **hasta que tú lo apruebas**. Mientras tanto los recordatorios siguen igual. Cuando apruebas o rechazas, el bot le avisa al cliente automáticamente.

Cualquier número que no seas tú ni un cliente registrado recibe una respuesta cortés y nada más.

---

## 7. Orden sugerido y tiempo estimado

| # | Paso | Quién | Tiempo | Depende de |
|---|---|---|---|---|
| 1 | Leer la sección 5 y decidir si aceptas el riesgo de política | Gerardo | Un rato | Nada |
| 2 | Agregar la casilla de consentimiento a tu contrato y empezar a recabarla | Gerardo | Días, en paralelo | Paso 1 |
| 3 | Completar el perfil de negocio y reenviar las 4 plantillas a revisión | Alan | 1 hora de trabajo | Paso 1 |
| 4 | Comprar el chip nuevo | Gerardo | Una vuelta | Paso 1 |
| 5 | Alta del número (código SMS + PIN + nombre visible) | Los dos juntos | 30-45 min | Pasos 3 y 4 |
| 6 | **Tú tecleas la tarjeta** | Gerardo | 5 min | Paso 5 |
| 7 | Esperar la aprobación de las plantillas | Meta | *Por confirmar* | Paso 3 |
| 8 | Limpiar datos de prueba y conectar el bot al número nuevo | Alan | 1 hora | Pasos 5 y 6 |
| 9 | Capturar tu cartera real | Gerardo | Depende del tamaño | Pasos 2, 7 y 8 |
| 10 | Verificación del negocio con documentos | Gerardo | Semanas, sin prisa | Nada urgente |

**Las dependencias que importan:**

- Sin el paso 1, no gastes en el paso 4.
- **Los recordatorios no funcionan hasta que se cumplan los pasos 6 y 7 juntos.** Plantilla aprobada sin tarjeta: no sale. Tarjeta sin plantilla aprobada: no sale.
- El paso 2 es lento y no depende de nadie más. Empiézalo ya.
- El paso 9 va al final a propósito: cada préstamo que registres le escribe al cliente en el acto, y no quieres que eso pase antes de que las plantillas estén aprobadas.

**Sobre el paso 7:** no te puedo dar un tiempo. Meta no publica un plazo oficial. Fuentes de terceros dicen que la revisión suele ser inmediata si el negocio está verificado y hasta 24 horas si no lo está, pero nuestras plantillas llevan más de eso en revisión sin motivo de rechazo. Lo estoy monitoreando y te aviso en cuanto cambie.
