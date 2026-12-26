# Business and product risks

| Risk | Severity | Signal | Mitigation |
|---|---|---|---|
| Provider terms change | High | 429 patterns, ToS update | Official APIs only, no rotation, config-driven adapters |
| Free limits shrink | High | RPD/RPD drops | Keep local Ollama path; forecast and honest wait/upgrade options |
| Zen requires OpenCode | Medium | Relay attempts fail | Leave raw relay disabled; test through OpenCode |
| Small models fail | High | Verifier failures | Cascade to strongest allowed free model; report limits |
| Privacy incident | High | Secret in prompt/trace | Redaction tests, keyring, local-only mode, quarantine uploads |
| Too much scope | High | Days slip | One module per prompt, strict timebox, cut mobile/desktop first |
| Weak evidence | Medium | Benchmarks missing | Pre-registered evaluation, mocks, reproducible reports |
| Low adoption | Medium | No outside users | Improve install time, docs, demo video, student pilot |
| Legal/trademark | Low | Name conflict | Use "Ops works with OpenCode"; no implied affiliation |
| Revenue absent | Medium | No paid conversions | Keep open-core, validate usage before monetising |
