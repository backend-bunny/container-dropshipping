# vault-plugin-secrets-dockerhub

Source: [hoeg/vault-plugin-secrets-dockerhub](https://github.com/hoeg/vault-plugin-secrets-dockerhub/tree/d96fde07e7026d75199b0bff612549e48057c832),
reviewed commit `d96fde07e7026d75199b0bff612549e48057c832` (no releases).
Our version `0.0.0` denotes this packaging baseline, not an upstream release.
Necessary changes are in [patches/compat.patch](patches/compat.patch).
Static `/vault-plugin-secrets-dockerhub`, also ENTRYPOINT, uid/gid 65532,
CA bundle, no shell/package manager.

Target: `ghcr.io/backend-bunny/vault-plugin-secrets-dockerhub`, one index for
`linux/amd64` and `linux/arm64/v8`. **Not approved for production until
dedicated live acceptance succeeds. No published digest is claimed here.**

## Compatibility changes

- Replace the obsolete Vault SDK/API with OpenBao SDK 2.7.1 and its
  multiplexed plugin entrypoint, with a committed module/sum diff and current
  security-fixed indirect dependencies. Compatibility is exercised using
  OpenBao, not inferred from passing Vault SDK unit tests.
- Correct `scopes`, read/list redaction, storage existence checks, seal-wrap
  path, and TTL/max-TTL persistence/validation.
- Replace legacy password-login API with `POST /v2/auth/token`,
  `identifier`/`secret` request and `access_token` response.
- Create PATs with `POST /v2/access-tokens`, a single `repo:<scope>` and
  `expires_at`. Require returned token, valid UUID, matching scope and future
  expiry no later than requested. No fallback to indefinite tokens. Delete
  a known created token if the response violates the contract.
- Revoke from trusted lease internal data using
  `DELETE /v2/access-tokens/<uuid>`. HTTP 204 succeeds; 404 is already revoked;
  authentication/rate-limit/server failures propagate for OpenBao retry.
- Bound every HTTP exchange to 30 seconds and responses to 1 MiB; disallow
  redirects. Error bodies and transport details are never echoed.

If a POST succeeds but its response is lost, malformed, or lacks a UUID,
an orphan may exist. The error explicitly fails issuance; inspect the
dedicated account's PAT list. Requested provider expiry is the safety bound,
not a guarantee when a provider violates its contract.

## Bootstrap / runtime contract

Use the [GitHub component's OpenBao host prerequisites](../openbao-plugin-secrets-github/README.md#bootstrap-contract-for-openbao-hosts),
including host CA trust and node-local writable plugin directory.

```hcl
plugin "secret" "dockerhub" {
  image       = "ghcr.io/backend-bunny/vault-plugin-secrets-dockerhub:0.0.0-<packaging-commit>@sha256:<INDEX_DIGEST>"
  version     = "v0.0.0"
  binary_name = "vault-plugin-secrets-dockerhub"
}
```

Mount the registered plugin as a secrets engine. Create a dedicated Docker
account, verify its email, and grant only necessary repository membership.
Securely provision a bootstrap PAT with permission to **manage PATs**, if
Docker supports this for that account; confirm that capability live.
SSO-enforced accounts require PAT authentication. Password authentication
is only an explicitly accepted fallback on accounts where permitted; 2FA/
SSO must not be weakened to make this plugin work.

Write `<mount>/config/<username>` with:

| Field | Meaning |
|---|---|
| `password` | Bootstrap PAT preferred, or permitted account password; never returned |
| `scopes` | Nonempty allowed list: `public_read`, `read`, `write`, `admin` |
| `ttl` | Positive seconds, default 300; requested PAT expiry and lease lifetime |
| `max_ttl` | Positive seconds, default 300; require `ttl <= max_ttl` |

Read config returns `username`, `scopes`, `ttl`, `max_ttl`, not credentials.
LIST returns key names. Keep configuration and usable bootstrap credentials
until all leases are revoked/drained. Rotation must retain PAT-management
access for existing UUIDs. Deleting config or losing bootstrap access makes
early revoke fail; native PAT expiry still bounds token lifetime if honored.

Issue with POST `<mount>/token/<username>/read`, body
`{"label":"dedicated-integration"}` (1-100 bytes). Scope must be in stored
`scopes`; callers cannot broaden it. OpenBao ACLs should allow only that
issuance path and deny config writes/deletes and higher scopes.
The issuance path needs `create` and `update` capabilities (not merely `read`).

Response: `lease_id`, `lease_duration`, `renewable=false`, and
`data: {token, uuid, username, scope, expires_at}`. Lease duration is
remaining provider lifetime, subject to OpenBao TTL caps; no renewal.
Lease expiry/revoke deletes the PAT. Provider-native expiry protects access
when revocation fails, but expired records still need deletion.

## Three different token types

1. **Hub API bearer JWT**: obtained with the bootstrap secret from
   `/v2/auth/token`; used only to create/delete PATs.
2. **PAT**: issued secret; use as the Docker account's password for registry/
   Hub authentication. Do not send it as a registry bearer JWT.
3. **Registry bearer token**: short-lived token obtained from the registry's
   authentication challenge using username/PAT; registry-specific
   audience/scope, not suitable for Hub PAT-management endpoints.

Deleting/expiring a PAT prevents **new** authentication using that PAT.
Already-issued registry bearer JWTs may remain usable until their own
provider-controlled expiry. The live revocation tests perform fresh registry
authentication, not reuse of a cached registry JWT; do not claim instant
invalidation of all derived registry credentials.

PAT `repo:read` covers all repositories that account can read.
`write` includes read; `admin` includes write/delete; `public_read` covers
public pulls. These are **not per-repository restrictions**. Cloud Sandbox
scope and OAT issuance are outside this plugin's contract.

## Current provider contract and blockers

[Authentication](https://docs.docker.com/reference/api/hub/latest/operations/AuthCreateAccessToken/),
[PAT create schema](https://docs.docker.com/reference/api/hub/latest/schemas/createAccessTokenRequest/)
and [deletion](https://docs.docker.com/reference/api/hub/latest/operations/deleteV2AccessTokensByUuid/)
reviewed 2026-12-25. Native `expires_at` is documented; omission means
indefinite validity. The UI permits custom date/hour expiry up to a year.
**Sub-minute/short expiry precision and bootstrap-PAT PAT-management
authorization require live confirmation; fail rather than publish a
success-shaped token if the service rejects or extends the requested expiry.**

Docker documents five **Desktop auto-generated** tokens, not five manual
PATs. No fixed manual PAT cap is promised in the current
[PAT guidance](https://docs.docker.com/security/access-tokens/personal-access-tokens/).
Manual creation is subject to fair-use throttling/restrictions/possible
charges; API rate limits return 429. Verify account/subscription limits with
Docker and dedicated-account load tests before using per-job issuance.
Do not infer unlimited PAT capacity.

## Validation / publication

Use `task lock`, `task build`, and `task plugin:oci-test` with this component
inside devbox. Focused mocked tests cover auth, expiry/scope validation,
cleanup, bounded/redacted responses, permission denial and DELETE results.
Native CI tests OpenBao's actual OCI loading and lease lifecycle with mocks.
`0.0.0-<packaging-commit>` is the non-overwritten version tag; `0.0.0` is an
update alias. Signatures/provenance and `out/<component>/digest` refer to the
multi-arch index, not a platform manifest.

[Live acceptance and remaining evidence](../../.agents/wiki/components/openbao-secrets-plugins.md);
[upstream trust verdict](../../.agents/wiki/decisions/upstream-plugin-trust.md). Do not claim live
usability, exact provider expiry, or production readiness from mocks.

Development-only mock override: `OPENBAO_DOCKERHUB_TEST_URL` accepts only
numeric loopback HTTP with `OPENBAO_DOCKERHUB_ALLOW_INSECURE_HTTP=true`.
Never set these in production; provider endpoint is otherwise fixed HTTPS.

## License

Upstream MIT; compiled HashiCorp libraries MPL-2.0 plus MIT/BSD/Apache
dependencies. The patch/module changes are carried by this repository.
Go module pins are in the patch; individual Go-module license/source
enumeration has the same known gap as the existing GitLab component.
Wolfi packages are covered by the shared SBOM/notices pipeline.
Unofficial build, not affiliated with Docker or OpenBao.
