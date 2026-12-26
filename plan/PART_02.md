# PART 02 — Day 2: Gateway and Provider Adapters (Core Code)

## 0. Snapshot
- **Goal:** a working local OpenAI-compatible gateway that OpenCode can talk to, with a mock provider plus at least four real providers and a live model catalogue.
- **You will have:** `ops serve`, `/v1/models`, `/v1/chat/completions` (stream + tools), adapters (mock, Zen, Ollama, Groq, Gemini, OpenRouter; NVIDIA/HF/Cerebras if time), contract tests with recorded fixtures.
- **Experience:** the first "it's real" day. You will see OpenCode answering through your own server. Expect friction in streaming and tool-call formats; this is normal.
- **Business track:** record a 30-second screen capture: OpenCode → `ops/auto` → answer. It becomes your first demo clip.

## 1. Your inputs (create `inputs/day02_inputs.md`)
| Input | Where | How | When |
|---|---|---|---|
| Which providers have keys | provider consoles | list ids; put keys into keyring via `ops keys set <provider>` | 08:30 |
| Gateway port + host | your choice | default `127.0.0.1:8787` | 08:30 |
| Virtual model names | your choice | default `auto`, `private`, `cheap`, `fast` | 08:30 |
| Local model for Ollama | `ollama pull` | e.g. a ~3B coder model that runs on your CPU | 08:45 |
| Test prompts | you | 5 coding questions + 2 tool-use examples | 09:00 |

## 2. Prerequisites
Day 1 committed; CI green; at least Zen + Ollama keys/models ready.

## 3. Tasks

### T-2.1 Config, secrets, provider protocol
Prompt (P-01):
```
Implement src/ops/config.py (YAML + pydantic validation, env/keyring key lookup,
clear error messages), providers/base.py (Provider protocol, ChatRequest, ChatChunk,
ModelInfo, ErrorKind from SPEC 6.4). Add `ops keys set|list|remove` using the OS
keyring with an encrypted-file fallback. Never print keys. Tests included.
```

### T-2.2 Mock provider with simulated reality
```
Implement providers/mock.py: configurable RPM/RPD/TPM, latency distribution, seeded random
failures (429, 500, timeout), quality level 0..1 deciding whether canned tasks pass,
token accounting, tool-call support toggle, context window limit. Provide fixtures for
3 mock models (weak, mid, strong).
```
Why: all later development uses mocks, so you never burn real quota.

### T-2.3 Gateway app
```
Implement gateway/app.py with FastAPI: GET /v1/models, POST /v1/chat/completions
(non-streaming first, then SSE streaming), error format identical to OpenAI,
GET /healthz, GET /v1/ops/version. Request validation, request ids, structured logs
with secret redaction. Use the mock provider as default upstream. Tests using httpx.
```
Accept: `curl` returns valid JSON; streaming prints chunks; invalid input returns 400 with a helpful error.

### T-2.4 Real adapters (one branch each, parallel worktrees)
Run P-09 once per provider, in this order: **Ollama → OpenCode Zen → Groq → Gemini → OpenRouter → (NVIDIA, HF, Cerebras)**.
Extra instructions per adapter:
- Zen: base `https://opencode.ai/zen/v1`; OpenAI-compatible models use `/chat/completions`; list models from `/v1/models` `[verify]`. Tag free models and mark `trains_on_prompts: unknown/feedback` for stealth models.
- Ollama: `http://127.0.0.1:11434`; handle model not pulled; tool support varies.
- Groq/OpenRouter/NVIDIA/Cerebras: OpenAI-compatible variants; parse rate-limit headers.
- Gemini: map to/from its native or OpenAI-compatible endpoint `[verify]`.
Acceptance per adapter: contract tests from fixtures pass; `ops smoke --provider <id>` prints an answer.

### T-2.5 Model catalogue (feeds the Data Hub tomorrow)
```
Implement catalog/refresh.py: call each enabled provider's list_models, store models
(id, provider, context window if known, tools support, is_free, price_in/out if
known) in SQLite with fetched_at and source URL. CLI: `ops models refresh|list`.
Handle failures per provider without aborting the others.
```

### T-2.6 Connect OpenCode to your gateway
Use the `opencode.json` from MASTER_INDEX 3.3. Test: ask OpenCode to create a file with a test; confirm requests appear in gateway logs. If tool calls fail, capture the request/response JSON into `tests/fixtures/opencode_tool_call_*.json` (sanitised) for Day 6.

### T-2.7 Basic fallback inside gateway
```
On provider error kinds RATE_LIMIT, QUOTA_EXHAUSTED, SERVER, TIMEOUT: retry once on the
next enabled provider/model with the same messages and return a normal response.
Add header `x-ops-model` and `x-ops-reason` to every response. Test with mock models.
```

## 4. Acceptance
- [ ] `ops serve --mock` works; `/v1/models` lists virtual models
- [ ] OpenCode completes one real task through `ops/auto` with at least two real providers behind it
- [ ] Forced 429 on provider A → answered by provider B with no client error
- [ ] `ops models list` shows a catalogue with fetched_at/source
- [ ] No secret in logs (grep test); CI green

## 5. Time budget
Config/keys 1.5h · mock 1h · gateway 2h · adapters 3h · catalogue 0.5h · OpenCode integration 1h · ritual 0.5h.

## 6. Cut rules and risks
- Cut order: NVIDIA/HF/Cerebras adapters → Gemini adapter → streaming polish.
- Risk: tool-call incompatibilities. Capture fixtures now, fix on Day 6.
- Risk: free-model outage (e.g., one stealth model fails). Keep at least two free models enabled.

## 7. Handoff to Day 3
Fill `inputs/day03_inputs.md`: provider limits you observed today, which models felt best for coding, any 429 headers you saw (sanitised).
