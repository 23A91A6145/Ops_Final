# Dependencies and SBOM

Machine-readable dependency data is produced by the release workflow, not hand-maintained here.

## Where to find it

- `pyproject.toml` — declared runtime and development dependencies.
- `desktop/package.json`, `web/studio/package.json`, `extensions/vscode/package.json` — app
  dependencies.
- `.github/workflows/release.yml` — builds a CycloneDX SBOM (`cyclonedx-py environment`) and
  runs `pip-audit`; both are attached to the GitHub Release.
- `THIRD_PARTY_NOTICES.md` — convenience licence summary for direct dependencies.

## Generate locally

```bash
python -m pip install -e ".[dev]"
python -m pip install cyclonedx-bom pip-audit
cyclonedx-py environment -o sbom-local.cdx.json
pip-audit
```

## Policy

- No new dependency without a stated reason in the pull request.
- Prefer the standard library for small tasks (the docs site and some scripts are stdlib-only).
- Re-check audits before a release; do not ship with known high-severity findings unaddressed.

## Known limits

- The SBOM reflects one environment; platform-specific wheels may differ.
- Transitive licences are not all enumerated in `THIRD_PARTY_NOTICES.md`; use the SBOM for the
  authoritative list.
