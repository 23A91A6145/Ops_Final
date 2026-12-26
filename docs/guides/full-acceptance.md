# Full acceptance test — start to finish

This is the end-to-end test plan for a self-hosted Ops install. Run the tracks in order. Tracks 1
and 2 need **no keys**; track 3 is the first real provider. Stop at any failed expectation and fix
it before continuing.

> Never paste a provider key into chat, an issue, a screenshot, `ops.yaml`, or a commit. Put the
> value in an environment variable or the local secret store, and share only the *variable name*.

## 0. Inputs: what you need, once

| Track | What you must provide | Where it goes |
|---|---|---|
| 1. Mock | Nothing | — |
| 2. Local real model | Ollama running plus one coder model | Local runtime |
| 3. Hosted real model | Provider name, one API key, official rate-limit page | `ops.yaml` + `ops keys set` / Studio |
| 4. Single-node production | Hostname/domain, TLS decision, admin email, backup path | `ops.yaml`, systemd, reverse proxy |
| 5. Release | Git remote, clean Linux host, explicit tag/publish approval | Git + CI secrets |
| 6. Paper/DOI | Author name, affiliation, email, ORCID, arXiv/Zenodo accounts | `.zenodo.json`, `paper/` |
| 7. Trials | 5 consenting users, mailbox/issue tracker, feedback permission | `inputs/day12_inputs.md` |

For the product test itself, provide nothing else. Use the mock provider first.

## 1. Local build gate (30–60 minutes)

```bash
cd /home/cherry/Ops/ops
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -o addopts="" -q
ruff check .
ruff format --check .
mypy src/ops
node --test web/studio/tests/*.test.js
python scripts/build_docs_site.py
python scripts/preflight.py
```

Expected on this tree:

- `pytest`: all tests pass (currently 288; the count may grow).
- `ruff`: `All checks passed!` and no formatting changes.
- `mypy`: `Success: no issues found`.
- Studio: 27 passed, 0 failed.
- Docs: `wrote N pages`; broken local links fail the build.
- Preflight: no `FAIL` rows. Missing keys/config are warnings, not failures.

If this gate fails, stop. Do not test providers on a broken build.

## 2. Mock gateway and Studio (no keys)

```bash
cd /home/cherry/Ops/ops
. .venv/bin/activate
ops start --mock
ops status
ops doctor
```

Open **http://127.0.0.1:8787/app/**.

Inputs for the first run:

- Email: `admin@example.com` (or any address you control).
- Password: at least 10 characters, e.g. `local-dev-password`. It is stored locally.
- Onboarding: `Free only`, provider `mock`, any agent, acknowledge privacy.

Flow and expected results:

1. **Signup** — short/mismatched passwords are rejected without losing the email. Success lands on
   onboarding.
2. **Onboarding** — four steps complete; you land on `#/home` with a working **Sign out**.
3. **Models & Providers** — `mock` appears, enabled, with no key required. **Check** only validates
   local configuration; it does not spend quota.
4. **Session** — create a task such as `Add a retry helper and a test`; a plan, run, and decision
   appear. With no project test command, Proof says **not configured**, not failed.
5. **Router Lab / Quota Map / Deadline Planner / Insights** — each route renders with mock data and
   no console errors. Enter an unknown hash such as `#/unknown`; it normalises back.
6. **Files tab** — open a small text file, edit, save, reload, and confirm the change persists.
7. **Insights export** — preview stays gated until telemetry opt-in is enabled.
8. **Sign out** — returns to auth and stops live events.

API-level check in another terminal:

```bash
curl -fsS http://127.0.0.1:8787/healthz
curl -fsS http://127.0.0.1:8787/v1/models
curl -fsS http://127.0.0.1:8787/v1/chat/completions \
  -H 'content-type: application/json' \
  -d '{"model":"auto","messages":[{"role":"user","content":"Reply with OK"}],"max_tokens":16}'
```

Expected: health is `healthy`; models include `auto`, `private`, `cheap`, `fast`, and `mock/*`;
chat returns `200` with provider `mock`.

CLI checks:

```bash
ops smoke --provider mock
ops agent demo --mock
ops verify --root . --check test
ops stop
```

To repeat signup later on a disposable local state:

```bash
ops purge --auth --yes
```

## 3. Real local provider (Ollama, no hosted key)

On this host Ollama is installed and already has `llama3.2:3b`, `qwen2.5-coder:7b`, and an
embedding model. Verify:

```bash
ollama list
curl -fsS http://127.0.0.1:11434/api/tags
```

Prepare local config and store catalogue:

```bash
cd /home/cherry/Ops/ops
cp ops.yaml.example ops.yaml
cp limits.yaml.example limits.yaml
cp provider_training.yaml.example provider_training.yaml
ops models refresh
ops models list --provider ollama
ops smoke --provider ollama
```

Expected: refresh reports the Ollama models; `smoke` makes a real request and returns `OK`. If you
want a specific model:

```bash
ops smoke --provider ollama --model qwen2.5-coder:7b
```

Start the gateway with the real config:

```bash
ops start --config ops.yaml
ops status
```

Open **http://127.0.0.1:8787/app/**, sign up if needed, then:

1. **Models & Providers** → `ollama` is enabled, **no key needed**, models are listed.
2. **Session** → run `Reply with OK. Do not modify files.` The decision should show
   `ollama/<real-model>` and the answer should come from the local model.
3. **Router Lab** → add a prompt and probe; confirm the provider is `ollama`, not `unknown`.
4. **Stop** the gateway when finished:

```bash
ops stop
```

If this fails, run `ops logs --lines 80`, `ops doctor`, and `ops smoke --provider ollama` before
changing any network or paid settings.

## 4. Hosted provider (add, connect, provide)

A provider has three parts:

1. **Add** the provider block in `ops.yaml` (or start from the example, where it is already
   present but disabled).
2. **Connect** its key with `ops keys set` or Studio. The key is never written to `ops.yaml`.
3. **Prove** it with `ops smoke`, which makes a real minimal request. The Studio **Check** button
   is only a local configuration check.

Example with Groq:

```bash
export GROQ_API_KEY='set-this-locally-never-commit-it'
ops keys set groq --from-env GROQ_API_KEY
ops keys list
```

Enable the block in `ops.yaml`:

```yaml
providers:
  groq:
    enabled: true
    kind: openai
    base_url: https://api.groq.com/openai/v1
    api_key_env: GROQ_API_KEY
    models: []
    free: true
    tools: true
    source_url: https://console.groq.com/docs/rate-limits
```

Then:

```bash
ops models refresh
ops models list --provider groq
ops smoke --provider groq
ops start --config ops.yaml
```

Studio → **Models & Providers** → `groq` shows **key stored**; **Check** validates config. Use
**Session** for a real routed request. Record sourced limits in `limits.yaml` before relying on
quota numbers. Keep `mode.free_only: true` until you trust the setup.

Other providers follow the same pattern; see [Provider onboarding](provider-onboarding.md).

## 5. Coding-agent clients

Point any OpenAI-compatible client at:

- Base URL: `http://127.0.0.1:8787/v1`
- API key: `local` (the gateway itself is local; provider keys stay in Ops)
- Model: `auto` (or `private` for local-only work)

Copy ready-made snippets from **Studio → Extensions** or
[Connect your agent](connect-agents.md). Test each client with a one-line prompt and confirm
`ops explain --last` shows the selected provider/model.

## 6. Desktop, VS Code, PWA

- **VS Code:** `cd extensions/vscode && npm ci && npm test && npm run package`, then install the
  `.vsix`. Check gateway status, sign-in, and one chat.
- **Desktop:** `cd desktop && npm install && npm run dev`. Native builds need GTK/WebKit system
  packages; see [Desktop](desktop.md).
- **PWA:** open Studio over loopback or HTTPS, install from the browser, and confirm the shell
  loads. The service worker never caches `/v1/*`.

## 7. Production single-node check

Follow [Production readiness](production.md) and `deployment/README.md`.

Inputs you must choose:

- Loopback only (`127.0.0.1`) or a trusted LAN/reverse-proxy hostname.
- A strong `server.password` if the bind is not loopback.
- `server.allowed_hosts` for the reverse-proxy DNS name.
- TLS termination and backup location.
- A non-root service user for the systemd unit.

Minimum checks:

```bash
ops doctor --preview
ops doctor --disk
curl -fsS http://127.0.0.1:8787/healthz
curl -fsS http://127.0.0.1:8787/v1/models
```

Then verify: non-loopback without a password is refused; an unknown `Host` is refused on `/v1/*`;
`/healthz` remains available; sensitive Studio mutations require session + CSRF.

## 8. Release gate (only with explicit approval)

```bash
OPS_PACKAGE_MODE=source bash scripts/package_linux.sh
cd dist && sha256sum -c SHA256SUMS
```

Install the archive into a temporary prefix, start `--mock`, open Studio, then stop. Only after a
clean-machine test should you create a tag. See `docs/RELEASE_CHECKLIST.md`.

## 9. Pass/fail summary

The product test passes when:

- local test/lint/type/docs gates are green;
- mock Studio covers signup, onboarding, every route, session, workspace, export gate, sign-out;
- `ops smoke --provider mock` and `ops agent demo --mock` pass;
- a real local model answers through `auto` and Studio shows the real provider/model;
- at least one hosted provider passes `ops smoke` with a locally stored key (when provided);
- `ops status`/`ops stop` are clean and logs contain no keys;
- production Host/Origin and auth checks behave as described.

Everything else is external validation, not a code fix.
