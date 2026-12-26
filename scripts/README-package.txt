Ops — Adaptive Model Optimizer
==============================

Quick start (Linux, no sudo):

  tar -xzf ops-<version>-linux-x86_64.tar.gz
  cd ops-<version>-linux-x86_64
  ./install.sh
  ~/.ops/bin/ops --help
  ~/.ops/bin/ops start --mock
  curl http://127.0.0.1:8787/healthz

Install options:

  ./install.sh --prefix /path/to/dir    install somewhere other than ~/.ops
  ./install.sh --add-path               append <prefix>/bin to PATH (asks by writing
                                        a marked block to your shell rc file)

Uninstall:

  ./uninstall.sh                remove program files, keep configuration/data
  ./uninstall.sh --purge-data   remove the entire prefix

Notes
-----
- The bundled build does not include provider keys. Run `ops keys set <provider>`
  or export the documented environment variables.
- Source archives include docs, deployment examples, and
  `ops.yaml.example` / `limits.yaml.example` / `provider_training.yaml.example`.
- The gateway binds to 127.0.0.1 by default. Non-loopback binding requires a
  password; see docs/guides/remote.md and docs/guides/production.md.
- This archive is EXPERIMENTAL until it has passed the clean-container smoke
  test on your distribution. Verify with `ops --version` and
  `ops start --mock` before relying on it.
