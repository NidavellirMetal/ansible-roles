#!/bin/sh
# SC-DEP-004: every submodule must be at the commit of the annotated tag named here.
# The scaffold sync overwrites check-submodule-pins.sh, and that script knows only
# docs/guardrails, so the other submodules are listed in this file.
set -eu

ROOT="$(git rev-parse --show-toplevel)"
cd "${ROOT}"

sh scripts/check-submodule-pins.sh

# path tag commit
PINS=".github/scaffold 1.23.0 6147210a9d803e4d94833f325843cd50dc27fa9b"

failed=0
known="docs/guardrails"
while read -r path tag expect; do
	known="${known} ${path}"
	actual="$(git rev-parse "HEAD:${path}")"
	if [ "${actual}" = "${expect}" ]; then
		echo "SC-DEP-004: ${path} @ ${tag} (${expect})"
	else
		echo "SC-DEP-004: ${path} gitlink ${actual} != ${tag} ${expect}" >&2
		failed=1
	fi
done <<EOF
${PINS}
EOF

for path in $(git ls-tree -r HEAD | awk '$2 == "commit" {print $4}'); do
	case " ${known} " in
	*" ${path} "*) ;;
	*)
		echo "SC-DEP-004: submodule ${path} has no expected tag in scripts/check-all-pins.sh" >&2
		failed=1
		;;
	esac
done
exit "${failed}"
