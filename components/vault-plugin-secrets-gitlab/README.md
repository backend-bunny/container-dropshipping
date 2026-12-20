# vault-plugin-secrets-gitlab

[ilijamt/vault-plugin-secrets-gitlab](https://github.com/ilijamt/vault-plugin-secrets-gitlab),
a Vault/OpenBao secrets engine that creates and revokes GitLab personal,
project and group access tokens, built from source into a **distroless**,
non-root image for **OpenBao's OCI plugin loading**.

Image: `ghcr.io/backend-bunny/vault-plugin-secrets-gitlab` (pin by digest),
for `linux/amd64` and `linux/arm64` (`v8`).

## Build

- Upstream release tag (`v0.12.1`, `expected-commit` pinned), tracked by
  Renovate. Go is Wolfi's `go-1.26`, matching the `go` directive in upstream's
  `go.mod`; the module set is fixed by upstream's `go.sum` (`-mod=readonly`).
- Same flags as upstream's `.goreleaser.yaml` (`CGO_ENABLED=0`, `-trimpath`,
  `-s -w`, `Version`/`FullCommit`/`BuildDate` via `-X`). `BuildDate` is the
  commit date, not the build time, so rebuilds are reproducible.
- **This is a rebuild, not upstream's release binary.** Its SHA256 differs
  from upstream's `*_BINARY_SHA256SUMS`. Use the checksum of the binary in
  this image (below).

## Runtime contract

Same as upstream's own OCI image, so
[its OpenBao guide](https://github.com/ilijamt/vault-plugin-secrets-gitlab/blob/main/docs/openbao-oci.md)
applies, with this image name:

- The static binary is `/vault-plugin-secrets-gitlab` (`binary_name`) and the
  entrypoint. uid/gid 65532, no shell. A CA bundle is included
  (`SSL_CERT_FILE`) for calls to GitLab over TLS.
- Started outside OpenBao it exits 1 with "This binary is a plugin": that is
  go-plugin refusing to run without its handshake, not a fault.
- Flags (`-show-config-token`, `-allow-runtime-flags-change`) are upstream's.

```hcl
plugin_auto_download = true
plugin_auto_register = true

plugin "secret" "gitlab" {
  image       = "ghcr.io/backend-bunny/vault-plugin-secrets-gitlab"
  version     = "0.12.1"
  binary_name = "vault-plugin-secrets-gitlab"
  sha256sum   = "<sha256 of the binary for your platform, below>"
}
```

`sha256sum` is checked against the extracted binary, which differs per
architecture. Get it from the image you pin:

```sh
id=$(docker create --platform linux/arm64 ghcr.io/backend-bunny/vault-plugin-secrets-gitlab@sha256:...)
docker cp "$id:/vault-plugin-secrets-gitlab" - | tar -xO | sha256sum
docker rm "$id"
```

Running OCI plugins needs a container runtime on the OpenBao host (see
OpenBao's plugin documentation).

## Platforms

apko publishes arm64 as `linux/arm64` with no variant. `hack/publish.sh`
re-pushes the index with `variant: v8` on the arm64 entry (manifests and layers
unchanged), because OpenBao asks for `linux/arm64/v8` and a variant-less entry
doesn't match.

## Tests

`melange test` runs the binary outside Vault (exit 1, go-plugin's message) and
checks the version and commit are in it. `test.sh` checks the entrypoint, that
there is no shell, that the binary is static and versioned (printing its
SHA256), and that it exits 1 with go-plugin's message under `--read-only`,
`--cap-drop ALL`, uid 65532.

## License

- vault-plugin-secrets-gitlab: MIT. The image runs it unmodified from the
  upstream tag and commit named in `melange.yaml`.
- Compiled in from Go modules: HashiCorp libraries (`vault/sdk`, `vault/api`,
  `go-plugin`, `go-multierror`, `go-retryablehttp`, ...) under **MPL-2.0**,
  plus MIT, Apache-2.0 and BSD-licensed modules. Their versions are pinned by
  upstream's `go.sum` at the tagged commit, and the binary records them
  (`go version -m /vault-plugin-secrets-gitlab`). Unlike Maven jars or npm
  packages, they aren't individually listed in the source manifest and
  notices attestations (same as `tofu-ci`'s Go modules).
- Wolfi packages (`wolfi-baselayout`, `ca-certificates-bundle`): listed in the
  SBOM. This is an unofficial build, not affiliated with the upstream project.
