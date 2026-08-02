# Producto y comercialización — de bot interno a negocio revendible

Fecha: 2026-08-01. Objetivo: empacar el bot, revenderlo a otros prestamistas y montar una
campaña comercial agresiva, con Gerardo como primer caso de éxito (MVP validado en
producción real).

Este documento tiene cuatro partes: **qué se vende** (inventario de features), **qué lo
puede matar** (el riesgo que ordena toda la estrategia), **cómo se arquitecta la reventa**
(fases técnicas) y **cómo se vende** (campaña, precios, canales).

---

## 1. El pitch en 30 segundos

> **El CRM del que presta. Vive en tu WhatsApp.**
>
> Un CRM que lleva tu cartera completa en el WhatsApp que ya usas: das de alta el préstamo
> en un chat, el sistema calcula las cuotas con interés, le avisa a cada cliente de sus
> fechas de pago —antes de vencer, el día que vence y seguimiento si se atrasa— y tus
> clientes consultan su saldo y reportan pagos solos, sin marcarte. Tú solo apruebas con
> un "sí".
>
> Sin app que instalar. Sin computadora. Sin Excel. Todo pasa en el WhatsApp que ya usas.

El comprador no es un banco: es el prestamista informal, la casa de empeño chica, el que
presta en el tianguis, la tanda organizada, el abonero. Gente que hoy lleva las cuentas en
una libreta y pierde préstamos por olvido y desorden.

**El posicionamiento es CRM, no cobranza.** Los avisos de pago automáticos son una feature
del CRM (y se quedan: son el corazón del valor), pero el producto se nombra, se anuncia y
se vende como *CRM de préstamos*. Nunca como "bot de cobranza" — ver la sección 3.

---

## 2. Inventario completo de features (lo que ya existe y funciona hoy)

Verificado sobre producción real: 130 pruebas en verde, servicio con HTTPS válido corriendo
24/7, y un prestamista real (Gerardo) operándolo.

### Para el prestamista (operador)

| Feature | Qué hace |
|---|---|
| **Alta de préstamo guiada** (`nuevo`) | Conversación paso a paso: nombre, teléfono, monto, interés, número de pagos, frecuencia (semanal/quincenal/mensual). Al confirmar, el deudor recibe su primer aviso automáticamente. |
| **Interés simple integrado** | 10% por defecto, ajustable por préstamo con el comando `interes`. El tabulador se recalcula solo. |
| **Tabulador de amortización** (`tabla`) | Cuotas exactas en centavos, la última absorbe el redondeo: nunca hay descuadre de decimales. Se deriva del préstamo, no se captura a mano. |
| **Cartera en un mensaje** (`lista`) | Todos los préstamos vivos con saldo, próximo vencimiento y estado (activo / vencido / pagado). |
| **Recordatorio manual** (`recordar`) | Empujón inmediato a un cliente específico, fuera del ciclo automático. |
| **Liquidación y cancelación** (`pagado`, `cancelar`) | Cerrar un préstamo pagado o borrar un alta equivocada, con confirmación. |
| **Bandeja de aprobación** (`pendientes`, `aprobar`, `rechazar`) | Los pagos y prórrogas que reportan los clientes caen a una bandeja; el dueño aprueba o rechaza con un comando. Nada mueve el saldo sin autorización humana. |
| **Modo espejo** (`probar`) | El operador puede ver el bot exactamente como lo ve un cliente. |
| **Dos niveles de permiso** | Operadores (dan de alta, consultan) y súper admin (además aprueba dinero). |

### Para el cliente del prestamista (deudor)

| Feature | Qué hace |
|---|---|
| **Saldo al instante** (`saldo`) | Cuánto debe, cuánto ha pagado, cuándo vence lo que sigue. Sin llamar a nadie. |
| **Su plan de pagos** (`tabla`) | El tabulador completo de sus cuotas. |
| **Reporte de pago** (`pagué`) | "Pagué 500" → el sistema registra la solicitud y se la manda al dueño para aprobar. El cliente recibe confirmación cuando se aprueba. |
| **Solicitud de prórroga** (`arreglo`) | El cliente propone nueva fecha; el dueño decide. Queda registro de todo. |
| **Lenguaje natural básico** | Entiende variantes ("cuánto debo", "abono", "acuerdo") sin exigir comandos exactos. |

### El motor (lo que trabaja solo, sin que nadie lo toque)

| Feature | Qué hace |
|---|---|
| **Avisos de pago automáticos** | Corren solos a las 9:00 AM: aviso previo (3 días antes), aviso del día, y seguimiento de vencidos cada 2 días. Configurable. |
| **Detección de mora automática** | El préstamo pasa a VENCIDO solo, y el tono de los mensajes cambia. |
| **Idempotencia real** | Candado en base de datos (claim-before-send): jamás llega el mismo recordatorio dos veces el mismo día, ni con caídas y reinicios de por medio. |
| **Plantillas oficiales de Meta** | Mensajes de utilidad aprobables por WhatsApp para alcanzar clientes fuera de la ventana de 24 h, con fallback a texto libre. |

### La plataforma (lo que hace que esto sea un producto y no un script)

| Feature | Qué hace |
|---|---|
| **Multi-proveedor de WhatsApp** | Meta Cloud API (oficial), Evolution API y consola offline, intercambiables por configuración. No hay lock-in de canal. |
| **Todo el copy en un solo archivo** | `messages_es_mx.py`: rebranding o cambio de tono para un cliente nuevo = editar un archivo. Listo para white-label. |
| **Lógica de conversación pura** | El motor no hace I/O: 130 pruebas automatizadas lo cubren sin tocar WhatsApp. Cambios seguros y rápidos. |
| **Despliegue de un comando** | `vm_ops.py deploy` empaqueta, sube y reconstruye. Migraciones automáticas al arrancar. |
| **Seguridad de webhook** | Firma HMAC verificada en tiempo constante; secretos fuera del código. |
| **Datos de demo sembrables** | `seed_demo.py`: una cartera ficticia completa para demos de venta, reversible con un comando. **La demo de ventas ya existe.** |
| **Herramientas de operación** | Scripts de diagnóstico, captura de tráfico, gestión de plantillas, smoke tests. Operar N clientes no es artesanía. |

### Lo que aún NO hace (no lo vendas todavía)

Honestidad de vendedor serio: registro de abonos en efectivo por el admin, confirmación de
entrega de mensajes (hoy "enviado" no garantiza "entregado"), soporte de fotos/notas de voz,
suma de saldos con múltiples préstamos por cliente, exportación/reportes, y multi-tenant
(hoy es una instancia = un prestamista). Todo está inventariado con plan en
`docs/ESTADO-Y-PENDIENTES.md` y la mayoría son horas, no meses.

---

## 3. La verdad que ordena toda la estrategia (léela antes de gastar un peso)

**La política de mensajería de WhatsApp Business, sección 4, prohíbe expresamente el
préstamo entre particulares y la cobranza de deuda** — el giro exacto de este producto — y
aplica sin importar licencias. La sanción es cierre de cuenta sin apelación práctica, con
alcance a toda la organización de Meta del titular. Detalle completo en
`docs/ARRANQUE-GERARDO.md` sección 5.

Para un bot interno esto era un riesgo aceptable-o-no de una persona. **Para un producto
revendido, es el diseño del negocio.** Tres consecuencias directas:

1. **Cada cliente debe operar su PROPIA cuenta de WhatsApp Business (WABA) y su propio
   número.** Nunca centralizar números de N prestamistas bajo la cuenta de Alan: un solo
   reporte tumbaría a todos los clientes a la vez y la organización completa de Alan. Con
   WABA por cliente, el riesgo se aísla: si Meta cierra a uno, los demás siguen.
2. **El contrato de venta debe decirlo.** El cliente firma que conoce el riesgo del canal.
   Esto no es cobardía legal: es lo que diferencia un proveedor serio de uno que le vende
   humo a gente que puede perder su número.
3. **El roadmap necesita un canal compliant: SMS.** La arquitectura ya es multi-proveedor
   (`wa.py` es una factory); agregar un provider de SMS (Twilio/Telnyx) convierte el pitch
   de "bot de WhatsApp" a "CRM de préstamos multicanal", donde WhatsApp es la experiencia
   premium y SMS es el respaldo que no depende de la política de Meta. Eso es una ventaja
   competitiva real contra cualquier imitador que solo sepa WhatsApp.

**De aquí sale la decisión de posicionamiento que atraviesa todo el documento: el producto
es un CRM.** Los avisos automáticos son una feature dentro del CRM, pero ni el nombre, ni
los anuncios, ni el sitio, ni las plantillas de Meta usan las palabras "cobranza",
"cobrar" o "deuda" (esa frase en un anuncio público es pedirle a Meta que te revise). Se
vende "CRM de préstamos con avisos de pago". El feature es el mismo; la etiqueta importa.

---

## 4. Arquitectura de reventa (fases)

### Fase 0 — hoy (ya existe)
Monolito single-tenant probado en producción: FastAPI + Postgres + APScheduler + Docker +
Caddy, un prestamista, una VM de ~$7 USD/mes.

### Fase 1 — "instancia por cliente" (vendible en semanas)
La ruta más corta a cobrar. Cada cliente nuevo = un stack Docker Compose propio:

- **Script `provision.py`**: crea carpeta del tenant, genera `.env` (secretos únicos),
  levanta `app`+`postgres` con prefijo propio, registra subdominio en Caddy
  (`cliente1.tudominio.mx` → su contenedor), apunta el webhook de SU WABA.
- **Aislamiento total**: base de datos separada por cliente (un `down -v` de uno no toca a
  otro), número y WABA del cliente (riesgo de Meta aislado), copy personalizable por
  instancia (white-label desde el día uno gracias a `messages_es_mx.py`).
- **Capacidad**: una VM e2-small aguanta ~5-8 tenants (el app usa 87 MB); escalar es
  agregar VMs, y `vm_ops.py` ya sabe operarlas.
- **Onboarding de un cliente** (checklist ya casi escrito en `docs/RUNBOOK-NUMERO-REAL.md`):
  chip nuevo, WABA propia, verificación, plantillas es_MX, provision, listo.

### Fase 2 — multi-tenant real (cuando haya >10 clientes)
- `tenant_id` en todas las tablas (migración aditiva, respeta la regla del proyecto).
- La tabla `admin` (hoy muerta) revive: operadores por tenant desde base de datos, altas
  sin redeploy.
- Panel web mínimo de onboarding y facturación (Stripe/Conekta), métricas por tenant.
- Un solo stack sirviendo N números: cada webhook de Meta trae el `phone_number_id`, que
  mapea a tenant.

### Fase 3 — foso competitivo
- **Provider SMS** (la jugada compliant de la sección 3).
- Reportes/exportación (Excel de la cartera — los prestamistas viven en papel).
- Fotos de comprobantes (hoy se ignoran; detectarlas y avisar al dueño ya está diseñado).

### Pre-requisitos técnicos para cobrar por esto (del inventario de pendientes)

Estos dejan de ser "higiene" y pasan a ser **requisitos de producto** — no puedes cobrar
mensualidad por un sistema que no sabe si entregó los mensajes ni tiene respaldo:

1. **Respaldos automáticos fuera de la VM + restauración probada** (bloqueante ya
   documentado; con clientes de pago es la diferencia entre incidente y demanda).
2. **Leer los status callbacks de Meta**: "enviado" debe significar "entregado", y los
   fallos deben reintentar. Es LA feature invisible que justifica la mensualidad.
3. **Monitor externo de `/health`** con alerta (minutos de trabajo).
4. **`try/except` por mensaje en el webhook** (un carácter raro no puede tumbar el
   servicio de un cliente de pago).
5. **Comando `abono`** (los prestamistas cobran en efectivo; sin esto el libro miente).
6. **Saldo multi-préstamo** (dos préstamos al mismo cliente es rutina del giro).

---

## 5. La campaña

### Naming (propuestas, decidir con Gerardo)

Regla de oro del naming (sección 3): nada que suene a cobranza. El nombre vende orden,
control y modernidad.

| Nombre | Por qué |
|---|---|
| **Prestamigo** | Amable, cercano, memorable. "El socio que lleva tus cuentas." |
| **CarteraViva** | Serio, B2B, aguanta crecer a casas de empeño y microfinancieras. |
| **PrestaCRM** | Dice exactamente lo que es; gana en búsquedas ("crm para prestamistas"). Menos sexy, más claro. |

### Slogans / ganchos

- **"El CRM del que presta. Vive en tu WhatsApp."**
- "Nunca más se te olvide quién te debe."
- "Tu libreta ahora contesta el WhatsApp."
- "Tus clientes consultan su saldo solos. Tú nada más apruebas con un 'sí'."
- "Alta de préstamo en 60 segundos. Tabulador exacto. Cero Excel."

### Cliente ideal (ICP)

Prestamista informal / abonero / casa de empeño chica / caja de ahorro familiar, en México,
con 10-200 deudores activos, que hoy lleva libreta o Excel y pierde entre 5-15% de la
cartera por olvidos y pena de cobrar. Le duele: perseguir gente, no saber cuánto le deben en
total, y las cuentas de los intereses. Ya vive en WhatsApp todo el día.

### El funnel (WhatsApp-first, coherente con el producto)

1. **Anuncio/post** → "Manda DEMO al 55-XXXX" (un número demo con `seed_demo.py`: el
   prospecto VIVE el producto en 2 minutos, con cartera ficticia. **La demo ya existe, es
   `probar` + datos sembrados.**)
2. **Demo guiada de 15 min** por videollamada: alta de un préstamo real de mentiras,
   el prospecto recibe el recordatorio en SU teléfono.
3. **Onboarding pagado** (setup): chip + WABA + plantillas + carga inicial de su cartera.
4. **Mensualidad**.

### Canales (orden de ataque)

1. **Gerardo como caso de éxito**: video testimonial de 60 s ("llevaba todo en una
   libreta..."), y su red directa — los prestamistas se conocen entre sí. Referidos: 1 mes
   gratis por cliente traído.
2. **Grupos de Facebook** de préstamos, empeños, tandas y "dinero urgente" por ciudad
   (ahí VIVE el ICP). Contenido útil, no spam: "cómo calcular interés simple sin pelearte",
   con el bot como remate.
3. **Facebook/Instagram Ads geolocalizados** (tianguis, centrales de abasto, zonas de
   comercio informal) con el video de Gerardo. Presupuesto de arranque: $3,000-5,000
   MXN/mes.
4. **TikTok orgánico**: sketches de 30 s del dolor ("cuando el compadre te debe desde
   marzo...") con el bot como héroe. Este nicho consume TikTok masivamente.
5. **A pie**: casas de empeño y locales de préstamos de la zona de Gerardo, demo en vivo
   en el celular del dueño. Cierre en el momento con setup pagado.

### Precios (propuesta inicial, validar con los primeros 5)

| Plan | Precio | Incluye |
|---|---|---|
| **Setup** (una vez) | $1,499 MXN | Alta de WABA y número, plantillas aprobadas, carga de su cartera actual, capacitación de 1 h |
| **Solo** | $399 MXN/mes | 1 operador, hasta 60 deudores activos, recordatorios ilimitados |
| **Negocio** | $799 MXN/mes | 3 operadores, hasta 250 deudores, soporte prioritario |

Costo marginal real por tenant: ~$1-2 USD de VM compartida + ~$0.17 MXN por recordatorio
entregado (rate card Meta México). **Margen bruto arriba del 85%.** El precio se ancla
contra lo que pierde un prestamista por UN préstamo olvidado: cualquier plan se paga solo.

### Metas 30/60/90

- **Día 30**: pre-requisitos técnicos 1-4 listos, naming y dominio decididos, video de
  Gerardo grabado, número demo público funcionando, contrato con cláusula de riesgo de canal.
- **Día 60**: 3 clientes de pago en Fase 1 (instancia por cliente), funnel de Facebook
  corriendo, primeros datos de costo de adquisición.
- **Día 90**: 8-10 clientes, decidir con datos si arranca la Fase 2 (multi-tenant) y el
  provider SMS.

---

## 6. Decisiones que necesita este plan (no las tomes por nadie)

1. **Gerardo y el riesgo de política** (pendiente desde `docs/ARRANQUE-GERARDO.md` §5):
   sigue siendo la decisión #1, y ahora también define el contrato de venta a terceros.
2. **Naming y dominio** — Alan + Gerardo.
3. **¿Quién vende?** ¿Gerardo se vuelve socio comercial (conoce el gremio) o solo caso de
   éxito? Define el reparto.
4. **Precio del setup**: ¿se cobra o se regala a los primeros 3 a cambio de testimonial?
5. **Facturación**: ¿este negocio factura (SAT) o arranca informal? Afecta a qué clientes
   puedes venderle.
