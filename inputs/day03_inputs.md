# Day 3 inputs — PART_03 quota engine and Data Hub

## User decisions

- Live provider validation: **offline/mock only**. The Data Hub collector stays disabled by default.
- Deadline: **none supplied**; routing assumes accuracy first and does not guess a finish date.
- Collection mode: **manual/offline by default**. Fixtures and seed files are authoritative for local tests.
- Hardware target: Ubuntu laptop with `16GB RAM` and `512GB` storage; local-only models must stay conservative.

## Source inventory

### Official APIs and documentation

| Source ID | URL | Use |
|---|---|---|
| `opencode-public` | `https://opencode.ai/inference/v1/models` | model catalogue |
| `opencode-console` | `https://opencode.ai/console/api/v1/models` | keyed catalogue |
| `openrouter-models` | `https://openrouter.ai/api/v1/models` | model catalogue |
| `openrouter-limits` | `https://openrouter.ai/docs/api/reference/limits` | request/token limits |
| `openrouter-bench` | `https://openrouter.ai/api/v1/benchmarks` | benchmark candidates |
| `groq-limits` | `https://console.groq.com/docs/rate-limits` | org-level limits and headers |
| `gemini-limits` | `https://ai.google.dev/gemini-api/docs/rate-limits` | per-project RPD and Pacific reset |
| `nvidia-catalog` | `https://build.nvidia.com/llms.txt` | free prototype catalogue |
| `hf-pricing` | `https://huggingface.co/docs/inference-providers/pricing` | pricing verification |

### RSS feeds

- `https://openai.com/news/rss.xml`
- `https://huggingface.co/blog/feed.xml`
- `https://github.blog/changelog/feed/`
- `https://blog.google/technology/ai/rss/`
- `https://deepmind.google/blog/rss.xml`
- `https://blogs.nvidia.com/feed/`
- `https://mistral.ai/news/rss`
- `https://blog.cloudflare.com/rss/`

### Benchmark and dataset sources

- `https://www.swebench.com/`
- `https://livecodebench.github.io/leaderboard.html`
- `https://artificialanalysis.ai/leaderboards/models`
- `https://github.com/sierra-research/tau-bench`
- manual fixture curation for offline tests

## Limit rules recorded

- OpenRouter: `20 RPM`, `50 RPD`, `UNKNOWN TPM/TPD`, `utc_midnight`, high confidence.
- Gemini: all numeric limits `UNKNOWN`, `custom` reset at `America/Los_Angeles`, high confidence.
- Groq: all numeric limits `UNKNOWN`, `rolling_minute`, high confidence; headers are authoritative.
- Zen: all numeric limits `UNKNOWN`, low confidence; raw free relay remains unverified.
- Ollama: all numeric limits `UNKNOWN`, `concurrency: 1`, low confidence; local-only 16GB safety guard.
- Mock: all numeric limits `UNKNOWN`; deterministic fixture provider.

## Observed 429 headers

- No live Day 2 logs were provided.
- Fixture headers use `Retry-After`, `X-RateLimit-Remaining-Requests`, and `x-ratelimit-reset-requests`.

## Remaining user inputs

- [ ] Confirm or replace the seed limits above with verified account-specific values.
- [ ] Supply the local Ollama model name.
- [ ] Choose an optional deadline when live validation resumes.
- [ ] Approve any live collection after reviewing `docs/research/part03_data_hub.md`.
