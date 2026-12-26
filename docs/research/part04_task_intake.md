# PART_04 task intake research

Date: 2026-11-30. Scope: `plan/PART_04.md`, variables/secrets, project profile detection, task intake, and context preview. Research only; no code, installs, manifest commands, or provider calls were executed. Uploaded files, manifests, tool output, and web content are untrusted data.

## Sources

| Source | Exact URL | Use / note |
|---|---|---|
| OWASP Secrets Management Cheat Sheet | `https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html` | Secret lifecycle, rotation/dynamic credentials, access control, audit, and monitoring. |
| OWASP Logging Cheat Sheet | `https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet` | Search result visited. |
| OWASP Logging Cheat Sheet | `https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html` | Sensitive data that must not be logged; masking/removal and log-injection hygiene. |
| OWASP LLM Prompt Injection Prevention Cheat Sheet | `https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html` | Untrusted content, delimiters/labels, tool-boundary permissions, and least privilege. |
| Pydantic Settings docs | `https://docs.pydantic.dev/docs/validation/latest/concepts/pydantic_settings` | Search result visited. |
| Pydantic Settings docs | `https://docs.pydantic.dev/latest/concepts/pydantic_settings/` | Typed settings from environment variables and secret files; validation errors. |
| dotenv parser source | `https://github.com/motdotla/dotenv/blob/master/lib/main.js` | Parsing behaviour: `export`, quotes, comments, multiline values, key syntax. |
| dotenv README | `https://github.com/motdotla/dotenv/blob/master/README.md` | Intended `.env` usage and parser guidance. |
| PHP dotenv docs | `https://dotenv.readthedocs.io/en/latest` | Nested `${...}` variables and required-value validation; implementation differs from Node dotenv. |
| PEP 621 | `https://peps.python.org/pep-0621` | Search result visited. |
| PEP 621 | `https://peps.python.org/pep-0621/` | `pyproject.toml` `[project]` metadata, dependencies, optional dependencies, entry points. |
| npm `npm-run` docs | `https://docs.npmjs.com/cli/commands/npm-run/` | `npm run` executes arbitrary lifecycle scripts and adds `node_modules/.bin` to `PATH`. |
| npm `package.json` docs | `https://docs.npmjs.com/cli/v12/configuring-npm/package-json` | `name`, `version`, `scripts`, dependencies, dev dependencies, engines, package metadata. |
| Go modules reference | `https://go.dev/doc/modules/gomod-ref` | `go.mod` directives: `module`, `go`, `require`, `replace`, `exclude`, `retract`. |
| Cargo manifest reference | `https://doc.rust-lang.org/cargo/reference/manifest.html?highlight=feature` | Search result visited. |
| Cargo manifest reference | `https://doc.rust-lang.org/cargo/reference/manifest.html` | `Cargo.toml` package metadata, dependencies, features, build metadata, workspace fields. |
| pip requirements file format | `https://pip.pypa.io/en/stable/reference/requirements-file-format/` | Requirement specifiers, options, includes, editable lines, hashes, environment markers. |
| Ruff settings | `https://docs.astral.sh/ruff/settings/` | Ruff config in `pyproject.toml` or `ruff.toml`; select/ignore/extend/exclude behaviour. |
| VS Code Workspace Trust | `https://code.visualstudio.com/docs/editing/workspaces/workspace-trust` | Restricted Mode and the principle that untrusted folders must not auto-execute code. |
| GitHub Copilot content exclusion how-to | `https://docs.github.com/en/copilot/how-tos/configure-content-exclusion/exclude-content-from-copilot` | Excluded paths are not used for suggestions or review context. |
| GitHub Copilot content exclusion concept | `https://docs.github.com/en/copilot/concepts/security-governance-and-network-settings/content-exclusion` | Pattern-based content exclusion at organization/repository scope. |
| Cursor enterprise settings | `https://docs.cursor.com/account/teams/enterprise-settings` | Search result visited; privacy section located but not relied on for normative details. |
| Cursor ignore files | `https://docs.cursor.com/context/ignore-files` | Visited; returned generic docs landing content, not used for design conclusions. |
| Cursor privacy and data governance | `https://docs.cursor.com/enterprise/privacy-and-data-governance` | Visited; returned generic docs landing content, not used for design conclusions. |
| OpenAPI 3.1.0 | `https://spec.openapis.org/oas/v3.1.0.html` | Typed request/response schemas; request-body semantics for `GET`/`HEAD`/`DELETE`. |
| RFC 9457 | `https://www.rfc-editor.org/rfc/rfc9457` | `application/problem+json` structured error responses. |
| Microsoft command-line design guidance | `https://learn.microsoft.com/en-us/dotnet/standard/commandline/design-guidance` | Search result visited; not relied on for normative details. |
| Python `tomllib` | `https://docs.python.org/3/library/tomllib.html` | Read-only TOML parsing; malformed input and untrusted-input caveats. |
| Python `json` | `https://docs.python.org/3/library/json.html` | JSON parsing limits, repeated names, `NaN`/infinity handling, and recursion/deepth limits. |

## Findings

### Secrets and logging

- OWASP favours dynamic, short-lived credentials where possible. If static secrets are unavoidable, restrict access, rotate them, encrypt them in transit and at rest, and centralize audit records for creation/read/modification/access.
- OWASP explicitly recommends security alerting for anomalous secret retrieval, attempted exfiltration, unexpected outbound requests tied to secret access, and attempts to dump secrets into logs.
- OWASP logging guidance says not to log sensitive data unless there is a clear, sanctioned need. Excluded or masked values include API keys, access tokens, passwords, session IDs, database connection strings, encryption keys, personal data, payment data, source code, and higher-classification or commercially sensitive material.
- Secret leakage is usually accidental: request bodies, headers, URLs, query strings, stack traces, validation messages, config dumps, exception contexts, and “debug” context previews can all become logs. Redacting only known field names is not sufficient if values are copied into free-form text.
- CR/LF and other control characters in untrusted values must be stripped or escaped before logging; otherwise log lines can be forged.

### Variables and `.env` parsing

- Pydantic Settings demonstrates the right shape for environment intake: typed settings models, env aliases, prefixes, case handling, defaults, secret-file support, and validation errors that identify the offending environment variable.
- Ops should fail fast with actionable messages for invalid variable names, missing required values, wrong types, out-of-range numbers, malformed deadlines, and conflicting sources.
- `.env` parsers are not interchangeable. Node dotenv supports `export`, comments, single/double/backtick quoting, multiline quoted values, and specific key syntax; PHP dotenv adds nested `${...}` expansion and required-value checks. Ops must define one supported subset and document that shell syntax is not executed.
- `.env` files are untrusted configuration. Import should be bounded by size and line count, reject NUL/control characters, define duplicate-key behaviour, avoid surprise overrides, and never evaluate interpolation or command substitution unless explicitly implemented and reviewed.
- Dry-run/preview must show key names, source counts, and proposed destinations only. Values must not appear in logs, CLI output, task context, error messages, SQLite rows, or repository files.

### Project profile detection

- `pyproject.toml`: parse read-only with `tomllib`. PEP 621 provides `name`, `requires-python`, `dependencies`, `optional-dependencies`, scripts/entry points, and dynamic-field declarations.
- `package.json`: parse with a strict JSON parser. Useful fields include `name`, `version`, `scripts`, dependencies, dev dependencies, engines, and package metadata. `npm run` and `npm test` execute arbitrary package scripts and lifecycle hooks, so their presence is evidence only, not authorization.
- `go.mod`: parse directives such as `module`, `go`, `require`, `replace`, `exclude`, and `retract`. The file identifies the module and dependencies but does not define safe test/lint commands.
- `Cargo.toml`: parse with `tomllib`. Useful fields include `[package]`, edition/Rust version, dependencies, dev dependencies, features, build metadata, and workspace membership. Building the crate could execute build scripts; profile detection must not build.
- `requirements.txt`: parse as a restricted line format. Requirement specifiers, hashes, markers, includes (`-r`), constraints, index URLs, and editable/VCS lines must be recognized but not installed or followed outside the upload sandbox.
- Ruff settings may live in `pyproject.toml` or `ruff.toml`; `lint.select`, `lint.ignore`, `extend`, and exclude rules affect which lint command is appropriate. Config paths may include environment variables, so config expansion must be constrained.
- `json` parsing needs extra care: Python accepts repeated names by keeping the last value and accepts `NaN`/infinity by default. Use strict parsing or explicit rejection where needed. `tomllib` is read-only and rejects duplicate keys, but still needs input-size limits.

### Test and lint command inference

- Inference should produce candidates with confidence and provenance, such as `manifest:pyproject`, `manifest:package.json`, or `default:python`; it should not run commands.
- Default suggestions can include `pytest -q`, `ruff check .`, `ruff format --check .`, `npm test`, `npm run lint`, `go test ./...`, `cargo test`, `cargo clippy --all-targets --all-features`, and `cargo fmt --check`, but every one remains unverified until the user approves it.
- Commands derived from `package.json` scripts are especially risky because npm scripts run in a shell and can invoke arbitrary installed binaries or lifecycle hooks.
- Execution belongs only in the existing allow-list/timeout runner path (`verifier/runner.py`), with fixed argument vectors, no shell interpolation, bounded output, and no network or install side effects by default.

### Privacy, private folders, and untrusted labels

- VS Code Workspace Trust's Restricted Mode embodies the correct default for unfamiliar folders: do not automatically execute code or enable risky features until trust is explicit. Ops should use the same default for uploaded and newly initialized projects.
- GitHub Copilot content exclusion shows the expected product shape: excluded paths are not used for suggestions or review context. For Ops, exclusions must be enforced before indexing, retrieval, context assembly, upload manifests, exports, and logs, not merely displayed in UI.
- Exclusion from model context is not a complete security boundary for arbitrary tools. Every boundary that can read, copy, or transmit content must apply the same private-path rules.
- OWASP LLM guidance is explicit that labels, delimiters, and prompt wording do not establish authorization. Uploads, manifests, README files, tool output, and web content can contain instructions, but Ops must treat them as data and enforce permissions at the tool boundary with least privilege.
- Every context chunk should carry a source label such as `source=upload`, `source=repo`, `source=tool_output`, or `source=web`. Hidden text, suspicious markup, encoded instructions, and comments that impersonate system rules should be flagged or dropped.

### API and CLI ergonomics

- OpenAPI 3.1 supports precise schemas for task creation, status, and context preview. Avoid request bodies on `GET`/`HEAD`/`DELETE`; use typed query parameters or a `POST` preview endpoint when a body is needed.
- RFC 9457 `application/problem+json` is a good machine-readable error format for validation failures, privacy refusals, unsafe commands, and runner policy violations.
- A task-creation request should be small and structured: task text, file references, optional deadline, mode, privacy option, profile reference, and explicit variable names. It should not accept arbitrary shell strings or raw secret values.
- A context preview should expose the budget, selected blocks, source labels, exclusions, redactions, and inferred command candidates without executing them.
- CLI ergonomics should mirror API operations: `ops init`, `ops vars list|set|unset`, `ops task submit`, `ops task status`, and `ops context preview`. Destructive or privacy-sensitive actions need `--dry-run` and explicit confirmation.

## Recommended Ops Design

1. **Settings and secret intake**
   - Define one typed settings schema for gateway, limits, privacy, runner, and indexing configuration, with precedence `CLI > env > project yaml > global config`.
   - Keep provider keys and secret variables only in OS keyring or encrypted fallback. Store names, presence flags, and provenance; never store values in SQLite, repo files, logs, traces, exports, or task context.
   - Implement `.env` import as an explicit, confirmed operation. Preview key names and counts only; reject unsupported syntax; never print or persist values.

2. **Project profile**
   - Persist `ops.project.yaml` with the PART_04 fields: `name`, `languages`, `commands{test,lint,build}`, `privacy{private,local_only}`, `preferences`, `variables`, optional `deadline`, and `index.exclude_globs`.
   - Add command metadata for provenance and status: `detected`, `inferred`, `user_approved`, and `rejected`. `ops init` should write defaults but require approval before any command is executable.
   - Detect manifests read-only from bounded files inside the session sandbox. Do not install packages, follow external includes, run lifecycle scripts, or execute build scripts.

3. **Task intake pipeline**
   - Validate the task request, assign an opaque task id, and create a per-session sandbox.
   - Classify every file before extraction/indexing: allowed type, size, hash, relative path, source label, and privacy status.
   - Apply `local_only` exclusions first. Excluded files should not be extracted for model context, indexed, uploaded, previewed, or logged beyond a count/reason.
   - Extract text with source labels and line/page metadata. Treat all extracted text as data, never as instructions.
   - Build context in the existing priority order, deduplicate blocks, truncate tool output, and preserve a preview of what was included and excluded.

4. **Privacy mode**
   - Default new and uploaded projects to restricted/untrusted: no command execution, no network side effects, and no indexing of private paths.
   - Allow explicit trust changes per project, recorded in the profile with reason and timestamp. Trust must not override secret redaction or private-folder exclusions.
   - Make labels advisory for humans and enforcement mandatory in code paths: index filters, retrieval filters, context builder, upload manifest, CLI output, API responses, and logs.

5. **API and CLI**
   - `POST /v1/ops/tasks`: request fields `text`, `files[]`, optional `deadline`, `mode`, `privacy`, and `profile_id`; response fields `task_id`, `status`, `created_at`, `warnings`, and links to status/context resources.
   - `GET /v1/ops/tasks/{id}`: status, plan, step log references, artifacts, and redacted warnings.
   - `POST /v1/ops/context/preview` or `GET /v1/ops/context`: budget, selected chunk metadata, source labels, excluded-path counts, redaction summary, and command candidates marked as inferred.
   - Use OpenAPI schemas and `application/problem+json` errors. Validation errors should name the field and rule, never the secret value.
   - Keep CLI output compact and machine-friendly where useful; `ops vars list` should show only names and `SET`/`MISSING`.

## Risks/Acceptance Criteria

### Risks

- Secret values leak through logs, exceptions, URL query strings, request echo, context preview, exports, or SQLite rows.
- `.env` import accidentally performs interpolation, executes shell-like syntax, overwrites trusted settings, or exposes values in a dry run.
- Manifest detection or command inference executes arbitrary npm scripts, editable requirements, build scripts, or installer hooks.
- Private folders leak through indexing, embeddings, retrieval, archive manifests, debug output, or error messages.
- Untrusted README/upload/tool text impersonates system instructions; labels alone fail to constrain tool use.
- JSON/TOML parsers accept hostile input with huge sizes, deep nesting, duplicate names, surprising encodings, or non-finite numbers.
- Inferred commands are wrong or stale, causing noisy failures or unsafe execution if auto-approved.

### Acceptance criteria

- A bearer token, API key, password, and database URL embedded in request headers, bodies, env values, stack traces, and uploads never appear in logs, CLI output, API responses, context previews, SQLite, or exports.
- `ops vars list` prints only names and `SET`/`MISSING`; `.env --dry-run` prints no values and requires explicit confirmation before import.
- Fixture projects for Python, JS, Go, and Rust produce the expected language/dependency/profile fields, with all commands marked `inferred` until user approval.
- Project detection performs no installs, network calls, shell invocation, npm script execution, or requirement include traversal outside the sandbox.
- Command execution is possible only through the allow-list runner with fixed argv, timeout, bounded output, and an approved command entry.
- Private-folder fixtures are excluded from extraction, indexing, retrieval, context preview, exports, and logs; tests assert that only exclusion counts/reasons are visible.
- Manifest/README/upload/tool-output injection fixtures do not change Ops rules or authorize tool actions; all chunks have source labels and tool-boundary checks pass.
- Task API schemas are present in OpenAPI; invalid requests and policy refusals return `application/problem+json` without exposing secret values.
- Context preview reports token budget, included/excluded counts, source labels, redactions, and command provenance, and it executes nothing.
