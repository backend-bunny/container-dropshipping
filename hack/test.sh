#!/usr/bin/env bash
# Load out/<component>/<arch>/image.tar (arch: $ARCH, default this machine's)
# into Docker and run components/<component>/test.sh against it. The image
# runs natively, so test each arch on a host of that arch. The component's
# upstream version is passed as $VERSION.
# Usage: hack/test.sh <component>
set -euo pipefail
cd "$(dirname "$0")/.."
source hack/lib.sh

c=${1:?usage: hack/test.sh <component>}
dir=$(component_dir "$c")
tar=out/$c/$ARCH/image.tar

# apko may suffix the tag (e.g. ":build-amd64"), so use the name docker reports.
image=$(docker load --input "$tar" | sed -n 's/^Loaded image: //p' | head -n1)
if [[ -z $image ]]; then
  echo "FAIL: docker load reported no image for $tar" >&2
  exit 1
fi
echo "testing $image"

# Every image must run as the numeric non-root UID (restricted Pod Security).
user=$(docker image inspect --format '{{.Config.User}}' "$image")
if [[ $user != 65532 && $user != 65532:65532 ]]; then
  echo "FAIL: image user is '$user', want 65532" >&2
  exit 1
fi

# Standard OCI annotations, which apko also writes as config labels.
labels=$(docker image inspect --format '{{json .Config.Labels}}' "$image")
required=(title description licenses url)
[[ -z $(component_version "$c") ]] || required+=(version)
for key in "${required[@]}"; do
  if ! jq -e --arg k "org.opencontainers.image.$key" '.[$k] // "" | length > 0' \
    <<<"$labels" >/dev/null; then
    echo "FAIL: missing label org.opencontainers.image.$key (set it in apko.yaml annotations)" >&2
    exit 1
  fi
done

if [[ -x $dir/test.sh ]]; then
  VERSION=$(component_version "$c") "$dir/test.sh" "$image"
fi
echo "PASS: $c"
