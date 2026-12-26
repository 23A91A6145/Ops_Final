# Testing guide

All unit and contract tests are offline and use mock providers or `httpx.MockTransport`. No test calls a real provider, uploads real secrets, or executes commands found in uploaded files.

## Commands

```bash
. .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -q
ruff check .
ruff format --check .
mypy src/ops
pre-commit run --all-files
python -m ops.eval.run --suite smoke --mock
python -m ops.eval.run --suite router --mock --tasks 900 --seed 7
```

Studio helper tests use Node's built-in runner and need no install:

```bash
cd web/studio
for f in app.js api.js state.js lib.js; do node --check "$f"; done
node --test tests/lib.test.js
```

Activate the virtual environment before running `pre-commit`; its hooks use `language: system` and must resolve the same `ruff`, `mypy`, and `pytest` binaries as the verified environment.

## Coverage

- Config loading and validation.
- Secret fallback encryption, env precedence, and no-plaintext-on-disk.
- Rate-limit header parsing and quota blocking.
- Mock provider chat, streaming, tool calls, tool rejection, and injected failures.
- OpenAI-compatible adapter chat, model listing, streaming, auth header, and error classification.
- FastAPI health, models, chat, SSE, tools, validation errors, fallback, and log redaction.
- SQLite catalogue round trip.
- CLI smoke, key storage, quota viewer, and Data Hub commands.
- Quota persistence, reset boundaries, rolling windows, `Retry-After` blocking, expiry, and concurrency.
- Limits provenance warnings and exhaustion forecasts.
- All five Data Hub ingesters on fixtures, snapshot hashes, stale detection, and priors generation.
- RSS short-summary-only handling and benchmark score normalisation.
- Task classification, prior tie-break capping, priors round trip, and explain records.
- Project profile detection for Python, JS, Go, and Rust; private-path exclusion.
- Variable precedence, secret masking, env import dry runs, and invalid variable names.
- Safe ZIP/TAR extraction: zip-slip, symlinks, compression bombs, nested archives, and size limits.
- Native text, CSV, JSON, YAML, code, DOCX OOXML, degraded PDF, and image-skip extraction.
- SQLite FTS5 indexing, OR-token retrieval, escaped queries, stale-chunk cleanup, and AST-only symbol extraction.
- Deterministic token-diet context, untrusted evidence delimiters, citation audit, and 40% savings gate.
- Task intake persistence, HTTP task routes, workspace containment, and CLI commands.
- Ten recorded tasks with measured token savings and expected evidence.
- Hard-constraint filtering with a reason for every dropped candidate.
- Rule/prototype classification, abstain behavior, and 20-prompt accuracy.
- Weighted scoring, quota pressure, expiry urgency, and cascade level planning.
- Seeded Thompson bandit convergence, simulation regret, and stats persistence.
- Verifier pass/fail parsing, timeout, missing tool, shell/path escape, output cap, active-interpreter `PATH`, and quiet pytest success summaries.
- Gateway cascade completion, verification payload, decisions API, and CLI explain/verify commands.
- Agent permissions/budgets, orchestrator states, checkpoint resume, compaction, memory redaction, researcher allow-list, and forced-limit demo.
- Ten OpenAI/Gemini/text-JSON tool round trips and malformed-input rejection.
- Planner p50/p90 estimates, impossible-deadline options, quota forecasts, cost gate modes/cap/consent, privacy filtering, savings reports, and calibration.
- Local auth signup/login/logout/session, password reset, CSRF, brute-force lockout, onboarding/settings merge, and auth-disabled API access.
- Studio dashboard, actions, provider configuration checks, reports, SSE snapshots, static serving, and estimate labels.
- Studio helper functions: percentages, durations, currency, risk/confidence, alerts, and plan bars.

## Fixtures

Recorded OpenAI-shaped fixtures live in `tests/fixtures/`:

- `mock_provider_models.json`
- `openai_chat_response.json`
- `openai_stream_chunks.json`
- `opencode_tool_call_request.json`
- `opencode_tool_call_response.json`

Data Hub fixtures live in `data_hub/fixtures/`: `catalog.json`, `price.json`, `bench.json`, and `news.xml`.

PART_04 fixtures live in `fixtures/`:

- `fixtures/projects/python_lib/`: Python package with `pyproject.toml`, source, tests, README.
- `fixtures/projects/js_web_app/`: `package.json`, JS source, tests, README.
- `fixtures/projects/docs_heavy/`: docs, large synthetic corpus, CSV, YAML.
- `fixtures/uploads/`: `sample_bundle.zip`, `hostile_paths.zip`, `sample.pdf`, `sample.docx`, `sample.md`, `sample.csv`, `sample.py`.
- `fixtures/tasks.json`: ten recorded tasks with expected evidence and measured token savings.
- `tests/fixtures/part05_labelled_prompts.json`: 20 labelled router classification prompts.
- `.ops/eval/smoke_7.json` and `.ops/eval/router_7.json`: generated offline evaluation reports.

Fixtures are sanitised and contain no keys or private prompts. `sample.pdf` and `sample.docx` are synthetic, and `hostile_paths.zip` contains only traversal test members.
