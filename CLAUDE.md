# Operator notes

Run the console provider with fictional records for normal development. Keep customer names, phone numbers, loan details, deployment addresses, account IDs, credentials, and screenshots out of public materials.

## Operating the service

- Inspect `/health`, service status, and template approval before diagnosing delivery.
- Take the SSH destination and key from the operator. The repository ships without a personal deployment target.
- A provider smoke test sends a real template, and a manual reminder scan may contact borrowers. Use the offline demo when verifying the application.
- Keep real credentials and database backups in private storage. Never print tokens or attach a full webhook payload to a public issue.

## Application changes

Commands and their aliases share one state machine. English and Mexican Spanish messages use the same formatting fields. Keep existing persisted flow names, database enum values, and external template names compatible. Run the offline test, lint, and type checks before opening a PR.

[Architecture](docs/ARCHITECTURE.md) · [Deployment](docs/DEPLOY.md) · [Operator tools](scripts/README.md)
