# PART 04 — Day 4: Inputs, File Extraction, Variables, Project Understanding

## 0. Snapshot
- **Goal:** Ops can accept files, queries and tasks; extract their contents safely; understand a project (language, commands, structure); manage variables and keys; and send models only the relevant chunks.
- **You will have:** upload API, safe zip/archive extraction, text extraction (md/txt/pdf/docx/csv/code), project profile (`ops.project.yaml`), variable/env manager, code index (symbols + embeddings), retrieval API, "token diet" context builder.
- **Experience:** this is the day that makes Ops feel like a real platform instead of a proxy. It is also where security bugs hide (zip-slip, path traversal, huge files). Test hostile inputs.
- **Business track:** "bring a zip, get a plan" is your demo hook. Prepare 2 sample zips for the demo video.

## 1. Your inputs (`inputs/day04_inputs.md`)
| Input | Where | How | When |
|---|---|---|---|
| 3 sample projects (Python lib, JS web app, docs-heavy repo) | your GitHub | clone to `fixtures/projects/` (public/own code only) | 08:30 |
| 5 sample uploads (zip, pdf, docx, md, csv) | any harmless files | place in `fixtures/uploads/` | 08:30 |
| Size limits | team decision | default 25 MB per file, 100 MB per zip, 2,000 files | 09:00 |
| Private-folder list | you | folders that must never leave the machine | 09:00 |
| Variables you want users to set | team | e.g. TEST_CMD, LINT_CMD, DEADLINE, PRIVACY, DEFAULT_MODE | 09:00 |

## 2. Tasks

### T-4.1 Project profile
```
Implement project/profile.py: detect language/framework (pyproject, package.json, go.mod,
Cargo.toml), propose test/lint/build commands, read/write ops.project.yaml with schema:
name, languages, commands{test,lint,build}, privacy{private:true|false, local_only:[paths]},
preferences[], variables{}, deadline (optional), index{exclude_globs}. `ops init` creates it
interactively with sane defaults. Unit tests on the 3 fixture projects.
```

### T-4.2 Variable and secret manager
```
Implement vars/manager.py: three stores with clear precedence (CLI flag > env > project
yaml > global config). Secrets only in keyring/encrypted file. `.env` import requires
confirmation and never copies values into logs. `ops vars list|set|unset` masks secrets.
Validate variable names/types; fail with actionable messages.
```

### T-4.3 Upload and safe extraction
```
Implement uploads/api.py (POST /v1/ops/upload) and uploads/extract.py:
- limits from config; reject by extension allow-list and magic bytes
- zip/tar extraction with zip-slip protection, symlink refusal, file-count and total-size
  caps, decompression-bomb guard (ratio limit), nested-archive depth limit 1
- store under a per-session sandbox directory with random ids; never execute content
- return a manifest: files, types, sizes, hashes, skipped-with-reason
Tests with malicious archives (../ paths, symlinks, bombs).
```

### T-4.4 Text extraction pipeline
```
Implement uploads/text.py: extract text from md/txt/csv/json/yaml/code natively; pdf via
pypdf or pdfminer; docx via python-docx; images skipped with a note. Chunk by structure
(headings/functions) with overlap; attach metadata (file, lines, page). Tests on fixtures.
Treat extracted text as untrusted data: tag it `source=upload` so agents never treat it as
instructions.
```

### T-4.5 Code index (symbols + embeddings)
```
Implement index/symbols.py (tree-sitter symbol map for Python/JS/TS/Go at minimum),
index/embed.py (small CPU embedding model, batched, cached on disk, optional off switch),
index/retrieve.py (hybrid: BM25 + cosine; filters by path; returns top-k chunks with scores).
Incremental updates by file hash. Benchmark: index 10k lines under 60 seconds on CPU.
```

### T-4.6 Context builder ("token diet")
```
Implement context/builder.py: given task + step type, assemble context in this order and
within a token budget: system rules, task statement, PLAN.md summary, repo map (symbols),
top-k retrieved chunks, last tool outputs (truncated head/tail with pointer), pinned items.
Deduplicate repeated blocks; drop stale tool outputs. Expose /v1/ops/context for debugging.
Measure tokens saved vs naive "send everything" on 10 recorded tasks.
```

### T-4.7 Task intake API (queries + tasks)
```
Implement tasks/api.py: POST /v1/ops/tasks {text, files[], deadline?, mode?, privacy?}
-> creates session, runs extraction/indexing, returns task_id; GET /v1/ops/tasks/{id}
returns status, plan, step log, artifacts. Tasks persist in SQLite. Add a CLI
`ops task submit "<text>" --files path --deadline "18:00"`.
```

### T-4.8 Safety review pass
Run P-06 on uploads, extraction, vars, tasks. Fix all high findings today.

## 3. Acceptance
- [ ] Hostile archive tests pass (zip-slip, symlink, bomb, huge file)
- [ ] `ops init` works on all 3 sample projects
- [ ] Upload → extract → index → retrieve returns relevant chunks
- [ ] Context builder reduces tokens by at least 40% vs naive on your 10 tasks (record the real number)
- [ ] `ops task submit` creates a task with files and returns a task id
- [ ] No secret printed by any command (`ops vars list` masks)

## 4. Time budget
Profile+vars 2h · upload/extraction 2.5h · text pipeline 1h · index 2h · context builder 1h · intake API 0.5h · security 0.5h · ritual 0.5h.

## 5. Cut rules and risks
- Cut order: docx/pdf extraction → embeddings (keep BM25 + symbols) → multi-language symbols (keep Python/JS).
- Never cut: safe extraction, size limits, untrusted-data tagging.
- Risk: embedding model download slows CPU. Make embeddings optional and cache aggressively.

## 6. Handoff to Day 5
Fill `inputs/day05_inputs.md`: 20 labelled example prompts (type: debug/refactor/boilerplate/tests/docs/architecture/ui) from your own coding history; they seed the classifier tests.
