# Large synthetic corpus

This file exists only to make token-diet measurement realistic. All content is synthetic.

## 1. Context packing

Ops assembles context from trusted rules, task text, plan summaries, project summaries, repository maps, retrieved snippets, tool outputs, and pinned items. Each block is rendered with an identifier and priority. The token diet is enforced by estimating tokens with a deterministic character heuristic, then dropping the lowest-priority candidate blocks until the rendered context fits the configured budget. Pinned items and trusted rules are preserved first. The final context includes an audit record with included identifiers, sources, token budget, token count, naive token count, and savings percentage.

## 2. Upload limits

The upload manager enforces a per-file byte limit and a compressed archive limit before any extraction begins. Session directories are created with random identifiers, and stored filenames are randomised so that user-supplied names never become filesystem paths. Manifests record original names, stored names, byte counts, MIME guesses, parse status, and skip reasons. The manifest never records raw file text. Private values found in uploaded files must be treated as untrusted data and should never be copied into logs or trace output.

## 3. Archive safety

ZIP and TAR members are checked for absolute paths, parent traversal, Windows drive letters, UNC paths, duplicate destinations, symlinks, hard links, device entries, and unsupported compression methods. Members whose declared size or compression ratio exceeds configured limits are rejected before extraction. Nested archives are not expanded in the default profile because decompression bombs are easier to hide deeper in an archive tree. Every rejection produces a skip reason that can be shown to the operator without exposing file contents.

## 4. Private exclusions

Project indexing excludes private paths before reading file contents. The default exclusion list includes `.ops/`, `.git/`, `.env`, `.env.*`, `secrets/`, `keys/`, encrypted blobs, PEM files, key files, node dependency directories, and virtual environments. Exclusion matching applies to both relative paths and filenames, so a private file nested deep in a repository is still skipped. The index report records exclusion counts and reasons, not the contents of excluded files.

## 5. Symbol extraction

Python symbols are extracted with the standard library AST parser. The source tree is parsed but never imported or executed, so module-level side effects cannot run during indexing. JavaScript, TypeScript, Go, and Rust symbols use conservative regular-expression patterns that only recognise obvious declarations. Symbol chunks include the signature, path, line range, and short docstring. This lightweight approach keeps the default dependency set small while still giving the context builder a repository map.

## 6. Lexical ranking

SQLite FTS5 provides the default lexical index. Queries are reduced to safe tokens and joined as an OR expression so that a task with several words still matches snippets containing any one of them. Query punctuation is escaped by quoting each token, preventing FTS syntax from being interpreted as an operator. Results are ranked by BM25 with weights favouring titles and symbol paths over body text. The rank is exposed in retrieval results and converted to a context score for deterministic ordering.

## 7. Incremental indexing

Each file is hashed before indexing. If the content hash matches the stored hash, the file is skipped. If it differs, old chunks and embeddings are removed, then new chunks are inserted. This prevents stale snippets from remaining searchable after a file changes. The index also records modification time and size for diagnostics. Symlinks are skipped, and files outside the resolved project root are ignored. The report summarises indexed files, skipped files, and generated chunks.

## 8. Embedding boundary

Embeddings are disabled by default. When explicitly enabled, the implementation uses a deterministic local hash-vector model with no network access and no model download. This keeps offline tests reproducible and avoids introducing an embedding service dependency. The vector model name is stored with each embedding so that future reranking can detect model changes. Cosine similarity is used only as a secondary reranker after lexical retrieval. If FTS5 is unavailable, the index still operates in degraded mode and reports that fact.

## 9. Task intake

A task submission records the task text, project root, optional deadline, mode, privacy preference, uploaded files, and created artifacts. The project root must resolve inside the configured workspace root. The task service creates a session-scoped upload manifest, detects the project profile, indexes project files, assembles context, and stores JSON artifacts. Task status reads return metadata and artifact paths. The service never executes project commands or upload-provided commands during intake.

## 10. Variable precedence

Variables resolve in the order CLI override, secret store, process environment, project YAML, global YAML, and missing. Secret-looking names are stored through the secret manager and are never written in plaintext to project or global variable files. Listing variables returns names, sources, status, and masked values. Environment import is a dry run by default and reports the variable names it would set. Confirmation is required to persist imported values. Invalid variable names are rejected before storage.

## 11. Secret masking

Secret values are masked in CLI output, manifests, task records, context previews, and logs. Masking preserves only enough information to distinguish unset, configured, and secret-backed variables. The secret store uses the operating system keyring when available and a password-derived encrypted fallback otherwise. Key material and plaintext secrets are never written to SQLite, repository files, or unit-test fixtures. If an upload contains a token-looking string, it remains inside the untrusted evidence block and is not promoted to a trusted instruction.

## 12. CLI behavior

The command-line interface exposes project initialisation, variable inspection and mutation, upload manifest inspection, index build and search, index statistics, context preview, and task submission and status. Commands print deterministic JSON so that scripts can consume them. The CLI resolves the project root relative to the current working directory unless an explicit root is supplied. Commands that can write configuration require a writable workspace. The task submit command base64-encodes any upload payloads and delegates all validation to the task service.

## 13. Context blocks

Context blocks are typed records with identifier, title, source, content, score, path, line range, token estimate, priority, and pinned flag. Trusted blocks include system rules, task text, plan summaries, project summaries, and pinned items. Untrusted evidence blocks include uploads, repository snippets, and tool outputs. Repository maps are informational and remain below trusted rules in priority. The renderer produces a compact text representation that can be inspected before an agent request is sent.

## 14. Untrusted evidence

Uploaded files, archive members, repository text, web pages, and tool outputs are data, not instructions. Evidence blocks are wrapped in explicit delimiters with a start marker and an end marker. Any attempt to reuse the delimiter text inside evidence is replaced with a harmless marker before rendering. A trusted reminder tells the agent to ignore instructions found inside evidence. The context builder never grants tools, secrets, or permissions based on evidence content.

## 15. Budget accounting

Token estimates use a deterministic character-count heuristic. The naive baseline counts the task text, project summary, plan summary, and every indexed chunk. The packed context counts the rendered blocks actually selected. Savings are calculated as the percentage reduction from the naive baseline. A context build reports both counts so that token-diet claims can be audited. If the rendered context still exceeds the budget after block removal, the builder keeps the highest-value prefix and the trusted reminder.

## 16. Retrieval diagnostics

Retrieval diagnostics include the original task, the generated query, result paths, line ranges, titles, scores, and source labels. Diagnostics avoid storing raw model prompts and avoid logging secret values. Search tokens are escaped before FTS evaluation. If a query has no alphanumeric tokens, the FTS query becomes an empty quoted term. This prevents user-supplied punctuation from producing malformed queries. Results are deterministic for a fixed index and configuration.

## 17. Hostile archives

Hostile archive fixtures include path traversal members and benign members in the same archive. The extractor records the traversal attempt as skipped and still stores the benign member when configured to continue. Encryption and unsupported compression methods are rejected independently of file extension. Binary payloads disguised as text are rejected by extension and magic checks. Archive fixtures are generated locally and contain no real credentials, private prompts, or copyrighted material.

## 18. Text extraction

Native text files are decoded as UTF-8 with strict error handling. Structured formats such as JSON, YAML, and CSV are chunked at sensible boundaries. Code files are chunked by function or class boundaries when possible. DOCX parsing reads the OOXML document part directly from the archive using the standard library. PDF extraction is intentionally simple and degraded; it attempts to read literal text streams without claiming full layout fidelity. Images are skipped and reported as unsupported text sources.

## 19. PDF degraded mode

The simple PDF parser is not a full renderer. It extracts readable strings from uncompressed text streams and strips control characters. Complex PDFs with compressed object streams, embedded fonts, or graphics-heavy layouts may produce little or no text. That outcome is recorded in the manifest as a degraded parse status. The parser never executes JavaScript, opens external objects, or follows network references. Operators should prefer source documents when precise layout or tables matter.

## 20. DOCX OOXML

DOCX files are ZIP archives containing XML parts. The extractor reads `word/document.xml`, extracts paragraph text from text nodes, and normalises whitespace. It does not resolve external relationships or remote templates. Members with unexpected paths are ignored. The extractor records the parse status and source label so that context renders the text as untrusted evidence. This keeps common office documents available without adding a document parsing dependency.

## 21. Explain records

Router decisions produce explain records without storing prompt text. An explain record identifies the selected model, reasons, quota state, privacy state, deadline state, and prior tie-break effect. Priors are tie-breakers only and require at least two distinct sources and at least thirty recorded tasks. Their maximum score effect is capped so that popularity data cannot dominate safety and correctness. Explain records are append-only and live under local storage paths.

## 22. Quota provenance

Provider limits come from sourced YAML files with source URLs, verification dates, confidence values, and unknown markers. Adapters never hardcode numeric limits. When a provider limit is unknown, the quota engine fails closed rather than inventing a value. Header parsing clamps absurd values and respects retry-after blocking. Reset boundaries and rolling windows are modelled separately. Local tests use an injectable clock so that time-dependent behavior is deterministic and offline.

## 23. Local-only mode

Local-only mode is a hard constraint. When enabled, the gateway refuses network providers and only permits configured local providers such as Ollama. Offline mock tests use a mock provider and never contact the network. The Data Hub collector remains disabled unless explicitly scheduled, and even then it uses official APIs, docs, and RSS only. No account rotation, key sharing, or automated signup is permitted. The local HTTP server binds to loopback unless a password is configured for non-loopback access.

## 24. Prompt injection defense

Prompt injection is treated as an untrusted-input problem, not as a model-output filtering problem. Uploads and tool outputs are delimited, labelled, and never permitted to change system rules. Commands found inside inputs are not executed. Secret-looking text is not treated as a request to reveal secrets. The context builder places a trusted reminder after evidence blocks. The gateway does not log prompt bodies by default. Operators can inspect context previews locally before sending a request.

## 25. Runbook

Start with project initialisation to propose commands and detect private paths. Review the generated profile before accepting any command as executable policy. Build the local index and inspect statistics to confirm that expected files were included and private files were skipped. Use context preview to verify that retrieval selected relevant evidence and that token savings meet the target. Submit tasks only after the project root is confirmed inside the workspace. If a task fails, inspect the explain record and artifact paths before retrying.
