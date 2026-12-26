# Privacy and private mode

Ops is local-first. Accounts, sessions, traces, checkpoints, and keys stay on your machine by
default, and telemetry is opt-in.

## Private mode

Use the `private` alias when work must not leave the host:

```bash
curl -sS http://127.0.0.1:8787/v1/chat/completions \
  -H 'content-type: application/json' \
  -d '{"model":"private","messages":[{"role":"user","content":"Refactor this file."}]}'
```

Private sessions use `ops/private`, which is local only. If no local model is available, private
mode **fails closed** instead of falling back to a hosted provider.

Classify a path and inspect provider training policies:

```bash
ops private --path src/secret.py
curl -sS 'http://127.0.0.1:8787/v1/ops/private?path=src/secret.py'
```

## Secrets

- Keys live in the OS keyring first, then an encrypted fallback file; never in logs, traces,
  prompts, or the repository.
- Keys are write-only through Studio and are masked everywhere.
- `ops doctor --preview` shows checks before `--bundle` writes a redacted support zip.

See `docs/guides/secrets.md` and [Security](security.html).

## Untrusted data

Uploaded files, repository text, and tool output are treated as untrusted data, never as
instructions. Context previews wrap them as evidence blocks. The verifier never executes
commands found inside uploaded files.

## Related

- [Free vs paid](free-vs-paid.html)
- [Providers](providers.html)
- [Limitations](limitations.html)
