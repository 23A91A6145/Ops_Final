# Operator runbook

Day-to-day operation of the Ops gateway. Commands assume the venv is active and you are in the
repository root (the directory containing `pyproject.toml`, `package.json`, and `src/`; on this
machine `/home/cherry/Ops/ops`, not the parent `/home/cherry/Ops`). The gateway binds to
`127.0.0.1:8787` by default.

## Start and stop

```bash
ops start --config ops.yaml          # background, writes .ops/ops.pid
ops start --mock                     # no providers, demo/test mode
ops status                           # pid, port, health, recorded mock mode
ops logs                             # tail gateway logs
ops restart                          # stop + start, preserving host/port and mock mode
ops stop                             # graceful stop
ops stop --force                     # if it will not stop
```

`ops.yaml` is optional for the mock/default configuration; when using `--config ops.yaml`, create
it from `ops.yaml.example` first. A missing config path fails with an actionable error naming the
resolved path and working directory.

`ops serve --config ops.yaml` runs in the foreground (use it in a container or under systemd).
`ops start` refuses a busy port; if a healthy OPS gateway is already listening without a managed
pid file (for example a foreground `ops serve`), it reports that and does not start a second
instance or stop the unmanaged process.

## Health checks

```bash
curl -sS http://127.0.0.1:8787/healthz
curl -sS http://127.0.0.1:8787/v1/models
ops doctor                           # environment checks
ops doctor --preview                 # show redacted diagnostic bundle contents
ops doctor --bundle                  # write .ops/diagnostics-<time>.zip
ops auth status
```

A healthy gateway answers `healthz`, lists models, and has at least one enabled provider or the
mock provider.

## Providers and models

```bash
ops models refresh                   # fetch model lists from enabled providers
ops models list
ops models list --provider groq
ops smoke --provider groq
ops keys list                        # names + SET/MISSING only
```

If a provider fails: check the key name, base URL, and that the model actually exists after a
refresh. Never print the key while debugging.

## Quota and limits

```bash
ops quota                            # per-provider/model remaining quota
ops quota --provider groq
ops forecast --provider groq --model <model>
ops hub limits                       # refresh/normalize limit data
ops hub stale                        # entries whose verified_on is old
```

When a limit is unknown, the router treats it as `UNKNOWN` and avoids claiming headroom. Update
`limits.yaml` with a source and date; do not guess.

## Routing and explanation

```bash
ops explain --last
ops explain --session <id>
ops explain --request <id>
```

Every decision must explain provider, model, and reason. If an explanation is missing, treat it as
a bug.

## Privacy and the paid gate

```bash
ops gate status
ops private --path src/secret.py
ops gate estimate --provider groq --model <model>
ops gate consent                     # session consent for paid calls
ops report --days 7
```

- `private` fails closed when no local provider can serve the request.
- Paid calls need `allow_paid`, session consent, and a non-zero cap.
- Keep `free_only: true` and `local_only: true` until you trust the setup.

## Tasks, agents, and verification

```bash
ops init --root .
ops task submit "Fix the failing test" --root .
ops task status <id>
ops explain --last
ops verify --root . --check test
ops agent run "Implement the change" --root .
ops agent resume <session>
ops agent demo --mock
```

The verifier runs only allow-listed commands with a timeout. Do not bypass it with ad-hoc shell
execution.

`verify_project` reports `skipped: true` when the project profile has no test/lint/build
command. A skipped report is *unverified*, not failed: agent runs continue, and the Studio Proof
tab says **not configured**. Fix it by running `ops init --root .` (or adding a real test script)
rather than editing the verifier allow-list.

## Studio acceptance process

Run the full web flow after any auth, routing, workspace, or session change. The detailed
one-pass checklist lives in [`guides/studio.md`](guides/studio.md#acceptance-run); the short
version:

```bash
ops serve --mock --port 8803          # foreground test gateway
# open http://127.0.0.1:8803/app/ in a clean browser profile
```

1. Sign up (10-character minimum, reveal toggle, preserved email), complete onboarding, and land
   on Home.
2. Reload to prove the cookie survives; edit a draft, wait for a live refresh, confirm it is kept.
3. Walk all ten routes; titles update, no console errors, unknown hashes normalise.
4. Start a task with verify enabled. Empty projects must show **not configured**, not failed.
5. Open/edit/save a workspace file and re-run; attach a file without losing composer text.
6. Enable telemetry, build an export preview; sign out and confirm the stream stops and `#/home`
   auth appears.

## Data Hub

```bash
ops hub catalog
ops hub limits
ops hub price
ops hub bench
ops hub news
ops hub priors
ops hub stale
ops hub show <model>
ops hub schedule --help
```

Data Hub uses official APIs, RSS, and manual curation only. It never creates accounts or scrapes
against terms.

## Config changes

| Change | File | Reload |
|---|---|---|
| Provider, routing, privacy, mode | `ops.yaml` | `ops restart` |
| Limits and reset rules | `limits.yaml` | `ops hub limits` (or restart) |
| Provider training posture | `provider_training.yaml` | restart |
| Project checks and test commands | `ops.project.yaml` | `ops verify` reads it live |
| Keys | keyring/encrypted store | no restart; new calls pick it up |

Always back up config before editing. Keep `ops.yaml` and `limits.yaml` out of git if they hold
anything private; the `.example` files are safe to commit.

## Routine maintenance

```bash
ops purge --help                     # inspect retention options before deleting
ops update --help                    # update flow
ops version
python scripts/build_docs_site.py    # rebuild docs after editing docs/
```

## Incident: gateway will not start

1. `ops doctor` and `ops logs`.
2. Check the port: `ss -ltnp | grep 8787`.
3. Check config parse errors in the log; confirm you are in the repository root and create
   `ops.yaml` from `ops.yaml.example` if using `--config ops.yaml`.
4. Start with `ops start --mock` to isolate provider problems.
5. If a key is suspected, `ops keys list` (never print values) and re-set it.

## Incident: all providers rate-limited

1. `ops quota` and `ops hub limits` to confirm.
2. The router should switch to another free provider or local model.
3. If nothing is available, it should fail with a clear message, not hang.
4. Run `ops agent demo --mock` to keep a demo working.

## Incident: suspected key leak

1. Revoke the key at the provider console immediately.
2. `ops keys remove <provider>` and set a new key.
3. Check `git grep` and logs for the value (do not paste it into the ticket).
4. Follow `SECURITY.md` for disclosure.
