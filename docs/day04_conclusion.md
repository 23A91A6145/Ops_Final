# Day 4 conclusion — PART_04 inputs, safe extraction, variables, project understanding

Ops can now accept local files and tasks, extract them safely, understand a project, index it locally, and pack only relevant evidence into a token-budgeted context.

## Implemented

- Project profiles: Python, JS/TS, Go, Rust detection; inferred test/lint/build commands; `ops.project.yaml`; `ops init`.
- Variables: CLI → secret store → env → project YAML → global YAML → missing precedence; masked listing; `.env` import dry run; validated names.
- Uploads: JSON base64 transport; extension allow-list; size and archive caps; session sandbox with random IDs; manifest with hashes, sizes, types, and skip reasons.
- Extraction: native text, CSV, JSON, YAML, code, DOCX OOXML, degraded PDF text, image skip; structural chunking with `source=upload`.
- Index: SQLite FTS5 BM25, escaped OR-token queries, safe Python AST and conservative multi-language symbols, incremental hash updates, optional deterministic hash embeddings.
- Context: system rules, task, plan, project, repo map, retrieved chunks, tool outputs, pinned items; dedupe, budget fitting, citations, and untrusted evidence delimiters.
- Task intake: SQLite task records, task files, artifacts, upload blob decoding, project indexing, context artifact, workspace containment, HTTP API, and CLI.

## Acceptance

| Requirement | Result |
|---|---|
| Hostile archive tests pass | zip-slip, symlink TAR, compression bomb, nested archive, and size-limit tests pass |
| `ops init` works on all 3 sample projects | Python lib, JS web app, docs-heavy repo fixtures pass |
| Upload → extract → index → retrieve returns relevant chunks | covered by unit and recorded-task tests |
| Context builder reduces tokens by at least 40% | ten recorded tasks measured 68.2%–81.8% |
| `ops task submit` creates a task with files and returns a task id | covered by service, CLI, and HTTP route tests |
| No secret printed by any command | masking and no-plaintext-on-disk tests pass |

## Token diet

`fixtures/tasks.json` records ten tasks with `expected_evidence`, `token_saving_target`, and `measured_token_saving_pct`. The naive baseline includes the task, project summary, plan summary, and every indexed chunk. The packed context includes only selected blocks under the configured budget. The measured range is 68.2%–81.8%, above the 40% target.

## Verification

- `pytest -q`: 88 passed.
- `ruff check .`: all checks passed.
- `ruff format --check .`: all files formatted.
- `mypy src/ops`: success, no issues in 81 source files.
- `pre-commit run --all-files`: all configured hooks passed with the activated virtual environment.

## Risks and deferred work

- PDF extraction is intentionally degraded; complex PDFs may yield little text.
- DOCX extraction reads only the main OOXML document text and ignores external relationships.
- Multi-language symbols use conservative patterns until tree-sitter is added as an explicit dependency.
- Cost and privacy gates remain placeholders and are scheduled for PART_07.
- Live provider validation, OpenCode dogfooding, and the two-model stall test remain blocked by offline/mock-only choice and missing model inputs.
- No real private-folder list or global variable values were supplied, so synthetic fixtures and conservative defaults were used.

## Next handoff

PART_05 needs `inputs/day05_inputs.md` with 20 labelled example prompts across debug, refactor, boilerplate, tests, docs, architecture, and UI. The router can then use those prompts to test classification and cascade decisions while keeping every decision explainable.

## Suggested commit message

`feat: implement safe inputs, indexing, token diet, and task intake`
