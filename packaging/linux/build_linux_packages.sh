#!/usr/bin/env bash
# Build Debian (.deb), Fedora/RHEL (.rpm), and Arch Linux (.pkg.tar.zst) installable packages via nfpm
set -euo pipefail

VERSION="${1:-1.0.0}"
ARCH="${2:-amd64}"
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT_DIR="${REPO_ROOT}/release"
mkdir -p "${OUT_DIR}"

export APP_VERSION="${VERSION}"
export NFPM_ARCH="${ARCH}"

RPM_ARCH="x86_64"
if [[ "${ARCH}" == "arm64" ]]; then
  RPM_ARCH="aarch64"
fi

chmod +x "${REPO_ROOT}/dist/speaker-studio-cad/speaker-studio-cad"
chmod +x "${REPO_ROOT}/packaging/linux/postinstall.sh"

cd "${REPO_ROOT}/packaging/linux"

echo "Building Debian/Ubuntu .deb package ..."
nfpm package --config nfpm.yaml --packager deb --target "${OUT_DIR}/speaker-studio-cad_${VERSION}_${ARCH}.deb"

echo "Building Fedora/RHEL/openSUSE .rpm package ..."
nfpm package --config nfpm.yaml --packager rpm --target "${OUT_DIR}/speaker-studio-cad-${VERSION}-1.${RPM_ARCH}.rpm"

echo "Building Arch Linux .pkg.tar.zst package ..."
nfpm package --config nfpm.yaml --packager archlinux --target "${OUT_DIR}/speaker-studio-cad-${VERSION}-1-${RPM_ARCH}.pkg.tar.zst"

ls -lh "${OUT_DIR}"/speaker-studio-cad*
