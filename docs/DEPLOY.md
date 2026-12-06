# Deploy and maintain an installation

Start with the offline console walkthrough in the README. For an eligible live messaging use case, use your own provider account, sender, host, and database. WhatsApp Business restricts peer-to-peer lending and debt collection. [WhatsApp Business Messaging Policy](https://business.whatsapp.com/policy)

## Configure the stack

Copy `.env.example` to a private `.env` in the repository root. Set a fresh `ADMIN_TOKEN` and `POSTGRES_PASSWORD`, your admin allowlist, and the reply language. Set `SUPER_ADMIN_PHONES` to restrict approval to the owner. Use `BOT_LANGUAGE=es_MX` before upgrading an installation that uses Spanish templates. The default for new setups is `en_US`.

Docker Compose starts Postgres and the app. The host bindings are loopback, and the app uses the internal database URL supplied by Compose.

```sh
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8000/health
```

Check the JSON fields `db`, `wa`, and `status`. The endpoint also returns HTTP 200 when a dependency is degraded. Keep `/admin/*` private. Manual scans require `X-Admin-Token` and can send real messages.

## HTTPS webhook for eligible use

Configure your reverse proxy at your own domain. Forward the public `/webhook` route to the app's loopback port. In the Meta app, subscribe the WhatsApp account to the `messages` field. Configure the same `META_VERIFY_TOKEN` for the GET handshake and set `META_APP_SECRET` for signed POSTs. Keep application and database ports off the public network.

Use an approved language variant of each configured Meta template. Check status with `python scripts/meta_templates.py list`. Template submission and test sends are explicit live actions. [Business number setup](BUSINESS-NUMBER.md)

## Upgrade, back up, and restore

1. Back up the database and store a separate encrypted copy of the deployment settings. Restrict access to both.
2. Check out the reviewed revision and run `docker compose up -d --build`. On startup, the app creates any missing tables and runs its additive migrations.
3. Inspect `/health` and the process status. Validate the conversation flow with the console provider in an isolated copy.
4. Use Postgres' `pg_dump` for database backups and test `pg_restore` against a fresh private database. Run restores with outbound messaging disabled. The first successful restore establishes a usable backup.

The database contains borrower identities, payments, and reminder text. Keep SQL dumps, logs, phone lists, local credentials, pairing codes, and console transcripts outside shared repositories and issue attachments. Configure any reverse proxy to omit query strings from access logs. The Meta verification handshake carries its token in the query string. [Operator scripts](../scripts/README.md)
