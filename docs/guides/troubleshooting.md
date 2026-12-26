# Troubleshooting

Start with diagnostics before changing configuration.

```bash
ops status
ops doctor
ops doctor --preview
ops logs --lines 50
```

`ops doctor --bundle` writes a redacted support zip only after `--preview` shows the checks.

## "config file not found" or the wrong directory

Ops resolves relative `--config` paths and `.ops/` state from the current directory. Run commands
from the repository root (the directory containing `pyproject.toml`, `package.json`, and `src/`; on
this machine `/home/cherry/Ops/ops`, not the parent `/home/cherry/Ops`). If you intend to use
`--config ops.yaml`, create it from the example first:

```bash
cp ops.yaml.example ops.yaml
```

Or omit `--config` to use the built-in defaults (`ops serve --mock`, `ops start --mock`). A
missing config path exits with an error that names the config path, its resolved location, and the
working directory instead of a Python traceback.

## The port is busy

`ops start` refuses a busy port. If the port is held by a healthy OPS gateway without a managed pid
file (for example a foreground `ops serve`), `ops status` and `ops start` report that clearly;
Ops does not start a second instance or kill that process. Stop the foreground process yourself
(or reuse it), or choose another port:

```bash
ops restart
ops serve --mock --port 8788
ops serve --config ops.yaml --port 8788
```

## The agent cannot connect

- Confirm the gateway is up: `curl -sS http://127.0.0.1:8787/healthz`.
- Base URL must be `http://127.0.0.1:8787/v1` (include `/v1`).
- API key can be any non-empty placeholder (`ops-local`); Ops does not use it for local access.
- Model id is `auto` (or `ops/auto` where the client prefixes the provider).
- Check `x-ops-model` and `x-ops-reason` in the response headers, then `ops explain --last`.

## No models are listed

A fresh install has an empty catalogue until a provider refresh or fixture ingest runs:

```bash
ops models refresh
ops hub catalog
```

In a mock-only session, use `mock/*` models or `ops serve --mock`.

## A provider keeps returning 429

Ops reports the limit and the selected model. Check the forecast and the sourced limits before
retrying:

```bash
ops forecast --provider <name> --model <model>
ops hub limits
```

Do not add account rotation. Wait for the reset, switch to another allowed model, or use a local
model.

## Private mode fails

`private` fails closed when no local model is available. Pull a local model or configure an
Ollama provider, then retry. See [Privacy](privacy.html).

## Verification is refused

The verifier only runs configured project checks; arbitrary commands, `argv`, or `shell` fields
are rejected. Set checks in your project profile and run:

```bash
ops verify --root . --check test
```

## Studio shows an auth error

The first signup creates the local admin. If you lost the password, reset locally:

```bash
ops auth status
ops auth reset --email admin@localhost
```

## Still stuck

Collect `ops doctor --preview` and the last 50 log lines, remove anything private, and open an
issue. See [Contributing](contributing.html).
