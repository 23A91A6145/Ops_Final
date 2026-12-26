# Day 2 inputs

## Provider readiness

| Provider | Status | Needed |
|---|---|---|
| Ollama | Installed 0.32.5 | Model name and local test prompt |
| OpenCode Zen | UNKNOWN | Account ready, two free model choices |
| OpenRouter | UNKNOWN | Key in keyring, free model list |
| Groq | UNKNOWN | Key in keyring, model list |
| Gemini | UNKNOWN | Project and key, RPD reset timezone |
| NVIDIA | UNKNOWN | API key and model list |
| Hugging Face | UNKNOWN | Reconfirm credits and paid consent |

## Gateway decisions

- Bind: `127.0.0.1:8787`
- Virtual models: `auto`, `private`, `cheap`, `fast`
- Mode: free-only default
- Paid consent: required
- Privacy: local-only hard constraint available
- OpenCode config: version-gated; installed `1.18.3` uses legacy shape

## Test prompts for PART_02

1. "Create a FastAPI route returning JSON health status."
2. "Write a Python function that parses a CSV into typed rows."
3. "Fix a failing pytest caused by an off-by-one loop."
4. "Add a Pydantic model with validation and one test."
5. "Explain a stack trace and propose the smallest patch."

## Tool-use examples

1. Read two files, edit one, run `pytest -q`, report result.
2. Search symbols in `src/ops`, patch one function, run `ruff check .`.

## Required user actions

- [ ] Confirm licence and team defaults.
- [ ] Provide provider availability, not keys.
- [ ] Provide local Ollama model name.
- [ ] Confirm two OpenCode free models for stall test.
- [ ] Confirm deadline for the full 12-day build.

## Implementation status

- [x] Config, key storage, provider protocol, mock provider, gateway, real adapter registry, quota headers, catalogue, and CLI implemented.
- [x] Offline contract tests written with sanitised fixtures; live providers are not called in tests.
- [x] OpenCode `1.18.3` and v2 config examples remain available; installed-version detection is documented.
- [ ] Provider readiness table above must still be replaced with verified account/model facts.
- [ ] Two-model stall test and demo clip remain blocked on user accounts and model choices.
