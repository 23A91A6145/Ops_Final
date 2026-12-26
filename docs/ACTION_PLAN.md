# What to do now — master action plan (after PART_12)

This is the single document to follow after the 12-part build. It tells you **what exists, what
to change, which accounts and keys to add, where to put them, what to run, what output to
expect, and when to stop and ask**. It is written so you can work top to bottom.

> Honesty rule: everything in this plan keeps the public story factual. The evaluation is
> **synthetic** and recorded a **no-win**. Do not claim a benchmark win, real users, revenue, or
> a valuation that you have not measured.

---

## 0. TL;DR — the seven actions

| When | Action | Time |
|---|---|---|
| Today | Verify the local build (`pytest`, `ruff`, `mypy`, docs site) | 30 min |
| Today | Copy config templates and add **one** provider (Ollama or Groq) | 1 h |
| Today | Run one real task through the gateway, then the forced-limit demo | 1 h |
| This week | Source the provider limits and set the paid gate | 30 min |
| This week | Enable GitHub Pages; tag a release after a clean-machine check | 2–4 h |
| This week | Recruit 5 trial users; record install time and first-task success | 2–3 days |
| Next 1–2 weeks | Run a live evaluation, verify paper citations, mint a DOI | 1–2 weeks |

Everything after that is outreach and the 30/60/90 plan (`business/plan_30_60_90.md`).

---

## 1. Where the project stands

- **Code:** gateway, router, quota tracker, verifier, planner, agents/handoff, Studio, CLI,
  desktop source, VS Code extension, PWA, Data Hub, evaluation harness.
- **Launch materials:** docs/download site builder + Pages workflow, release metadata, preprint
  draft, pitch deck, one-pager, data room, outreach list, 30/60/90 plan.
- **Evidence:** synthetic only, no win. 30-task suite, 270-row matrix, 44 replay summaries.
- **Not done:** live provider runs, trial users, demo video, release tag, GitHub Pages
  deployment, Zenodo DOI, arXiv submission, outreach.

Read these first if you have not: `README.md`, `docs/final_conclusion.md`,
`docs/LIMITATIONS.md`, `business/one_pager.md`.

---

## 2. Decisions you must make

| Decision | Options | Recommended for now |
|---|---|---|
| Which provider first? | Ollama (local), Groq, Gemini, OpenRouter, Zen | **Ollama** for privacy + one hosted free tier for speed |
| Paid spend? | none / tiny cap | **None** until a live study is ready |
| Local-only mode? | on/off | **On** while testing private repositories |
| Release tag? | `v0.1.0.dev1` / `v0.1.0` | Tag **v0.1.0** only after a clean-machine check |
| Paper venue? | arXiv / workshop | **arXiv first**, workshop later if results warrant |
| Business ask? | users / grant / round | **Users + feedback + mentorship**, not a priced round |

Record each decision in `DECISIONS.md` with a date.

---

## 3. Accounts, keys, and tokens

Credentials are **never** written to the repo, logs, or prompts. Environment variables are read
first, then the OS keyring, then the encrypted fallback.

### 3.1 Provider matrix

| Provider | What it gives you | Get credentials | Env var | Default base URL in Ops | Cost | Caveats |
|---|---|---|---|---|---|---|
| **Ollama** | Private local models | https://ollama.com/download | `OLLAMA_API_KEY` (optional) | `http://127.0.0.1:11434/v1` | Free/local | Needs a pulled coder model; tool support varies |
| **OpenCode Zen** | OpenCode-hosted models | https://opencode.ai/auth | `OPENCODE_API_KEY` | `https://opencode.ai/inference/openai/v1` | Free tier + paid `[verify]` | Free models may require OpenCode; feedback possible; raw relay `UNKNOWN` |
| **Groq** | Very fast hosted models | https://console.groq.com/keys | `GROQ_API_KEY` | `https://api.groq.com/openai/v1` | Free tier `[verify]` | Limits are org-level; check headers |
| **Google Gemini** | Hosted models | https://aistudio.google.com/app/apikey | `GEMINI_API_KEY` | `https://generativelanguage.googleapis.com/v1beta/openai` | Free tier `[verify]` | Native model list; per-project RPD, midnight Pacific reset |
| **OpenRouter** | Many models, one key | https://openrouter.ai/keys | `OPENROUTER_API_KEY` | `https://openrouter.ai/api/v1` | Free + paid | Free tier needs <10 lifetime credits `[verify]`; failed attempts count |
| **NVIDIA NIM** | Self-hosted or hosted NIM | https://build.nvidia.com/ | `NVIDIA_API_KEY` | `http://localhost:8000/v1` (self-hosted) | Free credits `[verify]` | For hosted, set base URL to the hosted OpenAI-compatible endpoint `[verify]` |
| **Hugging Face** | Inference providers | https://huggingface.co/settings/tokens | `HF_TOKEN` | `https://router.huggingface.co/v1` | Credits | Reconfirm free credits before enabling |
| **Cerebras** | Fast hosted models | https://cloud.cerebras.ai/ | `CEREBRAS_API_KEY` | `https://api.cerebras.ai/v1` | Free tier `[verify]` | Public limits partially `UNKNOWN` |

Links and limits change often. Before relying on a number, open the official rate-limit page and
update `limits.yaml` with a new `verified_on` date.

### 3.2 Store a key (never print it)

```bash
# Preferred: read from the environment, store in keyring, print nothing
export GROQ_API_KEY='...'            # set in your shell or a local, gitignored file
ops keys set groq --from-env GROQ_API_KEY

# Verify only names and SET/MISSING
ops keys list
```

- Do **not** paste keys into `ops.yaml`, issues, chat, screenshots, or commits.
- `.env` is gitignored; `.env.example` holds names only.
- Encrypted fallback uses `OPS_KEYSTORE_PASSWORD` and writes mode-`0600` files under
  `.ops/keys/`.
- Rotate by revoking at the provider, then `ops keys remove <provider>` and set the new key.
- For CI, use repository secrets, never the repo files.

### 3.3 Which key goes where

| File | Put here | Never put here |
|---|---|---|
| `.env` (local, gitignored) | env var values for testing | anything committed |
| Shell environment | `export GROQ_API_KEY=...` | command history with real keys |
| OS keyring (via `ops keys set`) | stored secrets | repo, logs |
| `ops.yaml` | `api_key_env: GROQ_API_KEY` (the **name**) | the key value |
| GitHub Actions secrets | CI-only keys | workflow YAML literals |

---

## 4. Phase A — verify the local build (30–60 min)

**Goal:** prove the repo is green on your machine before touching providers.

```bash
cd /home/cherry/Ops/ops
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"

pytest
ruff check . && ruff format --check .
mypy src/ops
python scripts/build_docs_site.py
python scripts/preflight.py          # environment readiness report
```

**Expected output**

- `pytest`: all tests pass (the count was 265 at the end of PART_12; it may grow).
- `ruff`: `All checks passed!` and `N files already formatted`.
- `mypy`: `Success: no issues found in 118 source files` (or more).
- Docs: `wrote 32 pages to .../build/docs-site`.
- Preflight: a PASS/WARN table; no `FAIL`.

**If something fails:** see `docs/guides/troubleshooting.md`, and `ops doctor --preview`.

---

## 5. Phase B — connect providers (1–2 h)

**Goal:** add one local and one hosted free provider, with sourced limits.

### 5.1 Create your config from the templates

```bash
cp ops.yaml.example ops.yaml
cp limits.yaml.example limits.yaml
cp provider_training.yaml.example provider_training.yaml
```

`ops.yaml`, `limits.yaml`, and `provider_training.yaml` are local files; keep them out of git if
they contain anything private (the examples are safe to commit).

### 5.2 Local provider (recommended first)

```bash
ollama serve            # in another terminal, if not already running as a service
ollama pull qwen2.5-coder:7b     # example only; pick a model that fits your RAM [verify]
ollama list
```

Enable it in `ops.yaml` (already `enabled: true` in the example). Then:

```bash
ops models refresh
ops models list --provider ollama
ops smoke --provider ollama
```

**Expected:** the model list shows your local model; smoke returns a small completion without a
network key. If tools fail, choose a model with tool support.

### 5.3 Hosted provider (pick one to start)

Example with Groq:

```bash
export GROQ_API_KEY='...'
ops keys set groq --from-env GROQ_API_KEY
```

In `ops.yaml` set the provider block:

```yaml
providers:
  groq:
    enabled: true
    kind: openai
    base_url: https://api.groq.com/openai/v1
    api_key_env: GROQ_API_KEY
    models: []
    free: true
    tools: true
    source_url: https://console.groq.com/docs/rate-limits
```

```bash
ops models refresh
ops models list --provider groq
ops smoke --provider groq
```

Repeat for another provider only after the first works. Full per-provider steps:
`docs/guides/provider-onboarding.md`.

### 5.4 Record real limits

Edit `limits.yaml` for each provider you enabled:

- `rpm`, `rpd`, `tpm`, `tpd`, `concurrency`: use the official page or `UNKNOWN`.
- `reset_rule` and `reset_timezone`.
- `source_url` and `verified_on` (today's date).
- `confidence`: `high` / `medium` / `low`.

```bash
ops hub limits
ops quota
```

**Rule:** a number you cannot source stays `UNKNOWN`. Do not guess.

---

## 6. Phase C — first real task and forced-limit demo (1–2 h)

**Goal:** complete one real task through the gateway and prove the switch/resume path.

```bash
ops start --config ops.yaml
ops status
curl -sS http://127.0.0.1:8787/healthz
curl -sS http://127.0.0.1:8787/v1/models

ops init --root .
ops task submit "Fix one failing test" --root .
ops explain --last
ops verify --root . --check test
ops agent demo --mock
ops stop
```

**Expected:** `/v1/models` lists `auto`, `private`, `cheap`, `fast` and your provider models; the
task returns an id; `explain` shows provider/model/reason; verify runs only configured checks;
`agent demo` shows a forced switch and a passing verification.

Connect your agent (OpenCode/Cline/Continue/Aider) using
`docs/guides/connect-agents.md`; base URL `http://127.0.0.1:8787/v1`, model `auto`.

---

## 7. Phase D — privacy and paid gate (30 min)

```bash
ops gate status
ops private --path src/secret.py
ops forecast --provider groq --model <model>
ops report --days 7
```

- Keep `mode.free_only: true` and `privacy.local_only: true` until you trust the setup.
- `private` fails closed with no local model.
- Paid calls need `allow_paid` + session consent + a non-zero cap; default cap is `0`.
- Mark private patterns in `ops.yaml` (`privacy.private_patterns`).
- Review `provider_training.yaml` and update `trains_on_prompts` only with a source.

---

## 8. Phase E — docs site and release (2–4 h)

### 8.1 Docs site

```bash
python scripts/build_docs_site.py
python -m http.server 8080 --directory build/docs-site   # preview
```

Enable **GitHub Pages → Source: GitHub Actions** in repository settings. Push to a branch that
triggers `.github/workflows/docs.yml`.

### 8.2 Release (only after a clean-machine check)

Follow `docs/RELEASE_CHECKLIST.md`. Summary:

```bash
# On a clean machine/container
python -m pip install -e ".[dev]"
pytest
OPS_PACKAGE_MODE=source bash scripts/package_linux.sh
cd dist && sha256sum -c SHA256SUMS
```

Then, with owner approval:

```bash
git tag v0.1.0
git push origin v0.1.0        # triggers release.yml; builds + SBOM + checksums
python scripts/update_downloads.py --tag v0.1.0 --tested linux
```

Verify the GitHub Release, download the archive, and install it in a temp prefix.

---

## 9. Phase F — five trial users (2–3 days)

For each person, record (privately, with consent):

| Field | Why |
|---|---|
| Install time | Docs quality signal |
| First-task success | Product signal |
| Confusing steps | Fix list |
| Client/version | Compatibility matrix |
| Quote (with permission) | Launch material |

Fix the top three issues before any broad posting. Update
`docs/guides/connect-agents.md` only after a recorded run, and remove "live run not performed"
for the clients you verified.

---

## 10. Phase G — live evaluation (3–7 days)

**Goal:** replace the synthetic no-win with a real result, honestly.

1. Curate a pool of 5–8 models across providers; record exact names and dates.
2. Source limits for each; set safe budgets.
3. Run the matrix through the gateway:

```bash
python eval/run_matrix.py \
  --models provider/modelA,provider/modelB \
  --mode gateway \
  --base-url http://127.0.0.1:8787/v1 \
  --repetitions 3 \
  --requests-per-hour 20
python eval/replay/sim.py
python scripts/build_part11_report.py
```

4. Keep the preregistration; log any deviation.
5. Publish the result whatever it is. If it is a no-win again, say so and update
   `docs/LIMITATIONS.md`, `docs/reports/part11.md`, the paper, and the pitch.

**Expected:** real (not synthetic) rows in `eval/outcomes/matrix.jsonl`, a regenerated report, and
a clear statement of the live result. Do not reuse the synthetic numbers as if they were live.

---

## 11. Phase H — paper, DOI, outreach (1–2 weeks)

1. Replace every `[CITE: ...]` marker in `paper/ops.md` with a verified reference; see
   `paper/README.md`.
2. Mint a DOI on Zenodo. `.zenodo.json` takes precedence over `CITATION.cff`; keep them
   consistent.
3. Submit to arXiv (author registration and possibly endorsement required) `[verify]`.
4. Publish the docs site, a demo video (`business/demo_script.md`), and honest launch posts.
5. Work the outreach list (`business/outreach_list.md`) — one honest message per target.
6. Follow `business/plan_30_60_90.md`.

---

## 12. Files to edit — input / output map

| You want to… | Edit / run | Output |
|---|---|---|
| Add a provider | `ops.yaml` (`providers:`) | provider enabled |
| Store a key | `ops keys set <provider> --from-env VAR` | keyring/encrypted store |
| Record limits | `limits.yaml` | quota tracker + `ops hub limits` |
| Set privacy/training | `ops.yaml`, `provider_training.yaml` | private routing decisions |
| Set paid gate | `ops.yaml` (`mode:`), `ops gate consent` | `.ops/gate.json` |
| Add test/lint/build checks | `ops.project.yaml` | verifier commands |
| Add tasks/variables | `ops task submit`, `ops vars set` | task rows, `.ops/variables.yaml` |
| Change docs | `docs/**/*.md` | `build/docs-site/*.html` |
| Change a launch claim | report/paper/pitch | regenerated material |
| Change the suite | `eval/tasks/` + `scripts/build_eval_suite.py` | new suite hash |

---

## 13. Expected outputs and how to verify

| Command | Success looks like |
|---|---|
| `pytest` | `N passed` |
| `ruff check .` | `All checks passed!` |
| `mypy src/ops` | `Success: no issues found` |
| `python scripts/build_docs_site.py` | `wrote 32 pages`, 0 broken links |
| `python scripts/preflight.py` | no `FAIL` lines |
| `ops doctor` | checks listed, no critical failure |
| `ops status` | running gateway + healthy |
| `ops models refresh` | cached models for enabled providers |
| `ops smoke --provider X` | short completion, no key leak |
| `ops verify --root . --check test` | verifier result with exit status |
| `python scripts/build_part11_report.py` | report + CSV + SVG regenerated |

---

## 14. Timeline and decision gates

| Gate | When | Pass condition |
|---|---|---|
| G1 Local green | Day 0 | tests, lint, types, docs build, preflight pass |
| G2 First provider | Day 0–1 | one local + one hosted smoke test pass |
| G3 Real task | Day 1 | one real task completes and is explained |
| G4 Docs/release | Week 1 | Pages live; clean-machine release verified |
| G5 Trials | Week 1–2 | 5 users install; top 3 issues fixed |
| G6 Live result | Week 2–3 | live matrix + report published honestly |
| G7 Paper/DOI | Week 3–4 | citations verified; DOI minted |
| G8 Business | Week 4–12 | 100 installs + retention + a chosen path |

If a gate fails, stop and fix before spending money or posting publicly.

---

## 15. Do-not-do list

- Do not commit keys, `.env`, tokens, or private paths.
- Do not rotate accounts, pool keys, resell quota, or evade limits.
- Do not claim a benchmark win, users, revenue, stars, or a valuation you have not measured.
- Do not send paid spend without consent and a cap.
- Do not invent provider limits; use `UNKNOWN` and a source URL.
- Do not submit the paper with `[CITE]` markers or unverified numbers.
- Do not post publicly, tag a release, or send outreach without owner approval.

---

## 16. Honest expectations

- The product is a credible beta; the evaluation is not yet evidence of an advantage.
- Revenue in the first 2–3 months is likely small or zero.
- The realistic near-term wins are: 5 real users, one honest live result, a live docs site, a
  tagged release, a DOI, and a few useful conversations.
- A sale or funding depends on 60–90 days of users and metrics, not on the 12-day build alone.

---

## 17. Link index

- Setup and commands: `README.md`, `docs/guides/quickstart.md`
- Providers: `docs/guides/providers.md`, `docs/guides/provider-onboarding.md`
- Agents: `docs/guides/connect-agents.md`
- Privacy/secrets: `docs/guides/privacy.md`, `docs/guides/secrets.md`, `SECURITY.md`
- Release: `docs/RELEASE_CHECKLIST.md`
- Operations: `docs/OPERATOR_RUNBOOK.md`
- Evaluation: `docs/reports/part11.md`, `docs/LIMITATIONS.md`, `eval/PREREGISTRATION.md`
- Paper: `paper/ops.md`, `paper/README.md`
- Business: `business/one_pager.md`, `business/pitch_deck.md`, `business/dataroom/`,
  `business/outreach_list.md`, `business/plan_30_60_90.md`
- Support: `docs/SUPPORT.md`, `docs/FAQ.md`, `docs/GLOSSARY.md`
