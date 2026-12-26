# DECISIONS.md — architecture decision records

## ADR-001 — Gateway proxy model

**Decision:** Ops is a local OpenAI-compatible gateway, not a fork of OpenCode.

**Why:** OpenCode handles editor interaction; Ops handles routing, quota, and verification. A standard HTTP boundary keeps both replaceable.

**Status:** Accepted Day 1.

## ADR-002 — Python, FastAPI, SQLite

**Decision:** Use Python 3.12, FastAPI, Uvicorn, Pydantic, PyYAML, httpx, SQLite, pytest, ruff, and mypy.

**Why:** Fast API prototyping, strong typing, low setup cost, local-first storage.

**Status:** Accepted Day 1.

## ADR-003 — SQLite plus files

**Decision:** Store structured metadata in SQLite and checkpoints as files.

**Why:** Simple, portable, inspectable, no server dependency.

**Status:** Accepted Day 1.

## ADR-004 — Desktop shell later

**Decision:** Tauri desktop shell after Core works; defer Electron.

**Why:** Smaller bundle and Rust-side keyring support.

**Status:** Accepted Day 1.

## ADR-005 — PWA mobile later

**Decision:** Mobile client is a PWA remote control, not a local agent host.

**Why:** Phones are for approve/monitor/submit; local code execution stays on the computer.

**Status:** Accepted Day 1.

## ADR-006 — Open source licence

**Decision:** MIT for Core.

**Why:** Maximum adoption; later Pro can remain closed under a separate component.

**Status:** Accepted Day 1, pending user override.

## ADR-007 — No account rotation or key sharing

**Decision:** Never create extra accounts, rotate keys automatically, or pool community keys.

**Why:** Terms risk and trust risk outweigh short-term quota gains.

**Status:** Accepted Day 1.

## ADR-008 — Official data only

**Decision:** Collect from official APIs, docs, RSS, and manual curation. No scraping.

**Why:** Reliability and terms compliance.

**Status:** Accepted Day 1.

## ADR-009 — OpenCode config version gate

**Decision:** Detect installed OpenCode version and use legacy shape for 1.18.3, v2 shape for newer versions.

**Why:** Local binary reports `1.18.3`; public docs describe `providers/package/settings.baseURL`. Blind use of one shape would break setup.

**Status:** Accepted Day 1.

## ADR-010 — Zen relay disabled by default

**Decision:** Treat direct OpenCode Zen relay as unknown until verified; use OpenCode itself for Zen free-tier models.

**Why:** Official Zen docs state free-tier chat models require OpenCode.

**Status:** Accepted Day 1; revisit Day 2.

## ADR-011 — Privacy flags are hard constraints

**Decision:** Feedback/training models and remote providers are blocked when `local_only` or `allow_feedback_models: false`.

**Why:** Users may submit private code; explanation is not enough.

**Status:** Accepted Day 1.

## ADR-012 — Limits are data

**Decision:** Store limits in `limits.yaml` with `source_url`, `verified_on`, confidence, and notes.

**Why:** Free-tier limits change often; hardcoded constants become wrong.

**Status:** Accepted Day 1.

## ADR-013 — No paid calls in tests

**Decision:** Unit tests use mock providers only.

**Why:** Reproducibility, safety, cost control.

**Status:** Accepted Day 1.

## ADR-014 — Pending user inputs

**Decision:** Fill unspecified user inputs with defaults and mark them `UNKNOWN`/pending rather than inventing facts.

**Why:** Honest planning and safe handoff.

**Status:** Accepted Day 1.

## ADR-015 — Gate numbering compatibility

**Decision:** Keep existing gate files and original roadmap labels as the evidence of record; map latest-prompt phase labels onto them instead of renumbering completed work.

**Why:** P04/P05/P06 evidence is tied to specific commits/tests/documents; renumbering would imply repeated work and weaken traceability.

**Status:** Accepted 2026-12-17.

## ADR-016 — P06 database runtime policy

**Decision:** SQLite is the only verified/supported runtime database for the current release (local-first/dev/desktop). PostgreSQL is a planned production deployment target but remains explicitly unsupported until driver, migrations, runtime repositories, CI, and integration tests are verified end-to-end.

**Why:** Configured SQLite migration/backup path was verified; PostgreSQL upgrade attempt failed due missing driver/runtime verification.

**Status:** Accepted 2026-12-18 (P06 closure pass).
