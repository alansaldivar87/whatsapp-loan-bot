# Product direction

The first public use case is a personal loan ledger that a lender can try locally. One installation owns one portfolio. Its operator sets the admins, owners, language, timezone, and reminder schedule. Borrowers can report payments and propose new dates for review.

The first release supports English and Mexican Spanish. The next language milestone covers contributor instructions, per-recipient preferences, and translation review. Keep currency and lending rules explicit when evaluating another locale. [Language roadmap](https://github.com/alansaldivar87/whatsapp-loan-bot/issues/8)

A hosted product would need tenant isolation, independently scoped credentials, backups, observability, and a supported communications channel for its intended use. Verify the channel's eligibility before proposing commercial terms. Operator and borrower information belongs in private customer records.

[Architecture](ARCHITECTURE.md) · [Operations backlog](OPERATIONS-BACKLOG.md)
