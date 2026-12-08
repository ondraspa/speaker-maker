#!/usr/bin/env bash
# Build native macOS .dmg installer (drag Speaker Studio CAD.app -> Applications)
set -euo pipefail

VERSION="${1:-1.0.0}"
ARCH="${2:-$(uname -m)}"
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APP_PATH="${REPO_ROOT}/dist/Speaker Studio CAD.app"
OUT_DIR="${REPO_ROOT}/release"
STAGE_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "${STAGE_DIR}"
}
trap cleanup EXIT

if [[ ! -d "${APP_PATH}" ]]; then
  echo "ERROR: ${APP_PATH} not found. Run PyInstaller first." >&2
  exit 1
fi

mkdir -p "${OUT_DIR}"

# Ad-hoc sign nested binaries and .app bundle so Apple Silicon/Intel macOS runs cleanly without binary corruption errors
echo "Ad-hoc signing ${APP_PATH} ..."
codesign --force --deep --sign - "${APP_PATH}" || true

# Stage clean drag-to-Applications layout
cp -R "${APP_PATH}" "${STAGE_DIR}/Speaker Studio CAD.app"
ln -s /Applications "${STAGE_DIR}/Applications"

DMG_NAME="SpeakerStudioCAD-${VERSION}-macos-${ARCH}.dmg"
DMG_PATH="${OUT_DIR}/${DMG_NAME}"
rm -f "${DMG_PATH}"

echo "Creating compressed DMG: ${DMG_PATH} ..."
hdiutil create \
  -volname "Speaker Studio CAD ${VERSION}" \
  -srcfolder "${STAGE_DIR}" \
  -ov \
  -format UDZO \
  -imagekey zlib-level=9 \
  "${DMG_PATH}"

echo "Built macOS installer: ${DMG_PATH} ($(du -h "${DMG_PATH}" | awk '{print $1}'))"
