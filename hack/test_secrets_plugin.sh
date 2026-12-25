#!/usr/bin/env bash
# Shared static OCI plugin contract, called by component smoke tests.
set -euo pipefail
image=${1:?image required}
binary=${2:?binary required}
entrypoint=$(docker image inspect --format '{{json .Config.Entrypoint}}' "$image")
[[ $entrypoint == "[\"/$binary\"]" ]] || { echo "FAIL: unexpected entrypoint" >&2; exit 1; }
id=$(docker create "$image")
tmp=$(mktemp -d)
trap 'docker rm -f "$id" >/dev/null; rm -rf "$tmp"' EXIT
docker cp "$id:/$binary" "$tmp/plugin"
test -x "$tmp/plugin"
file -b "$tmp/plugin" | grep -q "statically linked"
case ${ARCH:-$(uname -m)} in
  x86_64) readelf -h "$tmp/plugin" | grep -q "Advanced Micro Devices X86-64" ;;
  aarch64) readelf -h "$tmp/plugin" | grep -q "AArch64" ;;
  *) echo "FAIL: unsupported native architecture" >&2; exit 1 ;;
esac
sha256sum "$tmp/plugin"
# Report only: a new advisory must not block the lock-refresh PR, which carries
# every component's Wolfi security updates.
grype "$tmp/plugin" || echo "warning: grype could not scan the plugin" >&2
if docker run --rm --entrypoint /bin/sh "$image" -c true >/dev/null 2>&1; then
  echo "FAIL: runtime contains a shell" >&2
  exit 1
fi
rc=0
out=$(docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
  --user 65532:65532 "$image" 2>&1) || rc=$?
[[ $rc == 1 ]] && grep -q "This binary is a plugin" <<< "$out"
