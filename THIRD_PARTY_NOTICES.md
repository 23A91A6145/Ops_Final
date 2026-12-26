# Third-party notices

Ops is MIT licensed. It depends on third-party packages with their own licences. This file is a
convenience summary of the **direct** runtime and development dependencies declared in
`pyproject.toml`; it is not legal advice. Verify the exact licence and copyright text from each
installed package's metadata before redistribution.

The release workflow produces a CycloneDX SBOM (`sbom-*.cdx.json`) and runs `pip-audit`, which
are the authoritative machine-readable sources for a given build.

## Runtime dependencies

| Package | Typical licence | Project |
|---|---|---|
| fastapi | MIT | https://github.com/fastapi/fastapi |
| uvicorn | BSD-3-Clause | https://github.com/encode/uvicorn |
| httpx | BSD-3-Clause | https://github.com/encode/httpx |
| pydantic | MIT | https://github.com/pydantic/pydantic |
| pydantic-settings | MIT | https://github.com/pydantic/pydantic-settings |
| PyYAML | MIT | https://github.com/yaml/pyyaml |
| typer | MIT | https://github.com/fastapi/typer |
| sqlalchemy | MIT | https://github.com/sqlalchemy/sqlalchemy |
| keyring | MIT | https://github.com/jaraco/keyring |
| cryptography | Apache-2.0 OR BSD-3-Clause | https://github.com/pyca/cryptography |
| rich | MIT | https://github.com/Textualize/rich |

## Development dependencies

| Package | Typical licence |
|---|---|
| pytest | MIT |
| pytest-asyncio | Apache-2.0 |
| ruff | MIT |
| mypy | MIT |
| pre-commit | MIT |
| types-PyYAML | Apache-2.0 |

## Frontend and app dependencies

- The desktop shell uses Tauri and its plugins (MIT/Apache-2.0); see `desktop/package.json` and
  the generated lockfile.
- The Studio PWA and VS Code extension use the packages declared in their `package.json` files.

## Data and services

- Ops does not bundle model weights or provider content.
- Provider names and model names are trademarks of their owners. Ops "works with" those
  services; it is not affiliated with or endorsed by them.
- The evaluation suite is locally authored for this project. Benchmark sources, when added, must
  carry their own attribution and licence.

## Verifying

```bash
python -m pip install -e ".[dev]"
pip-audit
```

Then read the SBOM attached to the GitHub Release for the exact resolved versions.
