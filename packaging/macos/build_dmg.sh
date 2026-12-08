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
sync
# Retry hdiutil create up to 5 times to handle macOS CI Spotlight/XProtect transient "Resource busy" locks
DMG_OK=0
for attempt in 1 2 3 4 5; do
  if hdiutil create \
    -volname "Speaker Studio CAD ${VERSION}" \
    -srcfolder "${STAGE_DIR}" \
    -ov \
    -format UDZO \
    -imagekey zlib-level=9 \
    "${DMG_PATH}"; then
    DMG_OK=1
    break
  fi
  echo "hdiutil attempt ${attempt} failed (likely transient Resource busy); retrying in 5s ..."
  rm -f "${DMG_PATH}"
  sleep 5
done

if [[ "${DMG_OK}" -ne 1 ]]; then
  echo "ERROR: hdiutil failed after 5 attempts." >&2
  exit 1
fi

echo "Built macOS installer: ${DMG_PATH} ($(du -h "${DMG_PATH}" | awk '{print $1}'))"
