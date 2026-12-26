# Research brief (P01)

**Research date:** 2026-12-05. **Budget:** ₹0. **Method:** official documentation plus the
repository's own prior research passes (`docs/research/competitor_matrix.md`,
`docs/research/literature_review.md`, `docs/research/provider_limits.md`,
`docs/research/opencode_integration.md`). We did not copy proprietary code or branding.

## 1. Products and standards studied

| Area | What we studied | Why it matters to OPS | Confidence |
|---|---|---|---|
| Agent UX | OpenCode (installed 1.18.3; public v2 docs) | Terminal-first agent, provider config, free Zen models | High for docs, low for raw relay |
| Agent UX | OpenAI Codex (official docs) | Task framing, sandbox expectations, repo-scoped work | Medium — feature set evolves |
| IDE agent | Cursor (official docs) | Multi-file edits, codebase context, inline review loops | Medium — feature set evolves |
| IDE agent | Google Antigravity (official site) | Agent-first IDE surface and task control | Low/Medium — verify before parity claims |
| Protocol | Model Context Protocol (MCP) | Tool/resource interoperability boundary | High |
| API | OpenAI-compatible chat completions, tools, embeddings | Gateway contract that coding agents already speak | High |
| Local runtime | Ollama | Free local inference and model discovery | High |
| Security | OWASP LLM Top 10; prompt-injection guidance | Treat model output and retrieved content as untrusted | High |
| Editor | VS Code Extension API; Monaco Editor | IDE integration and in-browser editing | High |
| Desktop | Tauri 2 | Lightweight cross-platform shell | High |

## 2. Sources consulted

| Source | URL | Used for |
|---|---|---|
| OpenCode docs | `https://opencode.ai/docs/` | Provider config, Zen free-tier constraints |
| OpenCode Zen | `https://opencode.ai/docs/zen` | Free models, feedback/training caveats |
| OpenAI API reference | `https://platform.openai.com/docs/api-reference` | Chat, tools, embeddings shapes |
| Ollama | `https://ollama.com/` and `https://github.com/ollama/ollama` | Local model runtime |
| MCP | `https://modelcontextprotocol.io/` | Tool/resource protocol |
| Cursor docs | `https://docs.cursor.com/` | Agentic editor conventions |
| Codex docs | `https://developers.openai.com/codex` | Agent task conventions |
| Antigravity | `https://antigravity.google/` | Agent-first IDE positioning |
| OWASP LLM Top 10 | `https://owasp.org/www-project-top-10-for-large-language-model-applications/` | Threat model |
| VS Code API | `https://code.visualstudio.com/api` | Extension surface |
| Monaco | `https://microsoft.github.io/monaco-editor/` | Editor component |
| Tauri 2 | `https://v2.tauri.app/` | Desktop packaging |

URLs are official sources. Treat product features as time-sensitive; re-verify before making
public parity claims.

## 3. Findings that shape OPS

1. **OpenAI-compatible HTTP is the integration contract.** Coding agents, local runtimes, and
   gateways converge on chat completions, tool calls, and model discovery. OPS already exposes
   `/v1/chat/completions` and `/v1/models` (`src/ops/gateway/routes.py`).
2. **Quota and reset windows are the real constraint.** Free tiers differ by requests/min,
   requests/day, tokens, and timezone. Limits must be configuration with `source_url` and
   `verified_on`, never hardcoded (`ops.yaml.example`, `limits.yaml.example`).
3. **Privacy is a first-class routing input.** Some free models may use prompts for feedback.
   OPS already separates free/paid and feedback flags and supports private-path forcing
   (`src/ops/gate/provider`, `src/ops/gate/privacy.py`).
4. **Handoff and verification are underserved.** Existing routers optimise cost/quality; they do
   not preserve agent state across stalls or verify completion. This is OPS's wedge
   (`docs/research/literature_review.md`).
5. **Agent output is untrusted.** Model-produced diffs, retrieved web content, and tool output
   must be validated and gated. OPS already documents this in `AGENTS.md` and enforces
   allow-listed verification (`src/ops/verifier/runner.py`).
6. **IDE surfaces matter.** A credible product needs an editor, terminal, diff review, and
   session history. The current Studio SPA covers files/diffs but not a full editor/terminal.

## 4. Gaps in the research

- Exact current feature sets of Codex, Cursor, and Antigravity are **UNKNOWN** beyond public
  positioning; do not claim parity.
- OpenCode Zen raw relay outside OpenCode is **UNVERIFIED** and remains disabled.
- Provider limits are a **seed dataset**; numbers change and must be re-verified per deployment.
- No user interviews or usability studies have been run.

## 5. Consequences for the product

- Keep the OpenAI-compatible surface stable; build the new React frontend against it.
- Make configuration explicit: providers, limits, privacy, consent, deadlines.
- Prefer local/mock/free paths in the MVP; paid paths require explicit consent and a cap.
- Ship an editor and diff review before claiming "IDE-class" capability.
- Label every estimate and never claim benchmark wins without sourced evidence.
