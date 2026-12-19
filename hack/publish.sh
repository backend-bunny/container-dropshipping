#!/usr/bin/env bash
# Push a component built by hack/build.sh (same packages, same build locks) to
# $REGISTRY/<component> under its tags, as one multi-arch index covering every
# arch in apko.yaml, and write the pushed index digest to out/<component>/digest.
# Needs out/<component>/<arch>/ and packages/<arch>/ for every arch: CI builds
# each natively on its own runner and gathers them first.
# With DRY_RUN=1, only print the tags (and check the arch built here).
# Tags: <version>, <version>-<YYYYMMDD> (when there is an upstream version)
# and sha-<short commit>. Consumers pin by digest.
# Usage: hack/publish.sh <component>
set -euo pipefail
cd "$(dirname "$0")/.."
source hack/lib.sh

c=${1:?usage: hack/publish.sh <component>}
dir=$(component_dir "$c")
out=out/$c
mapfile -t archs < <(component_archs "$c")
check=("${archs[@]}")
[[ -z ${DRY_RUN:-} ]] || check=("$ARCH")
for arch in "${check[@]}"; do
  [[ -f $out/$arch/build.lock.json ]] || {
    echo "error: $out/$arch/build.lock.json missing: run hack/build.sh $c on a $arch host first" >&2
    exit 1
  }
done

version=$(component_version "$c")
commit=$(git rev-parse --short=7 HEAD)
refs=()
if [[ -n $version ]]; then
  refs+=("$REGISTRY/$c:$version" "$REGISTRY/$c:$version-$(date -u +%Y%m%d)")
fi
refs+=("$REGISTRY/$c:sha-$commit")

if [[ -n ${DRY_RUN:-} ]]; then
  printf 'would push %s\n' "${refs[@]}"
  echo "architectures: ${archs[*]}"
  exit 0
fi

# The sources and license-notice attestations describe the index, not one
# arch, so every arch must have produced the same ones (same packages and
# versions). They are staged in out/<component>/attest. A mismatch means the
# arches' locks are out of step: refresh them together (lock-refresh).
rm -rf "$out/attest" && mkdir -p "$out/attest"
first=${archs[0]}
for arch in "${archs[@]:1}"; do
  for f in sources.json notices.index.json; do
    if ! cmp -s "$out/$first/$f" "$out/$arch/$f"; then
      echo "error: $f differs between $first and $arch; relock both arches together" >&2
      exit 1
    fi
  done
done
cp "$out/$first"/{sources.json,sources.md,notices.md,notices.index.json} "$out/attest/"
cp -r "$out/$first/notices.pages" "$out/attest/notices.pages"

# Each arch's melange packages were signed with that build's own throwaway key.
keys=()
for arch in "${archs[@]}"; do
  [[ -s $out/$arch/melange.rsa.pub ]] && keys+=(--keyring-append "$out/$arch/melange.rsa.pub")
done
locks=()
for arch in "${archs[@]}"; do locks+=("$out/$arch/build.lock.json"); done
python3 hack/lockfile.py combine "$out/publish.lock.json" "${locks[@]}"
# SBOMs come from hack/build.sh and are attached with cosign, not by apko.
mapfile -t annotations < <(version_annotation "$c")
apko publish "$dir/apko.yaml" "${refs[@]}" \
  --arch "$(IFS=,; echo "${archs[*]}")" --lockfile "$out/publish.lock.json" \
  "${keys[@]}" "${annotations[@]}" \
  --sbom=false --image-refs "$out/image-refs"

# The tags point at an image index. apko's --image-refs lists the per-arch
# manifests inside it, so resolve the digest the tag actually points to:
# that is what consumers pin and what cosign must sign.
digest=$(docker buildx imagetools inspect "${refs[0]}" --format '{{json .Manifest}}' \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["digest"])')
if [[ $digest != sha256:* ]]; then
  echo "error: could not resolve the index digest of ${refs[0]}" >&2
  exit 1
fi
echo "$digest" > "$out/digest"
echo "pushed $REGISTRY/$c@$digest"
