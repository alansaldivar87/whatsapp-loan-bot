# Operator scripts

Run these from the repository root. Provider tools read the private `.env`. VM tools require an explicit SSH destination or `LOANBOT_SSH_TARGET`. Keep command output containing deployment or borrower information in your private operations records.

| Tool | Example | Effect |
| --- | --- | --- |
| `demo_conversation.py` | `python scripts/demo_conversation.py` | Exercises a running console instance with fictional records |
| `meta_smoke.py` | `python scripts/meta_smoke.py --keep-provider` | Validates credentials and sends a real test template to `--to` or the first configured admin. On success, omitting `--keep-provider` selects Meta in `.env`. |
| `meta_templates.py` | `python scripts/meta_templates.py list` | Lists templates and approval status. `create --language en_US` or `create --language es_MX` submits missing language variants in the configured account. `delete NAME` deletes by name. |
| `meta_ops.py` | `python scripts/meta_ops.py number` | `token`, `number`, and `webhook` inspect the configuration. `send --to NUMBER` contacts that recipient. |
| `vm_ops.py` | `python scripts/vm_ops.py --vm user@your-host ps` | Shows Compose status and health. Other commands include `logs`, `db`, `deploy`, `reminders`, and `capture`. A manual scan can send messages. |
| `seed_demo.py` | `python scripts/seed_demo.py status --vm user@your-host` | Inspects tagged demo records. `seed`, `self`, `clean`, and `clean-self` change the selected database. |

The VM tools use the system SSH client. Pass `--key PATH` for a specific identity or configure an SSH host alias. The seed helper copies `seed_payload.py` into the app container and uses the same ORM as the service. Choose a disposable deployment for demos. Self-preview associates a demo loan with the first configured admin.

[Local demo setup](../README.md#run-the-offline-demo) · [Deployment](../docs/DEPLOY.md)
