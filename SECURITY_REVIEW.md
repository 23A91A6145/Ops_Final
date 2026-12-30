# Security Review

- **Date:** 2026-12-21
- **Type:** Local code/config/documentation review and existing-test evidence; **not** an external penetration test or certification.
- **Scope:** OPS gateway, auth, secrets, providers, workspace/agent execution boundary, and startup tooling.

## Verdict

No new critical or high-severity issue was identified in this review of the local default configuration. The default posture is deliberately conservative: loopback binding, local owner auth, CSRF-protected mutations, explicit capability checks, SSRF-safe provider URLs, secret redaction, and fail-closed private routing. These are **local engineering controls only**; independent testing, multi-user production hardening, and OS-level isolation are not proven.

## Implemented controls (evidence)

| Area | Control | Evidence / status |
|---|---|---|
| Network boundary | Default bind `127.0.0.1`; non-loopback requires `server.password`; `Host`/security headers middleware; body-size caps | `src/ops/config.py`, `src/ops/gateway/security.py`, `src/ops/gateway/app.py`, config/gateway tests — **IMPLEMENTED / VERIFIED LOCALLY** |
| Authentication | Local owner/member auth, password hashing (PBKDF2 per config), lockout, session cookie, CSRF on mutations, out-of-band reset/verify flow | `src/ops/auth/*`, `src/ops/gateway/studio.py`, `scripts/live_auth_acceptance.py` (`15/15`) — **IMPLEMENTED / VERIFIED LOCALLY** |
| Secret storage | OS keyring first, encrypted fallback file under `.ops/keys`; keys never logged/returned/SQLite-stored | `src/ops/secrets/*`, `PROVIDER_SUPPORT_MATRIX.md`, provider tests — **IMPLEMENTED / VERIFIED LOCALLY** |
| Provider safety | HTTPS-only (except loopback Ollama), URL validation at config and runtime updates, timeouts/connection limits, explicit capability rejection, sanitized errors | `src/ops/providers/urls.py`, `providers/openai_compatible.py`, `capabilities.py` — **IMPLEMENTED / VERIFIED LOCALLY (fixtures/mock; live blocked)** |
| Privacy / paid gate | `free_only`, `local_only`, paid consent + daily cap defaults, private/no-training filtering | `src/ops/config.py`, `src/ops/gate/`, `src/ops/router/policy.py` — **IMPLEMENTED / VERIFIED LOCALLY** |
| Agents/workspace | Runs bounded/checkpointed; approvals for high-risk/paid; workspace/terminal/git rooted and allow-listed via verifier runner, executed in fail-closed `bwrap` + POSIX `rlimit` by default (`sandbox_required=True`, `allow_network=False`) | `src/ops/agents/*`, `src/ops/verifier/{runner,sandbox}.py`, `workspace_routes.py` — **IMPLEMENTED / VERIFIED LOCALLY (host kernel)** |
| Redaction/export | Secret/path redaction in analytics/exports/errors; account export omits secrets | lifecycle acceptance `25/25` — **VERIFIED LOCALLY** |
| Startup tooling | Scripts never print keys; config files seeded from examples; Vite/gateway probes expose only local health/version | `scripts/*.sh`, `tests/unit/test_startup_lifecycle.py` — **VERIFIED LOCALLY** |

## Open risks and limits

| Item | Status | Note |
|---|---|---|
| OS-level execution sandbox | **PARTIAL — VERIFIED LOCALLY** | `Verifier.run` and `/v1/ops/workspace/terminal` default to fail-closed `bwrap` + POSIX `rlimit` (network off, isolated `/tmp`, read-only system binds, cleared env); verified on host kernel only, no independent audit, and fails closed (`sandbox_status="unavailable"`) where unprivileged namespaces are unavailable. |
| External penetration test / formal audit | **BLOCKED** | Not performed. |
| MFA/OAuth, RLS, multi-tenant DB isolation | **NOT SUPPORTED** | Local single-owner/small-team model only. |
| Live provider key/endpoint validation | **BLOCKED** | Requires user-supplied credentials; only fixture/mock transport tested. |
| PostgreSQL application runtime | **NOT SUPPORTED** | Migration smoke only; SQLite is the verified runtime. |
| Production deployment/TLS/reverse proxy | **NOT STARTED** | No deployment performed; `server.allowed_hosts`/password gate must be configured for remote exposure. |
| Rate-limit/load behavior under real traffic | **NOT STARTED** | Phase 9 performance work pending. |
| Stale `limits.yaml` `verified_on` dates | **IN PROGRESS** | `ops doctor` warns 6 provider limit files are 21 days old; refresh from official sources before relying on quota figures. |

## Execution isolation review (2026-12-22)

This review inspected `src/ops/verifier/runner.py`, `src/ops/agents/workspace.py`, `src/ops/agents/git_tools.py`, and `src/ops/gateway/workspace_routes.py`. It covers application-level guardrails plus the fail-closed `bwrap` execution policy added in Phase 8.5 (details below); isolation is verified on the host kernel only and is not an independent audit.

### Currently guarded
- **Subprocess invocation:** `Verifier.run` and `GitWorkspace` use `shell=False`, `stdin=subprocess.DEVNULL`, `close_fds=True`, minimal env allow-list, and wall-clock `timeout_seconds` with output truncation (`max_output_chars`).
- **Command & path validation:** `Verifier._tokenize` / `_validate` reject shell metacharacters (`;&|\`$<>\n\r\0`), non-allow-listed executables, absolute paths, `..` traversal, and resolved paths escaping `project_root`; flag-embedded values (`--flag=path`, `-c=/etc/...`) are validated too.
- **OS sandbox & limits (default-on):** `Verifier.run` and `/v1/ops/workspace/terminal` execute inside `bwrap` (`--unshare-net`, `--unshare-pid/ipc/uts`, workspace-scoped binds, read-only system binds, cleared env, isolated `/tmp`, `--die-with-parent`) with POSIX `RLIMIT_CPU`/`RLIMIT_FSIZE`/`RLIMIT_NOFILE`, and **fail closed** (`sandbox_status="unavailable"`) when namespaces are unavailable. `GitWorkspace._run` passes `-c core.hooksPath=/dev/null -c core.fsmonitor=false` with `GIT_CONFIG_NOSYSTEM=1`.
- **Workspace file guards:** `Workspace` blocks repository metadata paths (`.git`, `.hg`, `.svn`) and secret filenames (`.env*`), and enforces optional `expected_sha256` optimistic concurrency on writes, replacements, and deletes.
- **Rollback authorization & safety:** `POST /v1/ops/workspace/rollback/preview` and `POST /v1/ops/workspace/rollback` require CSRF, `developer` role, workspace scoping, explicit `confirm=true` (`409 confirmation_required`), and unchanged `after_sha256` (`409 rollback_conflict`); rollbacks record a persisted `workspace_rollback` trace event and auth audit entry.

### Residual isolation limits
- **Namespaces + rlimits only:** No seccomp, AppArmor, cgroup, container, or VM isolation; host-kernel verification only.
- **Allow-listed interpreters still execute arbitrary workspace code:** They run under `bwrap` with the workspace bound and network off by default, but scripts may open any file made visible inside the sandbox.
- **No host-level egress firewall:** Network isolation relies on `--unshare-net`; `allow_network=True` / `sandbox_required=False` can be configured explicitly by the operator.
- **Trusted internal operations stay outside the sandbox:** `service.py`, `version_info.py`, CLI version check, and the `bwrap` probe are documented separately.
- **Same-user privilege boundary:** No dedicated runner UID; no independent penetration test; environments without unprivileged user namespaces fail closed and cannot run verifier/terminal checks.

## Hardened research data fetcher (`src/ops/hub/fetch.py`, 2026-12-22)

### Verified guarantees (mock transports, no real network)
- **Scheme & credential policy:** Allows only `http`/`https`; rejects embedded `user:pass` credentials and missing hostnames (`FetchSecurityError`).
- **Redirect policy:** `follow_redirects=False` by default; `301/302/303/307/308` are rejected unless `allow_redirects=True`. When enabled, every hop is resolved and validated before connecting and capped by `max_redirects`.
- **SSRF & DNS checks:** Rejects `localhost`, `*.localhost`, `*.local`, `*.internal`, `metadata.google.internal`, `metadata.azure.internal`, `0.0.0.0`, `169.254.169.254`, IPv4-mapped IPv6 equivalents, and any literal or DNS-resolved address that is private, loopback, link-local, reserved, multicast, unspecified, or non-global.
- **Rebinding check:** Re-validates DNS on redirect hops and inspects the connected peer IP (`network_stream.get_extra_info("peername")`) when exposed by the transport, rejecting non-public peers.
- **Bounded streaming & timeouts:** Rejects oversized `Content-Length` headers early, streams via `iter_bytes` aborting as soon as `max_bytes` is exceeded, and enforces connect/read/write/pool timeouts plus a monotonic wall-clock deadline (`FetchTimeoutError`).
- **Real conditional cache:** Stores genuine `ETag` and `Last-Modified` metadata in `<digest>.meta.json` (never synthesized from body SHA-256), handles `304 Not Modified` without tripping redirect blocking, enforces `cache_ttl_seconds`, and evicts oldest entries when `max_cache_entries` or `max_cache_bytes` is exceeded.
- **Redaction:** Strips sensitive response headers (`Authorization`, `Proxy-Authorization`, `Cookie`, `Set-Cookie`, `X-Api-Key`, `X-Auth-Token`) and redacts credentials/tokens in raised error messages.

### Remaining SSRF / networking limitations
- **No socket-level IP pinning during TLS dial:** `httpx` performs its own DNS lookup inside the transport after `_validate_url`; `_verify_peer_ip` detects a rebound peer after TCP connect (before reading the body), so a malicious DNS server could still trigger an outbound TCP handshake to a private IP before the response is aborted. Full prevention requires a custom pinning dialer or egress proxy.
- **No OS-level egress firewall:** Application-layer checks cannot replace network namespaces/firewalling for untrusted environments.
- **Real-world TLS/redirect/ETag behavior not verified against live external hosts** (unit tests use `httpx.MockTransport` and an injected resolver).

### Data Hub API boundary (`GET /v1/ops/hub/*`, 2026-12-22)
- All four endpoints (`sources`, `stale`, `provenance/{model:path}`, `runs`) require authentication (`401` when unauthenticated), allow read-only access for `viewer` and above, enforce bounded pagination (`limit` 1–200), parse malformed JSON safely without `500`, omit internal filesystem paths, and perform zero database writes.
- **Global scope (not workspace-isolated):** Underlying `data_hub` tables contain shared catalog/source metadata without `workspace_id`; every response explicitly returns `"scope": "global_catalog"`. Do not store tenant-private or secret data in `data_hub`.
- **Safe link rendering:** `ResearchPage` and `BenchmarksPage` validate source URLs to allow only `http:`/`https:` links before rendering `<a href>`.
- **Data quality validation (`src/ops/hub/validate.py`, 2026-12-22):** Automated validator separates hard errors from warnings across `sources.json`, `limits.yaml`, `limits.yaml.example`, `catalog.json`, `bench.json`, and `price.json`. Repo audit reports **0 errors, 31 warnings** (stale `verified_on` dates, `UNKNOWN` prices/URLs, missing fixture dates/confidence, unreferenced URLs, and mock fixture benchmarks carrying external source refs). No dates or benchmark results were fabricated.
- **Research history boundary:** `POST /v1/ops/research` remains stateless (queries and fetched text are not persisted to SQLite; see AD-15).

## Phase 8 security hardening pass (2026-12-22)

### Findings fixed and verified with regression tests (`tests/unit/test_phase8_security.py`)
1. **Medium — Unbounded in-memory rate-limiter key growth (`src/ops/gateway/rate_limit.py`):** `MemoryRateLimiter` kept empty expired keys indefinitely. Added expired-key pruning on every check and bounded `max_keys` eviction (default `10,000`).
2. **Medium — Keystore permission race window (`src/ops/secrets/store.py`):** `keystore.enc` and `keystore.index` were written via `write_text()` before `os.chmod(0o600)`. Replaced with atomic `_write_private()` using `os.open(..., 0o600)` + `os.replace()`.
3. **Medium — Flag-embedded path traversal bypass in `Verifier._validate` (`src/ops/verifier/runner.py`):** Arguments like `--config=/etc/passwd`, `--output=../outside.txt`, or `-c=/etc/hosts` bypassed path checks because tokens starting with `-` were skipped. Now validates the value portion after `=`.
4. **Low–Medium — Shared `TMPDIR` exposure in `Verifier.run` (`src/ops/verifier/runner.py`):** Subprocesses previously inherited the user's shared `TMPDIR`. Each invocation now runs with an isolated `tempfile.TemporaryDirectory(prefix="ops-verify-")` that is removed on completion.

### Dependency audit
- `npm audit --audit-level=high`: **0 vulnerabilities** (verified 2026-12-22).
- Python dependency audit tools (`pip-audit`, `safety`, `gitleaks`) are not installed locally (**BLOCKED**).

### Execution isolation evaluation
- Available host binaries detected: `/usr/bin/bwrap` (`0.11.1`), `/usr/bin/unshare`, `/usr/bin/docker`.
- **Implemented and integration-tested (`src/ops/verifier/sandbox.py`):**
  - `is_bwrap_available()` probes unprivileged namespace support cleanly (degrades gracefully in nested sandboxes).
  - `build_bwrap_command()` builds a restrictive workspace-scoped bubblewrap invocation (`--unshare-net`, `--unshare-pid`, `--unshare-ipc`, `--unshare-uts`, `--die-with-parent`, `--new-session`, `--clearenv`, isolated `/tmp` bound before workspace so `/tmp/*` workspaces remain accessible, read-only system binds only).
  - `make_rlimit_preexec()` enforces POSIX `RLIMIT_CPU`, `RLIMIT_FSIZE`, and `RLIMIT_NOFILE`.
  - Host-kernel integration test (`tests/unit/test_phase8_sandbox.py::test_bwrap_blocks_host_paths_and_network`) **PASSED**: workspace R/W works, sibling host secret file is invisible, and outbound network socket connect fails under `--unshare-net`.
- **Enforced by default in `Verifier.run` / `/v1/ops/workspace/terminal` (Phase 8.5, 2026-12-22):** `VerifierConfig` defaults to `sandbox_required=True` and `allow_network=False`. Commands execute inside `bwrap` + POSIX `rlimit` (`ExecutionPolicy`) and **fail closed** (`sandbox_status="unavailable"`, zero silent fallback) when namespaces are unavailable. `GitWorkspace._run` disables repository hooks and `fsmonitor` (`-c core.hooksPath=/dev/null -c core.fsmonitor=false`, `GIT_CONFIG_NOSYSTEM=1`). Host-kernel full Python suite passed (**523 passed, 1 skipped, 84.53% coverage**).

### Secret & dependency scanning (2026-12-22)
- `npm audit --audit-level=high`: **0 vulnerabilities** (verified).
- `pip-audit` (run from isolated scratch venv against 69 installed non-editable packages; `.venv/` untouched): **0 known vulnerabilities found**.
- Bandit static analysis (`bandit -r src/ops -ll` from isolated scratch venv): **0 HIGH**, **25 MEDIUM** triaged — 16 parameterized SQL `WHERE`-clause builders (`B608`, constant fragments + `?` placeholders), 4 `"0.0.0.0"` blocklist string literals (`B104`), 3 isolated `bwrap` `/tmp` mount targets (`B108`), 1 loopback `healthz` `urlopen` (`B310`), and **2 real XML hardening gaps (`B314`) now fixed** (`src/ops/hub/ingest/news.py` rejects `<!DOCTYPE`/`<!ENTITY`; `src/ops/uploads/text.py` caps DOCX `word/document.xml` at 5 MB and rejects `<!DOCTYPE`/`<!ENTITY`).
- Expanded secret scan (905 files, tracked + untracked, excluding caches/binaries/`.ops`): **0 high-confidence hits** (AWS keys, private key blocks, GitHub PATs, Google API keys, `sk-` live keys, Anthropic keys, Slack tokens).
- `gitleaks` / `semgrep`: not installed locally (documented as external/optional follow-up).
- **Phase 11C archive & CI namespace check (2026-12-22):** Linux source archive and VS Code `.vsix` contain zero sensitive/runtime/cache files. Verified empirically that `Verifier.run` fails closed (`sandbox_status='unavailable'`, zero silent fallback) when unprivileged user namespaces are unavailable (`3 failed, 10 passed, 3 skipped` in nested sandbox vs `526/526` active tests passing on host kernel).

## Hardening recommendations (not yet approved/implemented)

1. Run an independent security review and OS-sandbox evaluation before any remote or multi-user production use.
2. Keep gateway loopback-only; if remote exposure is required, terminate TLS at a trusted proxy and configure `server.password` + explicit `server.allowed_hosts`.
3. Refresh provider limit metadata from official sources and keep `free_only`/`local_only` defaults unless cost controls are explicitly reviewed.
4. Review classic Studio `/app` and React `/next` auth parity before retiring either surface.
5. Never add real keys to repo files, tests, or logs; use keyring/encrypted store and user-supplied env vars.
