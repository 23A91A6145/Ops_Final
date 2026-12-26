# Preprint submission package

This folder holds the preprint draft and the checklist to make it submittable. Nothing here has
been submitted or posted.

## Files

- `ops.md` — the draft. It follows the outline in `plan/OPS_PROMPT_PLAN.md` section 11.
- `README.md` — this checklist.

## Hard rules

1. **No invented citations.** `ops.md` contains `[CITE: ...]` markers. Replace each with a real,
   verified bibliographic entry before submission. Do not submit with markers in place.
2. **No invented numbers.** Every number must trace to `eval/` or `docs/reports/`. The current
   evaluation is synthetic; keep the synthetic label in the abstract and results.
3. **No win claim.** The current result is a no-win. Do not describe Ops as beating best-single.
4. **Captions** must state `n`, date, and quota budget, and repeat "synthetic" where applicable.

## Citation checklist

Verify each of these against the actual paper/project page (title, authors, year, venue, URL,
DOI/arXiv id) before writing the final References section:

- [ ] FrugalGPT (cascades / cost-aware LLM calls)
- [ ] RouteLLM (learned strong/weak routing)
- [ ] RouterBench (routing benchmark)
- [ ] LLMRouterBench (routing evaluation survey)
- [ ] SWE-bench (repository-level software tasks)
- [ ] SWE-bench Lite (subset)
- [ ] LiteLLM (OpenAI-compatible proxy/gateway)
- [ ] OpenCode documentation (agent client configuration)

Add any related work you actually read. Remove anything you cannot verify.

## Submission options

- **arXiv** (cs.SE, or cs.AI/cs.LG): needs author registration and may need endorsement.
  Categories and endorsement policy change — check the current arXiv pages.
- **Zenodo DOI**: this repo contains both `.zenodo.json` and `CITATION.cff`. On Zenodo,
  `.zenodo.json` takes precedence, so keep the two consistent. Mint the DOI for code + data.
- **Workshops / short papers / tool-demo tracks**: check each call for papers; only submit where
  the evidence fits.

## Before submitting

```bash
pytest -q
ruff check . && ruff format --check .
mypy src/ops
python scripts/build_part11_report.py
python scripts/build_docs_site.py
```

1. Replace all `[CITE]` markers and confirm every fact against the source.
2. Re-read `docs/LIMITATIONS.md` and copy the relevant caveats into "Threats to validity".
3. Confirm the suite hash matches the report.
4. Have a second person read the draft for overclaiming.
5. Only then create an arXiv/Zenodo submission, with explicit owner approval.

## Related artifacts

- `eval/PREREGISTRATION.md`
- `docs/reports/part11.md`
- `docs/reports/part11_performance.json`
- `docs/LIMITATIONS.md`
- `CITATION.cff`, `.zenodo.json`, `THIRD_PARTY_NOTICES.md`
