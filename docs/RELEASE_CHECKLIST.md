# Release checklist

Do not tag, publish, or post anything until every box is checked and the owner approves. A
release is a promise; the numbers in it must be true.

## 0. Preconditions

- [ ] `git status` is clean and you are on the release branch.
- [ ] `CHANGELOG.md` has a dated entry for this version.
- [ ] Version is consistent in `pyproject.toml`, `src/ops/__init__.py`, `CITATION.cff`, and
      `.zenodo.json`.
- [ ] `README.md` status line matches reality (no unmeasured claims).
- [ ] `docs/LIMITATIONS.md` states the evaluation is synthetic (or the live result, if run).
- [ ] No secrets in the tree: `git grep -nE "sk-|ghp_|AKIA|Bearer [A-Za-z0-9]"` returns nothing
      sensitive; `.env` is untracked.

## 1. Local verification (must all pass)

```bash
. .venv/bin/activate
pytest -q
ruff check . && ruff format --check .
mypy src/ops
python scripts/build_docs_site.py
python scripts/preflight.py
git diff --check
```

- [ ] All tests pass.
- [ ] Lint and format clean.
- [ ] Types clean.
- [ ] Docs build with zero broken internal links.
- [ ] Preflight has no `FAIL`.

## 2. Clean-machine build

Run in a fresh container or VM (no venv, no cache):

```bash
python3 -m venv /tmp/ops-clean
. /tmp/ops-clean/bin/activate
python -m pip install -e ".[dev]"
pytest -q
OPS_PACKAGE_MODE=source bash scripts/package_linux.sh
cd dist && sha256sum -c SHA256SUMS
tar -tzf ops-*.tar.gz >/dev/null && cd ..
```

- [ ] Install works from scratch.
- [ ] Archive builds and its checksum verifies.
- [ ] Archive extracts and `install.sh` runs in a temp prefix.

Repeat on each platform you will claim (`scripts/package_macos.sh`,
`scripts/package_windows.ps1`). Only mark a platform `tested` if you actually built and ran it.

## 3. Docs and downloads

```bash
python scripts/build_docs_site.py
python -m http.server 8080 --directory build/docs-site
python scripts/update_downloads.py --tag v0.1.0 --tested linux
```

- [ ] Preview the site; click every nav link and the download page.
- [ ] `web/site/downloads.json` points at the correct tag/repository and only `tested` platforms.
- [ ] GitHub Pages is set to **Source: GitHub Actions**.
- [ ] The `docs` workflow passes on the release branch.

## 4. Tag and release (owner approval required)

```bash
git add -A
git commit -m "release: v0.1.0"
git tag v0.1.0
git push origin <branch>
git push origin v0.1.0
```

- [ ] `release.yml` succeeds (build, SBOM, checksums).
- [ ] The GitHub Release exists with archives and `SHA256SUMS`.
- [ ] Download the release archive from GitHub and install it once.

## 5. Post-release

- [ ] Update `web/site/downloads.json` with the real artifact URLs and commit.
- [ ] Announce only what is verified: local gateway, free/local/paid routing, docs, download.
- [ ] Do not claim a benchmark win, users, revenue, or stars you have not measured.
- [ ] Open a retro issue with the top three fixes for the next release.

## Rollback

If a release is broken:

1. Mark the GitHub Release as a pre-release or draft.
2. Publish a patch tag with the fix; never move a published tag.
3. Note the issue in `CHANGELOG.md` and `SECURITY.md` if it is security-relevant.
