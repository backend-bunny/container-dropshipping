#!/usr/bin/env bash
# Smoke test for vault-plugin-secrets-gitlab: the image contract OpenBao relies
# on (binary at /vault-plugin-secrets-gitlab, uid 65532, no shell) and that the
# plugin starts under the restricted profile and refuses to run outside Vault.
# Usage: test.sh IMAGE (with $VERSION = expected plugin version)
set -euo pipefail
image=${1:?usage: test.sh IMAGE}
: "${VERSION:?VERSION (expected plugin version) is required}"

entrypoint=$(docker image inspect --format '{{json .Config.Entrypoint}}' "$image")
if [[ $entrypoint != '["/vault-plugin-secrets-gitlab"]' ]]; then
  echo "FAIL: unexpected entrypoint $entrypoint" >&2
  exit 1
fi

# Distroless: no shell to exec.
if docker run --rm --entrypoint /bin/sh "$image" -c true >/dev/null 2>&1; then
  echo "FAIL: image has a shell" >&2
  exit 1
fi

# The binary OpenBao extracts: present, static, versioned. Copy it out the way
# a consumer computes the `sha256sum` setting.
id=$(docker create "$image")
tmp=$(mktemp -d)
trap 'docker rm -f "$id" >/dev/null 2>&1 || true; rm -rf "$tmp"' EXIT
docker cp "$id:/vault-plugin-secrets-gitlab" "$tmp/plugin"
test -x "$tmp/plugin"
file=$(file -b "$tmp/plugin")
[[ $file == *statically\ linked* ]] || { echo "FAIL: not static: $file" >&2; exit 1; }
grep -aq "v$VERSION" "$tmp/plugin"
sha256sum "$tmp/plugin"

# Started outside Vault, under the restricted profile, the plugin exits 1 with
# go-plugin's explanation (not a crash, not a permission error).
rc=0
out=$(docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
  --user 65532:65532 "$image" 2>&1) || rc=$?
if [[ $rc != 1 ]] || ! grep -q "This binary is a plugin" <<<"$out"; then
  echo "FAIL: expected exit 1 with go-plugin's message, got $rc: $out" >&2
  exit 1
fi
