#!/usr/bin/env bash
# Install Ops without sudo. Existing configuration is never overwritten.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${OPS_HOME:-$HOME/.ops}"
ADD_PATH=0

usage() {
  cat <<'EOF'
Usage: ./install.sh [--prefix DIR] [--add-path] [--no-path]

  --prefix DIR   install under DIR (default: ~/.ops)
  --add-path     append DIR/bin to PATH in your shell rc file (with consent)
  --no-path      do not suggest a PATH change
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --prefix) PREFIX="$2"; shift 2 ;;
    --prefix=*) PREFIX="${1#*=}"; shift ;;
    --add-path) ADD_PATH=1; shift ;;
    --no-path) ADD_PATH=0; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

APP_DIR="$PREFIX/app"
BIN_DIR="$PREFIX/bin"

if [[ "$ADD_PATH" == "1" ]]; then
  case "$PREFIX" in
    "$HOME"/*) ;;
    *) echo "error: --add-path only supports a prefix under \$HOME" >&2; exit 2 ;;
  esac
fi

echo "Installing Ops into $PREFIX"
mkdir -p "$PREFIX" "$BIN_DIR"

if [[ -x "$HERE/app/ops" ]]; then
  echo "  mode: bundled binary"
  rm -rf "$APP_DIR"
  cp -R "$HERE/app" "$APP_DIR"
  cat > "$BIN_DIR/ops" <<EOF
#!/usr/bin/env bash
exec "$APP_DIR/ops" "\$@"
EOF
  chmod +x "$BIN_DIR/ops"
elif [[ -f "$HERE/pyproject.toml" ]]; then
  echo "  mode: source (creating virtualenv)"
  if ! command -v python3 >/dev/null 2>&1; then
    echo "error: python3 is required for the source install" >&2
    exit 1
  fi
  python3 -m venv "$PREFIX/venv"
  "$PREFIX/venv/bin/python" -m pip install --upgrade pip >/dev/null 2>&1 || true
  "$PREFIX/venv/bin/python" -m pip install "$HERE"
  SHARE="$PREFIX/share/ops"
  rm -rf "$SHARE"
  mkdir -p "$SHARE"
  for item in web data_hub; do
    if [[ -d "$HERE/$item" ]]; then
      cp -R "$HERE/$item" "$SHARE/$item"
    fi
  done
  cat > "$BIN_DIR/ops" <<EOF
#!/usr/bin/env bash
export OPS_RESOURCE_ROOT="$SHARE"
exec "$PREFIX/venv/bin/ops" "\$@"
EOF
  chmod +x "$BIN_DIR/ops"
else
  echo "error: no bundled app or source tree found in $HERE" >&2
  exit 1
fi

echo "  binary: $BIN_DIR/ops"
echo "  existing configuration and data were left untouched"

if [[ "$ADD_PATH" == "1" ]]; then
  SHELL_NAME="$(basename "${SHELL:-bash}")"
  case "$SHELL_NAME" in
    zsh) RC="$HOME/.zshrc" ;;
    bash) RC="$HOME/.bashrc" ;;
    *) RC="$HOME/.profile" ;;
  esac
  MARKER="# Ops adaptive model optimizer"
  if [[ -f "$RC" ]] && grep -Fq "$MARKER" "$RC"; then
    echo "  PATH entry already present in $RC"
  else
    {
      echo ""
      echo "$MARKER"
      echo "case \":\$PATH:\" in *\":$BIN_DIR:\"*) ;; *) export PATH=\"$BIN_DIR:\$PATH\" ;; esac"
    } >> "$RC"
    echo "  added $BIN_DIR to PATH in $RC (restart your shell)"
  fi
else
  echo "  add to PATH: export PATH=\"$BIN_DIR:\$PATH\""
fi

if [[ -x "$BIN_DIR/ops" ]]; then
  echo -n "  self-test: "
  "$BIN_DIR/ops" --version
fi

echo "Installed. Run: $BIN_DIR/ops --help"
