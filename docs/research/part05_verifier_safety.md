# PART_05 verifier and safety research

Date: 2026-12-01. Research only; no code, tests, docs, logs, or inputs outside this file were changed.

## Verified sources

| Topic | URL | Use |
|---|---|---|
| `subprocess`: argv sequences, `cwd`, `env`, `shell=True` risk, process groups, timeout, bounded reads caveat | https://docs.python.org/3.12/library/subprocess.html#security-considerations | Runner design. |
| `Path.resolve()`, `relative_to()` symlink/`..` caveat | https://docs.python.org/3.12/library/pathlib.html#pathlib.Path.resolve | Cwd/path confinement. |
| `os.environ` construction/mutation semantics | https://docs.python.org/3.12/library/os.html#os.environ | Env scrubbing rationale. |
| pytest exit codes 0–6 | https://docs.pytest.org/en/stable/reference/exit-codes.html | `parse_pytest`. |
| Jest CLI `--json`, `--outputFile`, `--ci`, `--runInBand`, `--seed` | https://jestjs.io/docs/cli | `parse_jest` invocation. |
| Jest config/JSON result surface (`testResultsProcessor`) | https://jestjs.io/docs/configuration#testresultsprocessor-string | Defensive JSON parsing. |
| Ruff `output-format` values incl. `json`/`junit` | https://docs.astral.sh/ruff/settings/#output-format | `parse_ruff`. |
| ESLint CLI `-f json`, `--max-warnings`, `--exit-on-fatal-error`, exit codes | https://eslint.org/docs/latest/use/command-line-interface | `parse_eslint`. |
| TypeScript `tsc` CLI `--noEmit`, `--pretty`, `--project` | https://www.typescriptlang.org/docs/handbook/compiler-options.html | `parse_tsc`. |
| Command injection / PATH hijack examples | https://owasp.org/www-community/attacks/Command_Injection | Threat model. |
| Path traversal: `../`, absolute paths, encoding, normalization | https://owasp.org/www-community/attacks/Path_Traversal | Path validation. |
| Logging: mask/remove sensitive data before logs | https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html | Safe observability. |

Local anchors: `AGENTS.md:17-31,42-52`; `SPEC.md:34-52,54-65,67-132,150,194-218`; `PLAN.md:107-117`; `docs/research/part05_routing.md:20-30,129-139`; `src/ops/verifier/runner.py:1`; `src/ops/verifier/parsers.py:1`; `src/ops/router/explain.py:12-48`; `src/ops/gateway/routes.py:321-500`; `src/ops/cli/main.py:23-150,494-520`; `src/ops/config.py:14-229`; `src/ops/project/profile.py:69-102,134-195`.

## Project constraints (non-negotiable)

- Python 3.12 target, stdlib first; no new dependencies. Existing pydantic/YAML/SQLite remain acceptable because already in use.
- Process execution only through `src/ops/verifier/runner.py`; never `os.system`, `shell=True`, `Popen("...")`, or subprocess calls in gateway/CLI/parsers.
- Commands come only from project profiles (`ops.project.yaml`) or operator config/CLI flags. Never from uploads, prompts, model output, tool output, or web content.
- Default gateway binds `127.0.0.1`; non-loopback requires password (`AGENTS.md:50`). Verification routes inherit the same gate.
- Keys never logged, printed, written to SQLite/files, embedded in env, or returned by APIs. Use OS keyring/encrypted store only.
- Unit tests are offline/mock only: monkeypatch `Popen`, use fixture output strings, no real provider/network/tool execution.
- Every verification attempt writes an explain/audit record; no prompt text, secret values, or raw command output in that record.
- `mode.local_only`, `mode.free_only`, `privacy.allow_feedback_models=false`, and user pins remain router concerns; verifier must not weaken them.

## Threat model and invariants

1. Command injection: shell metacharacters, `&&`, `;`, pipes, globbing, `$VAR`, backticks, newlines, and NUL bytes must never reach a shell. `shell=False` plus argv lists; reject suspicious tokens anyway.
2. Executable hijack: inherited `PATH` could select `pytest`/`node` from an attacker-controlled directory. Resolve executables from a pinned path under operator config; prefer absolute paths or `sys.executable -m <module>`.
3. Package-manager scripts: `npm test`/`npx ...` can invoke shell scripts or fetch packages. Do not execute them as-is; map JS checks to direct local binaries such as `node node_modules/jest/bin/jest.js --ci --runInBand --json` or `node node_modules/typescript/bin/tsc --noEmit --pretty false` only when the resolved path is inside the project root. `npm install`, `npx` downloads, and script hooks are forbidden.
4. Path traversal/symlink escape: `root/../../etc`, absolute paths, Windows drive/UNC paths, NUL bytes, and symlinks resolving outside the root must fail closed. Use `Path.resolve()` then `is_relative_to(root)`; `relative_to`/`is_relative_to` alone are lexical and insufficient (`pathlib` docs).
5. Untrusted content: uploaded filenames, extracted snippets, model diffs, and test output are data/evidence only. Never build argv from them; never interpret strings like `pytest ...` found in uploads.
6. Resource abuse: infinite tests, output floods, forks, and child processes. Use timeout, output caps, `stdin=DEVNULL`, `close_fds=True`, POSIX process-group kill; verifier is risk reduction, not an OS sandbox (true isolation UNKNOWN/out of scope).
7. Secret leakage: child env and tool output can contain keys. Deny inherited env by default; redact outputs; store counts/codes/hashes, not raw logs.

## `src/ops/verifier/runner.py` design

Suggested dataclasses:

```python
@dataclass(frozen=True)
class VerifierConfig:
    enabled: bool
    allowed_roots: tuple[Path, ...]
    executable_allowlist: dict[str, Path]
    pinned_path: tuple[Path, ...]
    env_allowlist: dict[str, str]
    timeout_seconds: float
    total_timeout_seconds: float
    max_output_bytes: int
    max_lines: int
    max_line_chars: int
    max_diagnostics: int


@dataclass(frozen=True)
class CommandSpec:
    check: str
    executable_key: str
    argv: tuple[str, ...]


@dataclass(frozen=True)
class CommandResult:
    check: str
    status: str  # pass | fail | timeout | blocked | parse_error
    returncode: int | None
    duration_ms: int
    output_prefix: str
    output_sha256: str
    output_bytes_seen: int
    output_bytes_kept: int
    truncated: bool
    killed: bool
    reason_codes: tuple[str, ...]


@dataclass(frozen=True)
class VerificationReport:
    verification_id: str
    request_id: str
    task_id: str | None
    root_hash: str
    decision: str  # pass | fail | blocked | unknown
    ok: bool
    checks: tuple[CommandResult, ...]
    summary: dict[str, Any]
    reason_codes: tuple[str, ...]
    started_at: str
    duration_ms: int
```

Suggested functions:

- `load_verifier_config(config: AppConfig) -> VerifierConfig` from `ops.yaml`; no hardcoded tools/limits except structural defaults.
- `commands_from_profile(profile: ProjectProfile, config: VerifierConfig) -> dict[str, CommandSpec]`; support structured argv in profile first. If legacy string commands from `profile.commands` are accepted, tokenize with `shlex.split` only from trusted config, reject NUL/CR/LF/shell metacharacters, and still require an allow-listed executable key.
- `resolve_project_root(requested: str | Path, allowed_roots: tuple[Path, ...], tasks: Any) -> Path`; prefer task/session IDs from local store; resolve and require containment.
- `scrub_env(config: VerifierConfig) -> dict[str, str]`; build a fresh dict, never copy `os.environ`. Include only `PATH` (pinned), `HOME`/`TMPDIR` inside an allowed private dir, `CI=1`, `NO_COLOR=1`, `LC_ALL=C.UTF-8`, `PYTHONIOENCODING=utf-8`, `PYTHONDONTWRITEBYTECODE=1`. Remove proxies and any key resembling `*KEY*`, `*TOKEN*`, `*SECRET*`, `*PASSWORD*`, `*CREDENTIAL*`, `*AUTH*`, `AWS_*`, `GH_*`, `HF_*`, `OPENAI_*`.
- `validate_argv(argv: Sequence[str], root: Path, config: VerifierConfig) -> None`; reject NUL/newlines, shell metacharacters, absolute/UNC/drive paths, and any resolved path outside `root`.
- `run_command(spec, root, config) -> CommandResult`; `Popen` with `argv`, `shell=False`, `cwd=root`, `env=scrub_env(...)`, `stdin=DEVNULL`, `stdout=PIPE`, `stderr=STDOUT`, `close_fds=True`, POSIX `start_new_session=True`/`process_group=0`; reader thread drains pipe continuously and keeps only the first `max_output_bytes`/`max_lines` with truncation metadata; on timeout kill process group (`os.killpg`) or `proc.kill()` on Windows best-effort, then join reader.
- `run_checks(checks, profile, root, config) -> VerificationReport`; sequential by default, honors per-command and total deadlines, fail closed with `blocked` reason on invalid config/path/executable.
- `decision_from_results(results) -> tuple[str, bool, tuple[str, ...]]`; `blocked`/`timeout`/`parse_error` is not `pass`; unknown parsers never become pass.

Do not use `subprocess.run(capture_output=True)` for verifier output: docs warn `communicate()` buffers in memory.

## `src/ops/verifier/parsers.py` design

Suggested dataclasses: `Diagnostic(severity, code, path, line, column, message_hash)`, `CheckSummary(tool, status, counts, diagnostics, parse_reason_codes, output_sha256)`, `ParseContext(root, redactor)`.

All parsers are pure functions over already-capped text plus exit code; return `parse_error` rather than guessing on malformed/unknown output. Store only counts, stable codes, root-relative paths, and `message_hash` (or bounded redacted snippets if explicitly configured).

| Parser | Invocation shape | Parse rules |
|---|---|---|
| `parse_pytest(output, returncode)` | `pytest -q` or `python -m pytest -q` | Exit codes: 0 pass; 1 tests failed; 2 interrupted; 3 internal; 4 usage; 5 no tests; 6 max warnings. Parse final `N passed/failed/error/skipped/xfailed...` summary and `FAILED path::test` lines; cap diagnostic count. |
| `parse_jest(output, returncode, stderr)` | `jest --ci --runInBand --json [--outputFile <inside-root>]` | `--json` sends non-JSON messages to stderr; parse `success`, `numTotalTests`, `numPassedTests`, `numFailedTests`, `numPendingTests`, `testResults[].assertionResults[]`. Exact JSON fields vary by Jest version: UNKNOWN; tolerate missing fields and set `parse_error` if required counts absent. |
| `parse_ruff(output, returncode)` | `ruff check --output-format=json .`, `ruff format --check --output-format=json .` | JSON diagnostics allowed by official docs; parse list length/codes/paths defensively. Exact schema across Ruff versions UNKNOWN; count diagnostics and preserve bounded codes only. |
| `parse_eslint(output, returncode)` | `eslint -f json .` or `node <root>/node_modules/eslint/bin/eslint.js -f json .` | Parse JSON array `errorCount`, `warningCount`, `messages[].ruleId/severity/line/column`; 0 pass, 1 lint errors, 2 fatal/config/internal with `--exit-on-fatal-error`. Treat `--max-warnings` breaches as fail. |
| `parse_tsc(output, returncode)` | `tsc --noEmit --pretty false` or `node <root>/node_modules/typescript/bin/tsc --noEmit --pretty false` | Parse `path(line,col): error TSxxxx: message`; 0 pass, nonzero fail. Official tsc docs confirm flags; exact exit-code taxonomy UNKNOWN, so do not invent codes. |

`redact(text, secrets, root)` must replace known secret values, mask credential-like patterns, convert root-relative paths to safe relative strings, and emit `<outside-root>` for anything else. Raw output is never returned to the dashboard by default.

## Explain, audit, and dashboard API

- Extend `src/ops/router/explain.py` with `VerificationAudit.record(report) -> dict[str, Any]` writing one JSON object per line to `storage.verification_log` (suggested default `.ops/verification.jsonl`) and mirroring core fields to the `verification_results` table in `SPEC.md:202`. Reuse `DecisionLog` style (`sort_keys=True`, UTC ISO timestamps).
- `VerificationDecision.as_dict()` is the dashboard contract. Fields: `verification_id`, `request_id`, `task_id`, `root_hash`, `decision`, `ok`, `reason_codes`, `checks[{check,status,returncode,duration_ms,counts,output_sha256,truncated,killed}]`, `summary`, `started_at`, `duration_ms`, `explain_id`. No prompts, keys, env values, absolute paths, raw argv, or raw output.
- Gateway routes in `src/ops/gateway/routes.py`:
  - `POST /v1/ops/verify` body `{task_id | session_id | root_id, checks?: [allow-listed names]}`; reject `command`, `argv`, `shell`, and arbitrary `project_root` fields.
  - `GET /v1/ops/verify/{verification_id}` returns the dashboard decision record.
  - `GET /v1/ops/explain/{trace_or_verification_id}` merges routing explain (`DecisionLog`) and verifier audit without secrets.
  - Include `x-request-id` and `x-ops-verification` headers; reuse OpenAI-compatible errors for invalid check names.
- CLI in `src/ops/cli/main.py`: add `ops verify --task-id ID --check test,lint,types` and `ops explain ID`; flags select allow-listed checks only, never free-form commands. `--json` prints the dashboard-safe record.

## Concrete tests (offline/mock only)

1. `test_allowlist_rejects_unknown_executable`, `test_no_shell_true_anywhere`, `test_env_has_no_secret_keys`, `test_pinned_path_used`.
2. Fake `Popen` emits `; touch /tmp/pwned`, `$(id)`, backticks, NUL/newline in profile commands; assert `blocked` and no process creation.
3. Symlink and `..`/absolute/UNC/drive path escapes root; assert `blocked:path_outside_root`.
4. Fake command writes > cap and sleeps; assert reader drained, `truncated=true`, `output_bytes_kept <= cap`, timeout kills group, no hang.
5. Parser fixture tests for each tool: pass/fail/malformed/empty output, caps, secret strings in output redacted, paths relativized.
6. `VerificationAudit.record` writes JSONL with no key names/values, no prompt text, no raw output; SQLite mirror has same safe fields.
7. Gateway tests with fixture config/session: check-name allow-list, no command field accepted, 404 unknown id, 400 invalid check, non-loopback password gate unchanged.
8. CLI tests assert no `--command`/`--shell` flags and JSON output equals dashboard schema.
9. Seeded cascade/bandit test treats verifier `blocked`/`timeout` as failure and writes explain; no provider/network calls.

## Observability: safe fields only

Safe: UTC timestamp, `request_id`, `task_id`, `verification_id`, `explain_id`, `root_hash`, `project_name` (config label), `check`, `executable_key`, `argv_hash`/`argv_length`, `config_hash`, `profile_hash`, `exit_code`, `status`, `decision`, `reason_codes`, `duration_ms`, `timeout_ms`, output bytes seen/kept, `truncated`, `killed`, parser name/version label, counts (passed/failed/errors/warnings), `output_sha256`.

Never log/export: API keys/tokens/passwords, env values, raw argv from uploads, prompts/model text, full tool output, absolute host paths, keyring paths, upload filenames/content, auth headers, or SQLite exports containing secrets.

## Rollout gates

1. Config gate: verifier disabled until `allowed_roots`, `executable_allowlist`, `pinned_path`, timeouts, and caps are present; unsupported JS script commands fail closed.
2. Unit gate: all tests above pass with `pytest -q`, `ruff check .`, `ruff format --check .`, `mypy src/ops`; no new deps.
3. Shadow mode: run verifier, write audit, but do not gate cascade/bandit rewards; compare false pass/fail on fixtures and local mock tasks only.
4. Advisory mode: show decision in dashboard/CLI; still allow human override; confirm no secret appears in logs/exports.
5. Enforce mode: only after allow-list review, timeout kill tests, output-cap tests, and 127.0.0.1 default verified; non-loopback remains password-gated.
6. Ongoing: version config/profile hashes when tools change; re-run parser fixtures after tool upgrades; keep L3/paid and live calls disabled for these tests.

## UNKNOWN / open decisions

- Exact allow-listed tool/version matrix for day05 inputs is UNKNOWN; keep it config-driven, not hardcoded.
- Real OS isolation (chroot/seccomp/container/user namespace) is UNKNOWN and not part of Python stdlib runner; document as not a sandbox.
- Windows process-tree kill and command tokenization behavior is UNKNOWN; roll out Linux first and mark Windows best-effort.
- Ruff/Jest JSON field stability and tsc exit-code taxonomy are UNKNOWN across versions; parsers must fail closed and preserve hashes/counts only.
