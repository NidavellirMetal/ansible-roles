#!/usr/bin/env bash
# Cloud Agent toolchain on Cursor's default image.
#
# Molecule against Ubuntu 26.04 and SLES 16 runs in .devcontainer/ (Docker-in-Docker)
# and in GitHub Actions. This script does not install a Docker daemon.
# requirements.txt and requirements.yml are the version source (CI-039).
set -euo pipefail

VENV="${ANSIBLE_VENV:-$HOME/.venv/ansible}"

if ! python3 -c 'import ensurepip' >/dev/null 2>&1; then
	sudo apt-get update -qq
	sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3.12-venv
fi

if [ ! -x "$VENV/bin/python" ]; then
	python3 -m venv "$VENV"
fi

"$VENV/bin/pip" install --quiet --require-hashes -r requirements.txt
"$VENV/bin/ansible-galaxy" collection install -r requirements.yml

for tool in "$VENV"/bin/ansible "$VENV"/bin/ansible-* \
	"$VENV"/bin/ansible-lint "$VENV"/bin/yamllint "$VENV"/bin/molecule; do
	[ -e "$tool" ] && sudo ln -sf "$tool" /usr/local/bin/
done

echo "Ansible toolchain ready:"
"$VENV/bin/ansible" --version | head -1
"$VENV/bin/ansible-lint" --version | head -1
"$VENV/bin/yamllint" --version
"$VENV/bin/molecule" --version | head -1
