# Quickstart

Run all commands from the repository root (the directory containing `pyproject.toml`,
`package.json`, and `src/`; on this machine `cd /home/cherry/Ops/ops`, not the parent
`/home/cherry/Ops`). Relative `--config` paths and `.ops/` state resolve from the current
directory.

A first run needs no provider keys: the mock provider exercises the same gateway, router,
verifier, and Studio paths.

## 1. Install

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
```

Expected: the `ops` command is available in the venv.

## 2. Start the gateway

```bash
ops start --mock
ops status
ops restart
```

Expected: `ops status` reports a running gateway on `127.0.0.1:8787` and a passing health check.
`ops start` writes `.ops/ops.pid`, rotates `.ops/logs/gateway.log`, and refuses a busy port.
`ops restart` stops the managed gateway and starts it again with the recorded host, port, and mock
mode.

## 2b. Open the web app (one command)

```bash
npm run open
```

Expected: the React app is built, the mock gateway is started if needed, and
`http://127.0.0.1:8787/next/onboarding` is printed and opened when a desktop display is available.
Create the owner account there (password ≥ 10 characters); the React app covers every route from
Models and Mission to Projects, Workflows, Session, Memory, Quota, Router, Planner, Insights,
Extensions, Settings, and Account.

## 3. Run a first task

```bash
ops init --root .
ops task submit "Fix the failing retry tests" --root .
ops explain --last
ops verify --root . --check test
```

Expected: a task id, an explain record naming the selected model and reason, and a verifier
result from the allow-listed project check.

## 4. Connect your agent

Point any OpenAI-compatible client at base URL `http://127.0.0.1:8787/v1`, API key
`ops-local` (any non-empty placeholder), and model `auto`. Per-client snippets are in
[Connect your agent](connect-agents.html).

## 5. Try the forced-limit demo

```bash
ops agent demo --mock
```

Expected: provider A fails at its limit, Ops switches to provider B, resumes from a checkpoint,
and verification passes.

## 6. Stop

```bash
ops stop
```

## Next

- Add real providers with [Providers](providers.html) and keep keys in the keyring.
- Read [Routing](routing.html), [Deadline planner](deadline.html), and [Privacy](privacy.html).
- If a command fails, see [Troubleshooting](troubleshooting.html).
