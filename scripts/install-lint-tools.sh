#!/bin/sh
# Install the lint programs that the pinned commondevops commit names. Versions,
# checksums and the comparison with an older copy on PATH come from that commit.
# LINT_TOOLS is a comma-separated list.
set -eu

ROOT="$(git rev-parse --show-toplevel)"
cd "${ROOT}"

PINS="$(sed -n 's|.*uses: *pirlruc/commondevops/\.github/workflows/[^@]*@\([0-9a-f]\{40\}\).*|\1|p' .github/workflows/ci.yml | sort -u)"
if [ "$(printf '%s\n' "${PINS}" | grep -c .)" -ne 1 ]; then
	echo "error: ci.yml must pin commondevops at exactly one commit. Found: ${PINS:-none}" >&2
	exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT
git -C "${work}" init -q
git -C "${work}" fetch -q --depth 1 https://github.com/pirlruc/commondevops.git "${PINS}"
git -C "${work}" checkout -q --detach FETCH_HEAD
INSTALL_ONLY="${LINT_TOOLS:-hadolint,shellcheck,actionlint}" bash "${work}/scripts/install-common-tools.sh"

if [ -n "${GITHUB_PATH:-}" ]; then
	echo "${HOME}/.local/bin" >>"${GITHUB_PATH}"
fi
