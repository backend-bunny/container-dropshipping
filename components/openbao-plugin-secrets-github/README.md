# openbao-plugin-secrets-github

Source rebuild of [rknightion/openbao-plugin-secrets-github v0.2.2](https://github.com/rknightion/openbao-plugin-secrets-github/tree/dfd835ff45d60c9e8c89dd82146df4c11bb4881e),
commit `dfd835ff45d60c9e8c89dd82146df4c11bb4881e`. No upstream changes.
Static `/openbao-plugin-secrets-github`, also ENTRYPOINT, uid/gid 65532,
CA bundle, no shell or package manager.

Target image: `ghcr.io/backend-bunny/openbao-plugin-secrets-github`.
The production index must contain exactly `linux/amd64` and `linux/arm64/v8`.
No public digest is claimed until publishing and both native checks succeed.

## Bootstrap contract for OpenBao hosts

Use OpenBao 2.7.1 or a tested 2.7.x update. Provide a writable, node-local
`plugin_directory` on every OpenBao host, registry egress, trusted provider
TLS roots, and provider egress. OCI plugins are downloaded/extracted and
executed as host processes: no Docker daemon is required by OpenBao.
Do not assume the image's uid or CA environment applies to the extracted
process; set the OpenBao service user, host trust store and environment.

```hcl
plugin_directory = "/var/lib/openbao/plugins"
plugin_auto_download = true
plugin_auto_register = true
plugin_download_behavior = "fail"

plugin "secret" "github" {
  image       = "ghcr.io/backend-bunny/openbao-plugin-secrets-github:0.2.2-<packaging-commit>@sha256:<INDEX_DIGEST>"
  version     = "v0.2.2"
  binary_name = "openbao-plugin-secrets-github"
}
```

These are templates, not deployable digest values. Verify the keyless
signature/provenance using this repository's root README before trusting the
index. An optional `sha256sum` is the extracted **platform binary** checksum,
not the image/index digest; it differs per architecture.

An administrator mounts the registered plugin as a secrets engine. Provision a
dedicated GitHub App with the necessary permissions and selected repositories;
install it on the target organization/account. Supply its RSA private key to
OpenBao securely via file input or an authenticated API client, not CLI literals,
build arguments, image contents, committed files, or logs.

Configuration at `<mount>/config`:

| Field | Meaning |
|---|---|
| `app_id` | Positive numeric GitHub App application ID |
| `prv_key` | PEM RSA private key, PKCS#1 or PKCS#8; reads return `<configured>` |
| `base_url` | Default `https://api.github.com`; HTTPS GHES API base allowed |
| `exclude_repository_metadata` | Optional boolean, default false |

Store operator-owned constraints at `<mount>/permissionset/<name>`:
`installation_id` (positive integer) or `org_name`; `repositories` (names)
or `repository_ids`; `permissions` (map, e.g. `contents=read`).
Omitted constraints are unconstrained: explicitly set all required dimensions.
Explicit empty scope values and unknown fields are rejected.

Issue with GET or POST `<mount>/token/<name>` **without scope arguments**.
Standard OpenBao response contains `lease_id`, `lease_duration`,
`renewable=false`, and `data` with `token`, `expires_at`, `permissions`,
`repositories` (possibly trimmed), and applicable installation metadata.
GitHub determines expiry (normally one hour); OpenBao binds a non-renewable
lease to it, subject to mount/system TTL caps. On lease revoke/expiry the
plugin calls `DELETE /installation/token` using that installation token.
Provider expiry bounds exposure even if OpenBao revocation fails.

Give clients access only to named token paths. Deny bare `<mount>/token`,
configuration, permission-set mutation and unrelated installations. Bare
token issuance intentionally accepts caller-selected installation/scope.

## Build, validation and publishing

`devbox run -- task lock -- openbao-plugin-secrets-github` and
`devbox run -- task build -- openbao-plugin-secrets-github` run natively;
obtain the other architecture's lock from native `lock-refresh` CI.
`devbox run -- task plugin:oci-test -- openbao-plugin-secrets-github`
tests OpenBao 2.7.1's actual OCI loader against a throwaway local registry and
synthetic provider. Upstream focused tests run inside melange.

CI runs each architecture natively. Publishing adds ARM v8, inspects the
**actual pushed index**, signs/attests that index and records
`out/<component>/digest`. The commit-qualified version tag
`0.2.2-<packaging-commit>` is not overwritten by our publisher; ordinary
`0.2.2` is an update alias, not immutable. Pin the index digest.
Post-publish native jobs download that same index through OpenBao.

Live integration is opt-in: see [the shared acceptance guide](../../.agents/wiki/components/openbao-secrets-plugins.md).
Mock success is not evidence of actual GitHub permissions, usability or
provider revocation. See [the supply-chain review](../../.agents/wiki/decisions/upstream-plugin-trust.md).

## License

Apache-2.0 upstream, including its NOTICE and original Martin Baillie lineage.
Compiled OpenBao/HashiCorp modules include MPL-2.0; other dependencies are
MIT/BSD/Apache-licensed and pinned by upstream `go.mod`/`go.sum`.
As with the existing Go plugins, per-module license/source attestations are
not yet individually enumerated; APK sources and license notices use the
shared pipeline. Unofficial build, not affiliated with GitHub or OpenBao.
