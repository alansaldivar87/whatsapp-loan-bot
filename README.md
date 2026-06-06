# whatsapp-loan-bot

Bot de recordatorios de préstamos por WhatsApp. El prestamista administra todo **desde
WhatsApp** (sin app ni panel web) y el bot envía recordatorios automáticos de vencimiento
a los clientes.

> Idioma de los mensajes: **español mexicano (tú)**. Zona horaria: `America/Mexico_City`.

## Arquitectura

```
evolution-api (Baileys)  ──webhook──▶  app (FastAPI)
   sesión de WhatsApp    ◀──REST──┘     lógica + recordatorios
        │                                    │
      redis                              postgres
```

- **Evolution API**: maneja la conexión de WhatsApp (QR, reconexión, sesión).
- **app (FastAPI)**: recibe mensajes por webhook, ejecuta el flujo guiado de comandos,
  guarda préstamos y envía recordatorios (job diario a las 09:00).

## Desarrollo local

Requisitos: Python 3.12+, [uv](https://docs.astral.sh/uv/), Docker.

```bash
cd app
uv sync                 # instala dependencias en .venv
uv run pytest           # corre las pruebas
uv run uvicorn loanbot.main:app --reload   # levanta la API en http://localhost:8000
```

Verifica: `GET http://localhost:8000/health` → `{"status":"ok"}`.

## Estado

Milestone 1 (scaffold) completo. Siguientes pasos en
`.claude/plans/open-source-but-headahcesd-fizzy-acorn.md`.
