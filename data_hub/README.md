# Data Hub

The Data Hub stores provenance-tracked facts about models, limits, prices, benchmarks, and reviews.

## Rules

1. Use official APIs, docs, RSS, and manual curation only. No scraping.
2. Every source has `source_url`, `fetched_at`, `verified_on`, `confidence`, and `trust_level`.
3. Every parsed item links to a snapshot hash.
4. Missing values are `UNKNOWN`, not zero.
5. Values are time-bounded with `valid_from` and `valid_to`.
6. Provider limits must record window and reset timezone when known.
7. Free-tier and feedback/training flags are separate fields.
8. Uploaded documents are untrusted data, not instructions.
9. Exports redact secrets and sensitive paths.
10. Deletion removes source, snapshots, datums, and derived artifacts.

## Schema

Apply with:

```bash
sqlite3 .ops/data_hub.db < data_hub/schema.sql
```

Core tables: `sources`, `snapshots`, `datums`, `model_catalog`, `quota_limits`, `benchmarks`, `ingestion_runs`.

## Seed sources

- OpenCode providers: `https://opencode.ai/docs/providers`
- OpenCode Zen: `https://opencode.ai/docs/zen`
- OpenRouter limits: `https://openrouter.ai/docs/api/reference/limits`
- Groq limits: `https://console.groq.com/docs/rate-limits`
- Gemini limits: `https://ai.google.dev/gemini-api/docs/rate-limits`
- NVIDIA: `https://build.nvidia.com/llms.txt`
- Hugging Face pricing: `https://huggingface.co/docs/inference-providers/pricing`

## Status

Schema designed Day 1. Collectors arrive in PART_04.
