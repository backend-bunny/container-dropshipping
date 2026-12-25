#!/usr/bin/env bash
# Exercise OpenBao's real OCI loader against a private throwaway local registry.
set -euo pipefail
cd "$(dirname "$0")/.."
source hack/lib.sh
c=${1:?component required}
case "$c" in
  openbao-plugin-secrets-github|vault-plugin-secrets-dockerhub) ;;
  *) echo "error: unsupported plugin component" >&2; exit 1 ;;
esac
registry=$(docker run -d -p 127.0.0.1::5000 \
  registry@sha256:a3d8aaa63ed8681a604f1dea0aa03f100d5895b6a58ace528858a7b332415373)
trap 'docker rm -f "$registry" >/dev/null' EXIT
port=$(docker port "$registry" 5000/tcp | awk -F: '{print $NF}')
ready=false
for i in $(seq 1 100); do
  if curl -fsS "http://127.0.0.1:$port/v2/" >/dev/null; then ready=true; break; fi
  sleep 0.1
done
$ready || { echo "error: local registry readiness failed" >&2; exit 1; }
out=out/$c/$ARCH
ref=127.0.0.1:$port/$c:$(component_version "$c")
apko publish "components/$c/apko.yaml" "$ref" --arch "$ARCH" \
  --lockfile "$out/build.lock.json" --keyring-append "$out/melange.rsa.pub" --sbom=false
if [[ $ARCH == aarch64 ]]; then
  mapfile -d '' -t descriptors < <(docker buildx imagetools inspect "$ref" --raw | python3 hack/index_variant.py)
  docker buildx imagetools create "${descriptors[@]}" --tag "$ref"
fi
digest=$(docker buildx imagetools inspect "$ref" --format '{{json .Manifest}}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["digest"])')
python3 hack/test_plugin_oci.py "$c" "${ref%:*}@$digest"
