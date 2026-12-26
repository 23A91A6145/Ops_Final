# Glossary

- **AMO** — the working name behind Ops; the safety-oriented router idea.
- **Ops** — the product: a local OpenAI-compatible gateway that routes coding-agent requests.
- **Gateway** — the local HTTP server at `127.0.0.1:8787` that speaks the OpenAI API.
- **Virtual model** — a routing target that is not a real model: `auto`, `private`, `cheap`,
  `fast`.
- **Provider** — a source of models: Ollama, Groq, Gemini, OpenRouter, Zen, NVIDIA, Hugging Face,
  Cerebras, or mock.
- **Adapter** — the code that talks to one provider's API.
- **Quota tracker** — records usage and remaining allowance per provider/model.
- **Limits** — `limits.yaml` data: `rpm`, `rpd`, `tpm`, `tpd`, `concurrency`, reset rule, source.
- **Free-only mode** — `mode.free_only: true`; paid calls are refused.
- **Paid gate** — consent plus cap required before any paid call.
- **Consent** — a session-scoped approval to spend on paid calls.
- **Cap** — the maximum spend allowed for the session/period; default `0`.
- **Private routing** — routing that keeps private content on approved (usually local) models.
- **`feedback_possible`** — a provider/model whose prompts may be used for training; excluded from
  private routing unless explicitly allowed.
- **`UNKNOWN`** — the honest value for a limit or fact that has no source.
- **Explain record** — the per-request record of provider, model, and routing reason.
- **Verifier** — the allow-listed, timeout-bounded check runner (`verifier/runner.py`).
- **Planner** — the deadline/budget planner that decides how to spend remaining time and quota.
- **Agent** — the multi-step loop that can checkpoint, switch providers, and resume.
- **Handoff** — passing a task or session from one agent/provider to another.
- **Checkpoint** — a saved session state used to resume after a limit or crash.
- **Data Hub** — the component that collects catalog, limits, price, benchmark, and news data
  from official sources and manual curation.
- **Evolution** — the harness that measures and improves routing policies.
- **PART_11** — the frozen evaluation part: 30 tasks, 270-row matrix, 44 replay summaries.
- **Matrix** — the JSONL of task × model outcomes used for replay and reports.
- **Replay** — re-running routing policies over a fixed matrix without live calls.
- **No-win** — an honest result where Ops did not beat the best single model on the tested metric.
- **Synthetic evaluation** — tasks and rows generated for the harness, not collected from live
  real-world traffic.
- **SBOM** — software bill of materials shipped with releases.
- **DOI** — a persistent identifier minted by Zenodo for a release.
- **`[CITE]` marker** — a placeholder in the paper that must be replaced with a verified
  reference before submission.
