# Release readiness

> **Historical progress snapshot (superseded).** Release remains not a release candidate pending external validation; see `PROJECT_STATUS.md` and `P13_GATE.md` for current status.

**Not a release candidate.** P08 and P09 are accepted locally (2026-12-18); P10 and P11 gates passed locally (2026-12-19). Production acceptance is incomplete.

Ready: reproducible local checks for Python, React, docs, and a11y; migration round-trip on SQLite;
typed read façade with contract tests; provider registry and router resilience with measured
Router Lab comparisons on mock/fixture transports.

Not ready: P12–P14 gates, PostgreSQL verification, scheduled backups/Postgres restore, live provider smoke or comparisons,
provider-backed embeddings, desktop packages on all platforms, signing, checksums, and published release notes.

Release gate evidence must be recorded in `FINAL_RELEASE_ASSESSMENT` material before any tag,
artifact upload, or deployment.
