#!/usr/bin/env bash
# Print the CI build matrix for a JSON array of components (hack/discover.sh's
# output): one {component, arch, runner} entry per component and architecture
# in its apko.yaml. Each arch builds natively on a runner of that arch.
# Usage: hack/matrix.sh '["haproxy","python"]'
set -euo pipefail
cd "$(dirname "$0")/.."
source hack/lib.sh

declare -A runners=([x86_64]=ubuntu-26.04 [aarch64]=ubuntu-26.04-arm)

while read -r c; do
  while read -r arch; do
    if [[ -z ${runners[$arch]:-} ]]; then
      echo "error: $c lists arch '$arch' with no runner (add it to hack/matrix.sh)" >&2
      exit 1
    fi
    jq -cn --arg c "$c" --arg a "$arch" --arg r "${runners[$arch]}" \
      '{component: $c, arch: $a, runner: $r}'
  done < <(component_archs "$c")
done < <(jq -r '.[]' <<<"${1:?usage: hack/matrix.sh <components-json>}") | jq -cs '.'
