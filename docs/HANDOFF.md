# Operator handoff

Record the deployed revision, host, account identifiers, owner contacts, and backup location in your private operations records. A public handoff can identify the software version, configuration keys, and reproducible behavior using synthetic data.

| Verify | How |
| --- | --- |
| Local application | Run the offline suite and walk through the console demo |
| Service dependencies | Check the database and provider flags in `/health` |
| Reminder timing | Verify the local timezone, send hour, and interval settings |
| Template readiness | Inspect approval by template name and language in the correct account |
| Data recovery | Restore a recent backup into an isolated database with messaging disabled |
| Operator access | Review admin and owner allowlists privately |

Creating a loan, running a reminder scan, and sending a provider smoke test can contact recipients. Use fictional fixtures and the console provider for handoff demonstrations. [Open operating work](OPERATIONS-BACKLOG.md) · [Deployment](DEPLOY.md)
