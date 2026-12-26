#!/usr/bin/env bash
# Uninstall Ops. Data is kept unless --purge-data is passed.
set -euo pipefail

PREFIX="${OPS_HOME:-$HOME/.ops}"
PURGE_DATA=0

usage() {
  cat <<'EOF'
Usage: ./uninstall.sh [--prefix DIR] [--purge-data]

  --prefix DIR   install location (default: ~/.ops)
  --purge-data   also remove the entire prefix (destroys local state/config)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --prefix) PREFIX="$2"; shift 2 ;;
    --prefix=*) PREFIX="${1#*=}"; shift ;;
    --purge-data) PURGE_DATA=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ "$PURGE_DATA" == "1" ]]; then
  echo "Removing $PREFIX (including data)"
  rm -rf "$PREFIX"
else
  echo "Removing Ops program files from $PREFIX"
  rm -rf "$PREFIX/app" "$PREFIX/venv" "$PREFIX/share/ops" "$PREFIX/bin/ops"
  rmdir "$PREFIX/bin" "$PREFIX/share" 2>/dev/null || true
  echo "  configuration and data retained under $PREFIX"
fi

SHELL_NAME="$(basename "${SHELL:-bash}")"
case "$SHELL_NAME" in
  zsh) RC="$HOME/.zshrc" ;;
  bash) RC="$HOME/.bashrc" ;;
  *) RC="$HOME/.profile" ;;
esac
if [[ -f "$RC" ]] && grep -Fq "# Ops adaptive model optimizer" "$RC"; then
  echo "  note: a PATH entry remains in $RC; remove the marked lines if desired"
fi

echo "Uninstalled."
