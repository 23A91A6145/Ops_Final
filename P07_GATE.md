# P07 review gate

- **Date:** 2026-12-18
- **Scope:** Provider gateway and model registry (latest prompt label P09 → existing roadmap P07)
- **Result:** **ACCEPTED locally** (2026-12-18). P08 may begin only after explicit acknowledgment.
- **Release state:** No commit, tag, push, deploy, or published artifact was created.

## Gate evidence

| Check | Command | Result |
|---|---|---|
| Python tests | `.venv/bin/pytest -o addopts="" -q` | **326 passed** |
| P07 tests | `.venv/bin/pytest -o addopts="" -q tests/unit/test_p07_providers.py` | **9 passed** |
| Python lint | `.venv/bin/ruff check .` | pass |
| Python format | `.venv/bin/ruff format --check .` | pass (395 files formatted) |
| Python types | `.venv/bin/mypy src/ops` | pass (125 source files) |
| Web types | `npm run typecheck` | pass |
| Web lint | `npm run lint` | pass |
| Web tests | `npm run test` | **20 passed** (4 files) |
| Web build | `npm run build:web` | pass |
| Browser/a11y smoke | `npm run test:a11y` with mock gateway on `127.0.0.1:8787` | **46 page/width combos**, 0 axe violations, 0 horizontal overflow |
| Docs site | `.venv/bin/python scripts/build_docs_site.py` | 34 pages built |
| Dependency audit | `npm audit --omit=dev --audit-level=high` | **0 vulnerabilities** |

Axe/overflow report: `build/a11y/report.json`.

## Implemented

- Explicit provider capability flags in `ProviderConfig` and `providers/capabilities.py`:
  `chat`, `stream`, `tools`, `json` (`structured_output`), `vision`, `embeddings`,
  `long_context`, `reasoning`, `model_discovery`, and `health`.
- Pre-network capability enforcement for both adapters: unsupported tool, structured-output,
  vision, reasoning, or stream requests raise `ProviderError(kind="unsupported_capability",
  status_code=400)` with no silent fallback; gateway maps it to `invalid_request_error`.
- Model-level capability metadata: provider flags intersect mock model `tools`/context and
  discovered OpenAI-compatible model metadata; `/v1/models`, `/api/v1/models`, and
  `/api/v1/providers` expose effective flags.
- SSRF URL validation in `providers/urls.py`, invoked by `ProviderConfig` validation and
  runtime provider settings updates before any mutation. It rejects non-HTTP(S), embedded
  credentials, known metadata hosts, and link-local/multicast/unspecified/reserved IP literals.
- Credential handling: write-only key set/replace/remove is tested; provider error messages
  redact the active key, Bearer tokens, and `sk-`/`oc_sk-` token forms; health/config rows
  never return keys; malformed upstream JSON maps to `server`.
- Config check vs live probe: admin+CSRF `POST /v1/ops/studio/providers/{name}/probe` performs a
  live model-list request only, upserts the catalog, and reports `checked: "live"`, `live: true`,
  `status`, `model_count`, and `models_written`; disabled providers return 409, unknown 404, and
  failed probes report `error_kind`/sanitized message. `.../test` remains configuration-only
  (`checked: "configuration"`, `live: false`).
- Adapter contract coverage includes success, streaming, tool calls, structured output, error
  classification (`rate_limit`, `quota_exhausted`, `auth`, `invalid`, `server`, `timeout`,
  `unsupported_capability`), malformed JSON, credential redaction, timeout/connection failures,
  secret replacement/removal, and mock capability behavior.
- Docs updated: `docs/architecture/provider-adapters.md`, `docs/guides/providers.md`,
  `docs/guides/studio.md`, `docs/guides/gateway.md`, `docs/api/reference.md`,
  `docs/architecture/api-boundaries.md`, `ops.yaml.example`.

## Verified invariants

- Every adapter (`mock`, `openai_compatible`) passes contract tests for declared capabilities
  using fixtures or `httpx.MockTransport`.
- Unsupported capability requests fail before any network call.
- Credentials are not returned in settings, health, probe responses, or provider errors, and
  are not logged by the touched paths.
- Runtime settings reject blocked URLs atomically (422 `invalid_base_url`) without changing the
  live provider configuration; secret store failures return 503 `secret_store_unavailable`
  without echoing key material.
- Model catalog data reflects provider/model declarations and explicit live model-list probes;
  missing models are not invented from unknown provider response models.

## Known limits (not claimed as complete)

- **No live external provider smoke** was run; network adapters are verified with fixture and
  mock transports only. Real-account smoke requires user-provided credentials and explicit
  action (`ops smoke --provider <name>`).
- SSRF validation covers literal URL scheme/credentials/host/IP categories but does **not**
  perform DNS resolution or defend against DNS rebinding; loopback/private LAN addresses are
  intentionally allowed for local providers. It is not a general-purpose egress proxy.
- Embedding adapters are not implemented; `embeddings` capability flags are metadata/declarations
  only. Live provider availability is partial (explicit model-list probe, no availability
  dashboard), and the Studio UI does not yet wire a live probe button.
- Capability flags are operator declarations plus discovered model metadata; they are not
  empirical benchmarks for every model/provider.
- PostgreSQL remains unsupported/unverified (ADR-016); SQLite is the only verified runtime.
- No external penetration test, security certification, or exhaustive audit was performed.
- No commit, tag, push, publish, or deploy was created.

## Next

Acknowledge this gate, then start **P08 in the existing roadmap / P10 in the latest prompt:
router/model intelligence validation, explain records, paid/private invariants, and bounded
retry/circuit behavior with measured results separated from estimates**.
