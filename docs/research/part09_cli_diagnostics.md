# PART_09 research — service supervision, CLI polish, updates, and diagnostics

## Sources reviewed

- Python subprocess and signal documentation: https://docs.python.org/3/library/subprocess.html
- GitHub REST releases: https://docs.github.com/en/rest/releases/releases
- GitHub conditional requests: https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api
- shellcheck: https://www.shellcheck.net/
- Ruff, mypy, pytest project documentation as used by the existing repo.

## Managed service

A detached process is enough for a local gateway; a full supervisor is not. The service layer writes JSON metadata with the PID, command, host, port, and start time so `ops stop` can verify `/proc/<pid>/cmdline` before signalling. This avoids killing a recycled PID.

- `start_new_session=True` detaches the child from the terminal.
- Startup polls `/healthz` until the configured timeout.
- `SIGTERM` is tried first; `SIGKILL` is a bounded last resort.
- Port conflicts are checked before launch with a loopback bind probe.
- Logs rotate by size with numbered backups; the CLI tails them without reading unbounded files.
- A stale pid file is reported, not trusted.

## CLI shape

The runtime parser is argparse. The Typer dependency is declared for future work, but adding Typer now would churn every command and break the existing parser tests. The accepted polish items are:

- consistent verbs: `start`, `stop`, `status`, `logs`, `doctor`, `version`, `update`, `completion`, `purge`, `eval`;
- JSON output where automation needs it (`version --json`, `update --json`, `doctor --preview`);
- shell completion generation for bash, zsh, and fish;
- explicit exit codes and short remediation text;
- no secret values in help, output, logs, or bundles.

Completion is generated as static scripts instead of a hidden install command. This keeps the repo readable and lets users inspect the script before sourcing it.

## Update checks

`ops update --check` queries the public GitHub Releases endpoint with no token. Unauthenticated GitHub REST allows 60 requests per hour per IP, so the client:

- sends a descriptive `User-Agent`;
- stores the ETag and release payload in `.ops/update.json`;
- sends `If-None-Match` and treats `304` as "no change";
- fails open with a clear message when offline;
- never downloads or executes an asset silently.

Version information includes the package version, commit, build date, Python version, and platform. Commit and build date come from CI environment variables first, then local git metadata.

## Diagnostics bundle

`ops doctor` is a set of local checks, not a network health dashboard:

Python version, config parse, service/pid state, port availability, keyring availability, disk space, enabled providers, stale or `UNKNOWN` limits, and clock skew.

`--preview` prints the check results and the file list before anything is written. `--bundle` creates a 0600 zip containing a manifest, README, redacted config, doctor output, log tail, service metadata, and versions. Redaction is applied to text and structured data before files enter the archive; prompts, cookies, request bodies, and provider responses are not collected.

The bundle is a support artifact, not telemetry. It is never uploaded automatically.
