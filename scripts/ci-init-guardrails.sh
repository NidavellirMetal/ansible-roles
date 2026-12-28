#!/bin/sh
# Populate the docs/guardrails gitlink. GITHUB_TOKEN cannot read the private
# pirlruc/guardrails repository. The token is applied only to this command
# (CI-025: it is not written into git config).
set -eu

ROOT="$(git rev-parse --show-toplevel)"
cd "${ROOT}"

if [ -z "${GUARDRAILS_READ_TOKEN:-}" ]; then
	echo "GUARDRAILS_READ_TOKEN is required to fetch docs/guardrails" >&2
	exit 1
fi

# By environment, because every process of the machine can read program arguments.
GIT_CONFIG_COUNT=1 \
	GIT_CONFIG_KEY_0="url.https://x-access-token:${GUARDRAILS_READ_TOKEN}@github.com/pirlruc/guardrails.git.insteadOf" \
	GIT_CONFIG_VALUE_0="https://github.com/pirlruc/guardrails.git" \
	git submodule update --init docs/guardrails

test -f docs/guardrails/ansible/profile.thresholds.yml
echo "docs/guardrails $(git -C docs/guardrails rev-parse HEAD)"
