# PART_04 privacy-gate research

Date: 2026-11-30. Scope: privacy, consent, untrusted content, and safe logging Research supporting PART_04. Full policy gates are scheduled for PART_07.

## Sources

| Source | URL | Use |
|---|---|---|
| OWASP LLM01: Prompt Injection | https://genai.owasp.org/llm2026/llm012026-prompt-injection/ | Direct/indirect injection taxonomy. |
| OWASP LLM02: Sensitive Information Disclosure | https://genai.owasp.org/llm2026/llm022026-sensitive-information-disclosure/ | PII/secrets exposure risks. |
| OWASP LLM08: Hidden Context Exposure | https://genai.owasp.org/llm2026/llm082026-hidden-context-exposure/ | Hidden context leakage and provenance. |
| OWASP Top 10 for LLM Applications 2026 | https://genai.owasp.org/top-10-for-llm-applications-2026/ | General LLM application risk framing. |
| OWASP Top 10 for Agentic Applications 2026 | https://genai.owasp.org/top-10-for-agentic-applications-2026/ | Agent/tool authorization risks. |
| OWASP Logging Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html | Sensitive data and log-injection guidance. |
| OWASP File Upload Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html | Safe file handling. |
| OWASP Secrets Management Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html | Secret lifecycle and access control. |
| NIST AI RMF | https://www.nist.gov/itl/ai-risk-management-framework | Risk-management framing. |
| NIST AI RMF characteristics | https://airc.nist.gov/airmf-resources/airmf/3-sec-characteristics/ | Trustworthy AI characteristics. |

## Findings

- Prompt injection via documents, README files, manifests, tool output, and repository content is indirect injection; labels and delimiters help structure prompts but do not grant or revoke permissions.
- Tool execution, network egress, file writes, and model training use must be authorized in application code, not inferred from model output.
- Secret/PII detection is advisory; do not claim completeness.
- Private folders must be excluded before extraction, indexing, retrieval, context assembly, exports, and logs.
- Logs should contain hashes, sizes, statuses, decisions, and bounded rejection reasons; never raw text, token values, or API keys.

## Day 4 controls

1. Treat every upload, archive member, manifest, README, tool output, and extracted chunk as untrusted data.
2. Tag every extracted/indexed chunk with `source=upload` or `source=repo`.
3. Generate random session IDs and server-side storage names.
4. Reject symlinks, path traversal, executables, and nested archives by default.
5. Keep secrets in OS keyring or encrypted fallback; mask values in `ops vars list`.
6. Do not run commands found in uploaded files.
7. Default new projects to private/restricted with inferred commands that require approval before execution.
8. Redact control characters in logs and never log raw document text.

## Acceptance criteria

- Uploaded prompt-injection text cannot change Ops rules or authorize tool/command execution in tests.
- `ops vars list` never prints secret values.
- Private-path exclusions are visible in upload manifests and context previews as counts/reasons only.
- No secret value appears in logs, SQLite, API responses, context previews, or repository files.
