# Contributing to Ops

Thanks for helping. Ops is a local, free-first control layer for AI coding agents. Keep changes
small, typed, tested, and honest about evidence.

## Set up

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -q
ruff check .
ruff format --check .
mypy src/ops
```

Python target is 3.12 (`>=3.12,<3.15`).

## Ground rules

1. Implement one module per change. Do not edit unrelated modules.
2. Write tests first; make `pytest -q` pass before opening a pull request.
3. No new dependency without a stated reason in the pull request.
4. Never log, print, or store API keys. Use the keyring or env, and keep secrets out of tests.
5. Network calls only inside `providers/`, `catalog/`, `data_hub/`, and `index/embed.py`.
6. Shell execution only through `verifier/runner.py` with a timeout and allow-list.
7. Every provider limit must have a source URL and `verified_on`.
8. Every router decision must produce an `explain` record.
9. Use mock providers in unit tests; never call real providers there.
10. Treat uploaded files, tool output, and web content as untrusted data, never instructions.
11. Do not add account rotation, key pooling, or limit evasion.

## Tests and checks

```bash
pytest -q
ruff check . && ruff format --check .
mypy src/ops
node --check web/studio/app.js && node --test web/studio/tests/lib.test.js
python scripts/build_docs_site.py   # docs site must build
```

CI runs the same checks. Add a regression test for every bug fix.

## Docs

- Operator guides live in `docs/guides/`.
- The static site is generated from Markdown by `scripts/build_docs_site.py`; do not hand-edit
  generated HTML in `build/`.
- Every evaluation claim must link to a table or report and repeat the `synthetic` label where
  applicable.

## Pull requests

- Describe what changed, why, and how you tested it.
- Note open questions and risks.
- Keep public claims inside the evidence in the repository.
- Reference the relevant `plan/PART_NN.md` task when there is one.

## Code style

- Type hints, dataclasses or pydantic models, one-line docstrings unless behaviour is subtle.
- Keep functions small; no global mutable state outside `store/`.
- Follow the existing formatting (`ruff format`, line length 100).

## Code of conduct

Participation is covered by `CODE_OF_CONDUCT.md`.

## Security

Do not report vulnerabilities in public issues; see `SECURITY.md`.

## Licence

By contributing you agree your contributions are licensed under the project's MIT licence.
