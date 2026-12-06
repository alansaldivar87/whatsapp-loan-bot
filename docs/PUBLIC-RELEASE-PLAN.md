# Public release work plan

Track the review in the [English-first public release milestone](https://github.com/alansaldivar87/whatsapp-loan-bot/milestone/1).

| Milestone | Deliverable | Acceptance check |
| --- | --- | --- |
| 1. English entry point | English README, lender guide, deployment instructions, and command reference | Follow the quickstart from a clean directory using fictional data and the console provider |
| 2. Public examples | Replace customer-specific onboarding, deployment snapshots, identifiers, and hardcoded destinations with reusable instructions | Review tracked paths and contents, including fixtures and operator scripts. Scan the proposed tree and reachable Git history for credentials. |
| 3. Bilingual conversations | English by default, Mexican Spanish by configuration, and both command vocabularies | Exercise registration, schedules, payments, owner decisions, reminders, and template language selection for both locales |
| 4. Review | Run pytest, Ruff, mypy, Markdown link checks, and a console walkthrough | Open a PR against the sanitized history and run the credential scan on its commits |
| 5. Earlier public copies | Coordinate a separate history cleanup with the repository owner | Inventory branches, tags, PRs and metadata. Prepare a verified replacement, coordinate collaborators, and arrange removal of cached PR views with GitHub where needed. |
| 6. Additional languages | Add a translator workflow and per-recipient preferences | Track independently in [issue #8](https://github.com/alansaldivar87/whatsapp-loan-bot/issues/8) |

Before redistribution, the owner should choose a license that expresses the intended reuse rights. Keep private evidence and any redaction terms outside the repository. Credential scanning covers recognized patterns. Names, phone numbers, and loan details require a separate review. [GitHub’s sensitive-data removal guide](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository)
