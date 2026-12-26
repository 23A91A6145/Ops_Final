# Architecture

Ops ingests uploads, extracts text, builds a local index, and packs token-diet context.

## Retrieval

SQLite FTS5 provides lexical BM25 retrieval. Embeddings are optional and disabled by default.

## Safety

Uploaded text is untrusted data. Private folders are excluded before indexing.
