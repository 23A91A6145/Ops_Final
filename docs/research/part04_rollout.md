# PART_04 rollout research

Date: 2026-11-30. Scope: production rollout priorities for the PART_04 platform layer.

## Sources

| Source | URL | Use |
|---|---|---|
| OWASP Top 10 for LLM Applications 2026 | https://genai.owasp.org/top-10-for-llm-applications-2026/ | Application risk prioritization. |
| OWASP Top 10 for Agentic Applications 2026 | https://genai.owasp.org/top-10-for-agentic-applications-2026/ | Agent/tool risk prioritization. |
| OWASP Prompt Injection Prevention Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html | Untrusted-content handling. |
| NIST AI RMF | https://www.nist.gov/itl/ai-risk-management-framework | Risk governance framing. |
| OpenRouter limits | https://openrouter.ai/docs/api_reference/limits | Provider limit data source for later phases. |

## Findings

- P0 should establish trust boundaries before adding more autonomy: local-only routing, no network egress unless explicitly enabled, local model lifecycle caps, metadata-only telemetry, policy decision logs, kill switch, spend caps, consent receipts, and source-dated pricing data.
- Uploads and context assembly are higher-risk than chat proxying because they introduce attacker-controlled files and text.
- Provider adapters, fallback, streaming, and caching (P1) should reuse the same context and policy boundaries.
- Evals and injection detection (P2) should be trained on local examples before agent/tool/RAG expansion (P3).
- Pricing or limit data with missing source URL or verification date must be treated as `UNKNOWN`.

## Recommended rollout

| Phase | Scope | Exit condition |
|---|---|---|
| P0 | Safe uploads, local-only index, deterministic context, secret masking, PII/secret advisory scan, policy decision logs, kill switch, spend caps, consent receipts | Hostile-input tests green; no secret in logs/context; offline default verified |
| P1 | Provider adapters, fallback, streaming, cache, mock contract tests | All network calls confined to allowed modules; limits sourced |
| P2 | Eval suite, injection detection, retrieval quality metrics | Recall/latency/budget baselines recorded |
| P3 | Agents, tools, RAG, fine-tuning | Human approval and least-privilege boundaries green |

## Trust and UX guidance

- Show users what was included, excluded, redacted, and why; never show secret values.
- Mark inferred commands as proposals, not executable facts.
- Keep destructive or privacy-sensitive operations behind explicit confirmation and dry-run previews.
- Present `UNKNOWN` rather than fake precision.
