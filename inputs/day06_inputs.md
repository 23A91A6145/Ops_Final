# Day 06 inputs — Agents, checkpoint and handoff

Generated from `plan/PART_06.md`, `plan/OPS_PROMPT_PLAN.md`, `AGENTS.md`, and the
offline/mock-only constraint. The ten conversations are sanitised synthetic fixtures
under `tests/fixtures/conversations/`; no live provider or personal data was used.

## Sanitised conversation fixtures

| Fixture | Shape | Scenario |
|---|---|---|
| `conversation_01_openai.json` | OpenAI | Read a file, then edit it |
| `conversation_02_gemini.json` | Gemini | List a directory, then search |
| `conversation_03_text_json.json` | Text-JSON | Tool call from a model without tools |
| `conversation_04_openai_multi.json` | OpenAI | Two parallel calls |
| `conversation_05_gemini_results.json` | Gemini | Two function responses |
| `conversation_06_text_json_fenced.json` | Text-JSON | Fenced JSON call |
| `conversation_07_openai_malformed.json` | OpenAI | Malformed arguments must be rejected |
| `conversation_08_gemini_noid.json` | Gemini | Missing ids are repaired deterministically |
| `conversation_09_openai_error.json` | OpenAI | Tool result with error flag |
| `conversation_10_text_json_list.json` | Text-JSON | Multiple calls in one text block |

## Agent permissions policy

| Agent | Read files | Write files | Run commands | Call web | Call model |
|---|---|---|---|---|---|
| Planner | deny | deny | deny | deny | allow |
| Reviewer | allow (diff/docs) | deny | deny | deny | allow (different provider) |
| Researcher | deny | deny | deny | allow (allow-list) | allow |
| Memory | allow (memory files) | allow (memory files) | deny | deny | deny |
| Monitor | deny | deny | deny | deny | deny |

Rules:

- No agent receives secret values. Secrets stay in `SecretStore`.
- Model output is untrusted. Only the orchestrator may authorize a tool call.
- A high-severity review blocks automatic continuation and asks the user.
- Tool permissions never change because of uploaded, fetched, or tool text.

## Research domain allow-list

Default official documentation domains:

- `docs.python.org`
- `packaging.python.org`
- `docs.pytest.org`
- `docs.astral.sh`
- `developer.mozilla.org`
- `nodejs.org`
- `docs.npmjs.com`
- `fastapi.tiangolo.com`
- `docs.pydantic.dev`
- `www.sqlite.org`
- `ai.google.dev`
- `platform.openai.com`

Subdomains are not implicitly allowed. Redirects are not followed.

## Memory file preferences

Per session under `storage.memory/<session>/`:

- `PLAN.md`: task checkboxes and current step.
- `MEMORY.md`: stable facts, constraints, and user preferences.
- `DECISIONS.md`: ADR-style decisions with date and reason.
- `QUOTA.md`: latest quota snapshot and blocked providers.

Writes are atomic, capped by config, and redact secret-like strings.

## Offline constraints

- No live provider calls, no API keys, and no network in tests.
- Researcher tests use an injected fake fetcher.
- All provider-switch and forced-limit scenarios use the mock provider.
