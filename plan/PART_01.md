# PART 01 — Day 1: Planning, Research, Product Definition, Setup

## 0. Snapshot
- **Goal:** by tonight you have a signed-off product definition, repo + CI, OpenCode working with free models, data inventory, and a research notebook.
- **What you will have:** `PRD.md`, `SPEC.md`, `AGENTS.md`, repo skeleton, CI green, brand basics, provider accounts list, competitor matrix, risk/legal notes.
- **Experience:** this is the "think before code" day. Expect 60% reading/deciding, 40% setup. Wrong decisions today cost days later; keep every decision in `DECISIONS.md`.
- **Business track:** write the one-paragraph pitch and the target user list today.

## 1. Your inputs for today (create `inputs/day01_inputs.md`)
| Input | Where to get/do it | How | When |
|---|---|---|---|
| Team roles (who owns gateway, apps, eval, docs) | your team chat | table: name, role, hours/day | morning |
| 5 target users (student, indie dev, privacy dev, researcher, small team) | people you know | one line each: pain + tool used now | morning |
| 5 competitor/alternative tools | web | link + 3 strengths + 3 gaps | before noon |
| Provider accounts + API keys | Zen (opencode.ai/auth), Groq, Google AI Studio, OpenRouter, NVIDIA build, Hugging Face, Cerebras | sign up with YOUR account only; store keys in keyring/`.env` (not in repo) | before noon |
| Licence choice | team decision | default MIT unless a dependency requires otherwise | afternoon |
| Brand | team | name "Ops", colour palette, logo text mark, tone | afternoon |
| Hardware/OS | your laptop | Ubuntu 26.04, 16 GB, CPU only; note any teammate OS | morning |
Template:
```
team: [{name, role, hours_per_day}]
target_users: [{persona, pain, current_tool}]
competitors: [{name, url, strengths, gaps}]
providers_ready: [zen, groq, gemini, openrouter, nvidia, hf, cerebras]  # tick which keys you have
license: MIT
deadline_final: <date>
```

## 2. Prerequisites
- Git, Python 3.12, Node 20+, Ollama, OpenCode installed. GitHub account(s). Ubuntu packages: `build-essential`, `curl`, `sqlite3`.
- Verify: `python3 --version`, `node --version`, `ollama --version`, `opencode --version`.

## 3. Tasks

### T-1.1 Research sprint (2 hours, human + agent) — "proper research"
Collect (write into `docs/research/`): 
1. LLM routing literature: FrugalGPT, RouteLLM, RouterBench, LLMRouterBench, step-level routing benchmarks. For each: 5-line summary, what it ignores (quota, deadline, execution feedback).
2. Competitor tools: OpenCode, Cline, Continue, Aider, Cursor, Antigravity, Codex, Claude Code, LiteLLM, OpenRouter. Matrix: free tier, switching, quota awareness, privacy mode, platforms.
3. Provider limits/pricing: one table with `source_url`, `verified_on`.
4. OpenCode integration: custom provider config, plugin system, server/SDK. Read official docs.
Prompt (use a strong free model with web access if available; otherwise do manually):
```
Create docs/research/competitor_matrix.md with columns: tool, free tier, model
switching, quota awareness, deadline planning, privacy/local mode, platforms, licence,
gap Ops fills. Use only information you can cite with a URL and date. Mark unknowns
as UNKNOWN. Do not guess.
```

### T-1.2 Product Requirements Document
Prompt:
```
Read docs/research/* and inputs/day01_inputs.md. Write PRD.md: problem, personas,
jobs-to-be-done, product family (Core, Studio, Editors, Mobile, Data Hub, Pro),
user journeys (install -> connect agent -> run task -> limit hit -> switch -> finish),
success metrics, non-goals, risks. Keep it under 600 lines, plain language.
```
Review checklist: does every feature trace to a persona pain? Is each non-goal explicit?

### T-1.3 SPEC.md and AGENTS.md
- Copy AGENTS.md from `OPS_PROMPT_PLAN.md` section 5; copy SPEC.md section 6; extend SPEC with: Data Hub tables (sources, datums, provenance), agents list, apps list, project profile schema (`ops.project.yaml`), file-upload rules.
Prompt:
```
Extend SPEC.md with sections: Data Hub (tables: sources, datums, snapshots), Agents
(inputs/outputs/permissions per agent), Apps (web, desktop, VS Code, mobile: screens and
APIs used), Project profile schema, Upload and extraction rules (allowed types, size
limits, zip-slip protection). Number every requirement FR-xxx and NFR-xxx.
```

### T-1.4 Repo, CI, skeleton
Prompt:
```
Create the repo skeleton from plan/OPS_PROMPT_PLAN.md section 4 plus folders: web/studio,
desktop/, extensions/vscode, mobile/, data_hub/, apps/. pyproject.toml (fastapi, uvicorn,
httpx, pydantic, pyyaml, pytest, ruff, mypy), GitHub Actions CI (lint, types, tests,
secret scan with gitleaks), .gitignore (envs, keys, models), pre-commit config.
One smoke test. No business logic yet.
```
Accept: CI green on first push.

### T-1.5 OpenCode + Zen free models working
Steps: `/connect` → OpenCode Zen, `/models` → choose `opencode/big-pickle` (or another free model), run a tiny task ("add a hello endpoint with a test"). Then switch to a second free model and repeat to confirm rotation works.
Record in `docs/stall_log.md`: which models worked, speed, failures.
Accept: you completed one tested change with each of two different free models.

### T-1.6 Data inventory and provenance design
Prompt:
```
Design data_hub/schema.sql: sources(id,name,type,url,license_note), snapshots(id,
source_id,fetched_at,hash), datums(id,kind,key,value_json,source_id,snapshot_id,
confidence,valid_from,valid_to). Kinds: model, limit, price, benchmark, news, review.
Write data_hub/README.md describing allowed collection methods (official APIs, RSS,
manual curation) and forbidden ones (scraping sites that prohibit it).
```

### T-1.7 Pitch + roadmap skeleton
Write `docs/business/one_paragraph.md`, `docs/business/roadmap.md` (v0.1 Day 12, v0.2 +30 days, v0.3 +60 days), and `docs/business/risks.md` (provider ToS, limit changes, dependence on OpenCode, competition).

### T-1.8 Decisions to record in `DECISIONS.md` (ADR style, one paragraph each)
1. Gateway architecture (OpenAI-compatible proxy) vs plugin. 2. Python/FastAPI core. 3. SQLite + files. 4. Tauri for desktop. 5. PWA for mobile first. 6. Licence. 7. No account rotation. 8. Official APIs only for data.

## 4. Acceptance (end of day)
- [ ] `PRD.md`, `SPEC.md`, `AGENTS.md`, `DECISIONS.md`, research docs committed
- [ ] CI green; secret scanning enabled
- [ ] Two free models each completed a tiny tested change in OpenCode
- [ ] Keys stored outside the repo; `.env.example` committed with placeholders only
- [ ] Data Hub schema and rules written
- [ ] Day-2 inputs file prepared

## 5. Time budget (9 h)
Research 2h · PRD/SPEC/AGENTS 2.5h · repo+CI 1.5h · OpenCode/Zen test 1h · data design 1h · business notes 0.5h · ritual 0.5h.

## 6. Cut rules and risks
- If late: skip detailed competitor strengths; keep the matrix to 6 tools and the gap column.
- Risk: spending the whole day researching. Time-box research to 2 hours.
- Risk: provider signups blocked or slow. Start with Zen + Ollama + one more; add others on Day 2–3.

## 7. Handoff to Day 2
Tell OpenCode: "Tomorrow is PART_02. Ensure SPEC FR-01..FR-06 are unambiguous." Fill `inputs/day02_inputs.md` (which providers you have keys for, preferred default port, preferred virtual model names).
