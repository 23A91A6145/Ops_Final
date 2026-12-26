# Literature review

Date: 2026-11-30. Scope: model routing, frugal inference, quota-aware execution, and coding-agent handoff.

## 1. FrugalGPT

- Source: `https://arxiv.org/abs/2305.05176`
- Claim: cascade and approximation can reduce LLM API cost while preserving quality.
- Useful for Ops: cascade from cheap/free to stronger model only when verification fails.
- Limitation: does not model per-provider daily quota expiry or coding-agent state transfer.
- Confidence: medium; abstract-level review.

## 2. RouteLLM

- Source: `https://arxiv.org/abs/2406.18665`
- Claim: trained routers choose between strong and weak models using preference data.
- Useful for Ops: score model candidates by expected quality and cost.
- Limitation: assumes model availability; no deadline, privacy, tool-format, or handoff constraints.
- Confidence: medium.

## 3. RouterBench

- Source: `https://arxiv.org/abs/2403.12031`
- Claim: benchmark for multi-LLM routing across cost and quality.
- Useful for Ops: evaluation shape: cost, quality, latency across queries.
- Limitation: not a coding-agent benchmark; no runaway stall recovery.
- Confidence: medium.

## 4. LLMRouterBench

- Source: `https://aclanthology.org/2026.findings-acl.1881/`
- Claim: modern routing benchmark with broader baselines and evaluation.
- Useful for Ops: baseline names, metric discipline, reproducibility expectations.
- Limitation: still not oriented to daily quota expiry plus execution feedback.
- Confidence: medium.

## 5. OpenCode provider and Zen docs

- Sources: `https://opencode.ai/docs/providers`, `https://opencode.ai/docs/zen`
- Claim: OpenCode supports custom providers and exposes free-tier chat models through Zen, with some models requiring OpenCode itself.
- Useful for Ops: integration boundary, model IDs, privacy/feedback flags.
- Limitation: docs and installed binary versions differ; raw relay is unproven.
- Confidence: high for docs, low for raw relay.

## Gap Ops targets

Existing work answers "which model is cheapest/good enough?" Ops must answer:

- Which model can run this exact step now, given remaining quota and reset time?
- Can it finish before the user's deadline?
- Is it allowed by privacy and cost gates?
- If it stalls, how do we preserve state, normalise tools, retry, and learn?

## Research consequence

Ops evaluation should compare against: always-strongest-free, cheapest-first, round-robin, RouteLLM-style score, and Ops quota/deadline router. The primary metric is completed tasks under fixed quota, not only response quality.
