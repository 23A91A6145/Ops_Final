#!/usr/bin/env bash
# Build a portable macOS archive for Ops (unsigned, CLI + Studio).
# The Tauri desktop .app/dmg is built separately from desktop/.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${OPS_VERSION:-$(PYTHONPATH="$ROOT/src" python3 -c 'import ops; print(ops.__version__)')}"
ARCH="${OPS_ARCH:-$(uname -m)}"
MODE="${OPS_PACKAGE_MODE:-auto}"
NAME="ops-${VERSION}-macos-${ARCH}"
BUILD_ROOT="${ROOT}/build/macos"
STAGE="${BUILD_ROOT}/${NAME}"
DIST="${ROOT}/dist"

if [[ "$MODE" == "auto" ]]; then
  if python3 -c 'import PyInstaller' >/dev/null 2>&1; then
    MODE="pyinstaller"
  else
    MODE="source"
  fi
fi

if [[ "$MODE" == "pyinstaller" ]] && ! python3 -c 'import PyInstaller' >/dev/null 2>&1; then
  echo "error: PyInstaller is not installed. Run: python3 -m pip install pyinstaller" >&2
  exit 1
fi

echo "Packaging Ops ${VERSION} for macos-${ARCH} (mode: ${MODE})"
rm -rf "${STAGE}"
mkdir -p "${STAGE}" "${DIST}"

if [[ "$MODE" == "pyinstaller" ]]; then
  python3 -m PyInstaller \
    --noconfirm --clean --onedir --name ops \
    --distpath "${STAGE}" \
    --workpath "${ROOT}/build/pyinstaller-work" \
    --specpath "${ROOT}/build/pyinstaller-spec" \
    --paths "${ROOT}/src" \
    --add-data "${ROOT}/web/studio:web/studio" \
    --add-data "${ROOT}/data_hub:data_hub" \
    --collect-submodules uvicorn \
    --collect-submodules keyring \
    --collect-submodules sqlalchemy \
    --hidden-import uvicorn.logging \
    --hidden-import uvicorn.loops.auto \
    --hidden-import uvicorn.protocols.http.auto \
    --hidden-import uvicorn.protocols.websockets.auto \
    --hidden-import uvicorn.lifespan.on \
    "${ROOT}/scripts/ops_entry.py"
  mv "${STAGE}/ops" "${STAGE}/app"
else
  for file in pyproject.toml LICENSE README.md CHANGELOG.md SECURITY.md CITATION.cff \
    ops.yaml.example limits.yaml.example provider_training.yaml.example; do
    cp "${ROOT}/${file}" "${STAGE}/"
  done
  tar -C "${ROOT}" \
    --exclude='__pycache__' --exclude='*.pyc' --exclude='.pytest_cache' \
    -cf - src web data_hub docs deployment scripts/preflight.py \
    | tar -C "${STAGE}" -xf -
fi

for file in ops.yaml.example limits.yaml.example provider_training.yaml.example; do
  if [[ ! -f "${STAGE}/${file}" ]]; then
    cp "${ROOT}/${file}" "${STAGE}/"
  fi
done
cp "${ROOT}/scripts/install.sh" "${STAGE}/install.sh"
cp "${ROOT}/scripts/uninstall.sh" "${STAGE}/uninstall.sh"
cp "${ROOT}/scripts/README-package.txt" "${STAGE}/README.txt"
chmod +x "${STAGE}/install.sh" "${STAGE}/uninstall.sh"
printf '%s\n' "${VERSION}" > "${STAGE}/VERSION"

cat >> "${STAGE}/README.txt" <<'EOF'

macOS note
----------
This archive is unsigned. If Gatekeeper quarantines it, either right-click and
choose Open once, or run: xattr -dr com.apple.quarantine <extracted-dir>
Treat this build as EXPERIMENTAL until a human has tested it on real hardware.
EOF

ARCHIVE="${DIST}/${NAME}.tar.gz"
tar -C "${BUILD_ROOT}" -czf "${ARCHIVE}" "${NAME}"

(
  cd "${DIST}"
  rm -f SHA256SUMS
  if command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$(basename "${ARCHIVE}")" > SHA256SUMS
  else
    sha256sum "$(basename "${ARCHIVE}")" > SHA256SUMS
  fi
)

echo "created ${ARCHIVE}"
echo "created ${DIST}/SHA256SUMS"
echo "note: unsigned archive; label as EXPERIMENTAL until tested on real macOS."
