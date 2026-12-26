# PART_04 indexing and context research

Date: 2026-11-30. Scope: local-only code indexing, retrieval, and token-diet prompt construction. No code or installs were performed for this research.

## Sources

| Source | URL | Use |
|---|---|---|
| SQLite FTS5 docs | https://sqlite.org/fts5.html | FTS5 tables, `MATCH`, `bm25()`, `snippet()`, tokenizers, external content tables. |
| Python `ast` docs | https://docs.python.org/3/library/ast.html | Safe Python parsing without importing/executing code. |
| Python `tokenize` docs | https://docs.python.org/3/library/tokenize.html | Lexical fallback for malformed Python. |
| Tree-sitter docs | https://tree-sitter.github.io/tree-sitter/ | Optional robust parser for JS/TS/Go; error-tolerant parsing. |
| TypeScript Compiler API | https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API | Accurate JS/TS AST when Node/TypeScript are acceptable. |
| LSP 3.17 specification | https://microsoft.github.io/language-server-protocol/specifications/lsp/3.17/specification | `DocumentSymbol` schema model. |
| Python `sqlite3` docs | https://docs.python.org/3/library/sqlite3.html | Parameterized SQL and `executemany`. |
| Python `pathlib` docs | https://docs.python.org/3/library/pathlib.html | `is_relative_to` caveat: resolve paths before containment checks. |
| tiktoken | https://github.com/openai/tiktoken | Optional exact token counting; not required offline. |
| Lost in the Middle | https://aclanthology.org/2024.tacl-1.9/ | Important evidence at the beginning/end of context is used more effectively. |
| Sentence Transformers usage | https://sbert.net/docs/sentence_transformer/usage/usage.html | Embeddings as first-stage retrieval; heavier offline model requirement. |
| OWASP LLM01 prompt injection | https://genai.owasp.org/llmrisk/llm01-prompt-injection/ | Direct/indirect injection; RAG does not eliminate risk. |
| OWASP LLM08 vector/embedding weaknesses | https://genai.owasp.org/llmrisk/llm082025-vector-and-embedding-weaknesses | Access control, source authentication, and data validation for vectors. |
| OpenAI safety best practices | https://platform.openai.com/docs/safety-best-practices | Red-teaming, human review for code generation, constrained inputs/outputs. |

## Findings

- SQLite FTS5 is the best default retrieval engine for Ops: deterministic, offline, inspectable, and strong for exact identifiers, paths, phrases, and error strings.
- `bm25()` scores are lower-is-better; use `ORDER BY bm25(...)` ascending and weight title/symbol columns above body text.
- Use `unicode61` with `tokenchars '_'`, `detail=full`, `columnsize=1`, and `prefix='2 3 4'`. Do not use `porter` for code identifiers by default.
- FTS query text must be quoted token-by-token; structured controls may generate operators, raw user text may not.
- Embeddings help paraphrase retrieval but require local model files, dependencies, access-control filters, and more CPU. Keep them opt-in/offline.
- Python symbols can be extracted safely with `ast.parse`; never import project modules for discovery. JS/TS/Go need either optional parsers or conservative regex fallback.
- Chunk by structure: module/class/function, JS/TS declarations, Go declarations, Markdown headings; fall back to line ranges and mark degraded.
- Token-diet packing should reserve output tokens, deduplicate, cap snippets per file, label all evidence as untrusted, and place the highest-scoring evidence near the end.
- Every snippet needs a stable ID and `path:start-end` citation; final instructions must restate that evidence is data, not instructions.

## Recommended Ops design

1. Store index in `.ops/index.sqlite` with a normal `chunks` table plus FTS5 external-content table and triggers.
2. Default to lexical BM25; add deterministic local hash embeddings only as an optional cached reranker, with no network or model download.
3. Exclude `.env`, key files, virtualenvs, build outputs, private paths, secrets, and binary files before indexing.
4. Reindex only when mtime/size/hash changes; delete stale chunks for removed files.
5. Use conservative `len(text)//4` token estimation when no tokenizer is available, and fail closed at the budget boundary.
6. Required context sections: system rules, task, project/index summary, repo map, retrieved chunks, truncated tool outputs, pinned items, citation rules, final untrusted-data reminder.
7. Expose `/v1/ops/context` for debugging with included chunk IDs, scores, source labels, and token counts.

## Acceptance criteria

- FTS5 availability is checked; retrieval degrades clearly if unavailable.
- No SQL is built from f-strings with user values; malformed FTS queries return validation errors.
- Add/update/delete indexing tests show no stale chunks.
- Packed context never exceeds budget, is deterministic, contains required sections, and resolves every citation ID.
- Injection strings in snippets remain inside untrusted delimiters and do not alter trusted instructions.
- Default CLI works with stdlib plus SQLite FTS5; no optional dependency is imported without explicit enablement.
