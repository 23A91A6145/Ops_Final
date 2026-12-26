# Day 4 inputs

Date: 2026-11-30.

## Decisions already supplied

- Product: Ops / Adaptive Model Optimizer.
- Deployment: local-only hard constraint by default.
- Network behavior: offline/mock only for implementation and tests.
- Accuracy priority: no deadline supplied; routing keeps accuracy first.
- Provider keys: none supplied; never store secrets in the repo.
- Data Hub: manual/offline by default.
- Hardware/OS target: Ubuntu laptop, 16 GB RAM, 512 GB storage.

## Defaults adopted for PART_04

| Input | Default | Reason |
|---|---|---|
| Per-file upload cap | 25 MiB | Plan default; interpreted as MiB for predictable limits. |
| Archive upload cap | 100 MiB compressed | Plan default. |
| Total extracted cap | 250 MiB | Bounded decompression with headroom for one archive. |
| Extracted files cap | 2,000 files | Plan default. |
| Nested archive depth | Top-level archive only | Nested archives are skipped with a manifest reason. |
| Compression ratio cap | 100x | Reject obvious bombs before disk exhaustion. |
| Extracted text cap | 1,000,000 characters | Bound parser and index work. |
| Private folders | `.ops/`, `.env*`, `secrets/`, `keys/`, `**/.git/` | Conservative local-first defaults. |
| Variables | `TEST_CMD`, `LINT_CMD`, `DEADLINE`, `PRIVACY`, `DEFAULT_MODE` | Plan examples; all inferred values are proposals, not executed. |
| Commands | Inferred only | Commands require explicit approval before any runner execution. |
| Embeddings | Disabled | No model download in offline default; deterministic local hash vectors are opt-in. |
| Retrieval | SQLite FTS5 BM25 | Deterministic, local, inspectable, no service dependency. |
| Upload transport | JSON with base64 file bytes | Avoids adding `python-multipart`; suitable for a local-only API. |

## Sample fixtures to generate locally

- `fixtures/projects/python_lib/`: Python package with `pyproject.toml`, source, tests, README.
- `fixtures/projects/js_web_app/`: `package.json`, small JS app, tests, README.
- `fixtures/projects/docs_heavy/`: Markdown docs, CSV, JSON, code snippets.
- `fixtures/uploads/`: `.zip`, `.pdf`, `.docx`, `.md`, `.csv`, plus hostile zip fixtures generated in tests.
- `fixtures/tasks.json`: ten recorded representative tasks for token-diet measurement.

## Generated fixtures and measured result

- `fixtures/projects/python_lib/`, `fixtures/projects/js_web_app/`, and `fixtures/projects/docs_heavy/` were generated locally.
- `fixtures/uploads/` contains `sample_bundle.zip`, `hostile_paths.zip`, `sample.pdf`, `sample.docx`, `sample.md`, `sample.csv`, and `sample.py`.
- `fixtures/tasks.json` records ten representative tasks with expected evidence, a 40% savings target, and measured savings from 68.2% to 81.8%.
- The measured baseline is the naive context containing the task, project summary, plan summary, and every indexed chunk.

## Still unknown

- User's actual private-folder list beyond conservative defaults.
- User's preferred global variable values.
- Deadline value; omitted means accuracy first.
- Real project fixtures from the user's GitHub; synthetic public-domain fixtures are generated instead.

## Safety decisions

- Uploaded files, archive members, manifests, tool output, and repository text are untrusted data.
- Never execute commands found inside uploads or project manifests.
- Never log raw upload text, API keys, secret values, or private-path contents.
- Show private-path exclusions as counts/reasons only in manifests and context previews.
