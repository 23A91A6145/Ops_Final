# PART_11 security and analytics research

Date: 2026-12-02. Scope: opt-in telemetry, LLM threat model, gateway boundaries, CI checks, and honest analytics labels. Research only; no Ops security results are asserted.

Confidence labels: **High** = official/primary source; **Medium** = Ops-specific mapping from that source; **Low** = unresolved or out-of-scope detail.

## Verified sources

| Source | URL | Claim | Confidence |
|---|---|---|---|
| OWASP Top 10 for LLM Applications 2025 | https://owasp.org/www-project-top-10-for-large-language-model-applications/assets/PDF/OWASP-Top-10-for-LLMs-v2025.pdf | Prompt injection, sensitive information disclosure, and excessive agency are top LLM risks; mitigate with least agency, read-only scopes, human confirmation, and rate limits. | High |
| OWASP CSRF prevention cheat sheet (project anchor) | https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html | Use synchronizer tokens with SameSite as defence in depth for mutating requests. | High |
| OWASP logging cheat sheet (project anchor) | https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html | Mask or remove sensitive data before logs and exports. | High |

Local anchors: `AGENTS.md:7,11-12,17-31,42-52`; `docs/research/part05_verifier_safety.md`; `docs/research/part07_forecast_calibration.md`; `docs/research/part08_auth_sessions.md`; `docs/research/part08_realtime_and_quality.md`; `docs/research/part09_cli_diagnostics.md`.

## Claims

- Uploaded files, tool output, web content, and provider responses are untrusted data, not instructions. **Confidence: High.**
- Exports are an exfiltration surface: prompt text, keys, auth headers, PII, and raw command output must never leave the device. **Confidence: Medium.**
- Agent capability should be least-agency by default: read-only scopes, no shell/network by default, and human confirmation for paid, remote, write, or delete actions. **Confidence: Medium.**
- Rate limits protect quota and tool surfaces; they are not a substitute for authentication, authorisation, or sandboxing. **Confidence: Medium.**

## Implications for Ops

### Telemetry and exports

- Telemetry is disabled by default and opt-in. `--preview` prints the exact payload, destination, retention, and file list before anything is sent; no silent upload. **Confidence: High.**
- Exports contain counts, durations, status/reason codes, config hashes, and stable pseudonymous hashes only. Never include API keys, tokens, cookies, auth headers, prompt text, model text, raw tool output, upload names/content, absolute paths, or PII. **Confidence: Medium.**
- Use keyed, salted hashes for participant/task IDs and keep the salt local, outside the export. Label the result pseudonymous, not anonymous; rotating the salt breaks longitudinal joins. **Confidence: Medium.**
- `ops doctor --preview` remains a support artifact, not telemetry; redaction runs before files enter the archive. **Confidence: Medium.**

### Gateway and provider boundaries

- Access control: session plus `X-Ops-CSRF` for mutations, per-route authorisation, generic errors, loopback default, password gate for non-loopback binding, and read-only GET routes. Reject unknown or cross-user IDs. **Confidence: High.**
- SSRF validation for provider URLs: accept only operator-configured URLs; allow-listed scheme/host/port; reject userinfo, embedded credentials, and redirects into loopback, link-local, private, or metadata ranges unless explicitly allow-listed for local providers. Resolve DNS, validate IP literals, re-check after redirects, and fail closed. **Confidence: Medium.**
- Verifier escape: commands come only from trusted profiles and allow-lists; never `shell=True` and never `command`/`argv` fields from uploads. Require path/symlink containment, scrubbed env, output caps, and process-group timeout kills. **Confidence: High.**
- Apply rate limits per session, route, provider, and agent/tool surface; honour provider `Retry-After`; never rotate keys or accounts to bypass limits. **Confidence: Medium.**

### Test gates

- Upload fuzz tests: malformed UTF-8, NUL bytes, oversized/long-line files, zip and nested-archive bombs, traversal filenames, deep/duplicate-key JSON, and unknown encodings. Use fixed caps and mock-only execution. **Confidence: Medium.**
- Verifier escape tests with fake `Popen`: shell metacharacters, PATH hijack, symlink/`..` escape, env secret names, output flood, and timeout kill; assert no raw argv or raw output in audit records. **Confidence: High.**
- Authz route tests: anonymous, missing/wrong CSRF, cross-user ID, unknown ID, mutating GET, and non-loopback without password are rejected; allowed routes return only safe fields. **Confidence: High.**
- CI gates: run `gitleaks` on history/worktree, `pip-audit` for Python dependencies, and `npm audit` for JS dependencies. Fail on secrets and high-severity advisories; any waiver needs an owner and expiry. Never paste keys or raw audit output into docs. **Confidence: Medium.**

### Analytics honesty

- Label every derived number with `is_estimate=true`, `sample_n`, `confidence`, `source`, `generated_at`, `suite_hash`, `seed`, and `is_synthetic`. Raw observed counters use `is_estimate=false`; missing or stale values use `null`/`UNKNOWN`, never `0`. **Confidence: High.**
- Keep raw observations, estimates, and claims separate. Forecasts, ETAs, savings, calibration, and budgets are estimates; cold-start forecasts stay low confidence. **Confidence: High.**
- Preview bytes and exported bytes must match the recorded hash; pseudonymous IDs stay stable within one salt epoch and are never joined with external PII. **Confidence: Medium.**

## Limitations / abstention

- OWASP is a risk taxonomy, not certification; these controls do not claim compliance or absence of vulnerabilities. **Confidence: High.**
- Keyed hashes are pseudonymous, not anonymous. DNS rebinding, hostile TLS roots, and true OS sandboxing remain out of scope/UNKNOWN here. **Confidence: Low.**
- A clean dependency audit is point-in-time; advisories still need human triage. **Confidence: Medium.**
- If preview cannot prove that secrets, PII, and prompt text are absent, write `verdict: abstain` and send nothing. **Confidence: High.**
- No commits, releases, or measured Ops security results are asserted in this note. **Confidence: High.**
