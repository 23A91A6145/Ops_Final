#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

for pair in \
  "ops.yaml.example:ops.yaml" \
  "limits.yaml.example:limits.yaml" \
  "provider_training.yaml.example:provider_training.yaml"; do
  src="${pair%%:*}"
  dst="${pair##*:}"
  if [[ -f "$src" && ! -f "$dst" ]]; then
    cp "$src" "$dst"
    echo "created $dst from $src"
  fi
done
