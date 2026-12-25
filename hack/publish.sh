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
case "$c" in
  openbao-plugin-secrets-github|vault-plugin-secrets-dockerhub)
    refs+=("$REGISTRY/$c:$version-$commit")
    ;;
esac

if [[ -n ${DRY_RUN:-} ]]; then
  printf 'would push %s\n' "${refs[@]}"
  echo "architectures: ${archs[*]}"
  exit 0
fi

# The commit-qualified plugin tag is never moved. A re-run (say, after signing
# failed) leaves it alone and still pushes, signs and attests the other tags.
case "$c" in
  openbao-plugin-secrets-github|vault-plugin-secrets-dockerhub)
    immutable="$REGISTRY/$c:$version-$commit"
    if docker buildx imagetools inspect "$immutable" >/dev/null 2>&1; then
      echo "warning: $immutable already exists; leaving it unchanged" >&2
      mapfile -t refs < <(printf '%s\n' "${refs[@]}" | grep -Fxv "$immutable")
    fi
    ;;
esac

# The sources and license-notice attestations describe the index, so they are
# the union over the arches (install order and arch-only packages such as
# libquadmath differ), staged with their pages in out/<component>/attest.
rm -rf "$out/attest" && mkdir -p "$out/attest"
sources=() notices=()
for arch in "${archs[@]}"; do
  sources+=("$out/$arch/sources.json")
  notices+=("$out/$arch/notices.json")
done
python3 hack/sources.py merge "$out/attest/sources.json" "$out/attest/sources.md" "${sources[@]}"
python3 hack/notices.py merge "$out/attest/notices.json" "$out/attest/notices.md" "${notices[@]}"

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

# apko labels arm64 images `linux/arm64` with no variant, which runtimes asking
# for `linux/arm64/v8` (OpenBao's OCI plugin loader) don't match. Re-push the
# index with the variant; manifests and layers are unchanged. Only the index
# is rewritten, so this must happen before its digest is read and signed.
if printf '%s\n' "${archs[@]}" | grep -qx aarch64; then
  mapfile -d '' -t create_args < <(docker buildx imagetools inspect "${refs[0]}" --raw \
    | python3 hack/index_variant.py)
  tags=()
  for ref in "${refs[@]}"; do tags+=(--tag "$ref"); done
  docker buildx imagetools create "${create_args[@]}" "${tags[@]}"
fi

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
case "$c" in
  openbao-plugin-secrets-github|vault-plugin-secrets-dockerhub)
    docker buildx imagetools inspect "$REGISTRY/$c@$digest" --raw \
      | python3 hack/verify_plugin_index.py
    ;;
esac
echo "pushed $REGISTRY/$c@$digest"
