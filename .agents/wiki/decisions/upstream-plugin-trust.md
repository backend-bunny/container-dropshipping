---
title: Upstream secrets-plugin trust
category: decision
tags: [security, supply-chain, openbao, plugins, github, dockerhub]
date: 2026-12-25
---

# Upstream secrets-plugin trust

Reviewed 2026-12-25. Public upstream source and published provider contracts;
no dedicated live-provider credentials were available. This is not a formal
audit or an assurance of benign maintainer intent.

| Upstream | Exact reviewed commit | Verdict |
|---|---|---|
| [rknightion/openbao-plugin-secrets-github v0.2.2](https://github.com/rknightion/openbao-plugin-secrets-github/tree/dfd835ff45d60c9e8c89dd82146df4c11bb4881e) | `dfd835ff45d60c9e8c89dd82146df4c11bb4881e` | Conditionally acceptable; constrain callers to named permission sets and pin verified artifacts |
| [hoeg/vault-plugin-secrets-dockerhub](https://github.com/hoeg/vault-plugin-secrets-dockerhub/tree/d96fde07e7026d75199b0bff612549e48057c832) | `d96fde07e7026d75199b0bff612549e48057c832` | Do not deploy unchanged; compatibility patches and live acceptance are required |

## Finding

| Severity | Source | Vulnerability | Confidence |
|---|---|---|---|
| MEDIUM | [Docker Hub client, lines 28-45](https://github.com/hoeg/vault-plugin-secrets-dockerhub/blob/d96fde07e7026d75199b0bff612549e48057c832/internal/dockerhub/client.go#L28-L45) | PAT creation omits native expiry; deleting mutable configuration prevents lease revocation, leaving credentials valid indefinitely | 9/10 |

The five-minute lease is not an upstream expiration. Revocation retrieves the
current account configuration (`internal/token/token.go`, lines 132-145);
configuration deletion is unrestricted (`internal/config/config.go`, lines
136-138). Docker's [request contract](https://docs.docker.com/reference/api/hub/latest/schemas/createAccessTokenRequest/)
states that omitted `expires_at` means indefinite validity.

Remediation: request provider-enforced expiry, validate returned expiry and
scope, report deletion failures, and retain bootstrap credentials/configuration
until outstanding leases are drained. The packaging compatibility patch adds
expiry validation and idempotent revocation; its live acceptance remains a
release prerequisite. Expired PAT records still need deletion.

## GitHub evidence and boundaries

- No high-confidence exploitable runtime authorization bypass or private-key
  disclosure was identified in the reviewed source.
- Configuration reads redact `prv_key`; HTTPS, origin-constrained redirects,
  private-key validation, and endpoint-change safeguards are present.
- Named permission-set issuance rejects scope overrides and uses stored
  installation/repositories/permissions. The bare `token` endpoint deliberately
  allows broader requests: ordinary callers must not have access to it or to
  configuration/permission-set writes.
- GitHub supplies native installation-token expiration; leases record a
  revocation URL so subsequent configuration edits cannot redirect old tokens.
- GitHub reports the release commit signature as verified. The lightweight
  release tag is not independently signed.
- [Release publication](https://github.com/rknightion/openbao-plugin-secrets-github/actions/runs/51663234867)
  includes SHA-pinned actions, scanning, isolated rebuild/hash comparison and
  provenance. Reviewed release binary hashes matched release checksums and
  GitHub asset digests:
  - amd64: `7ecb6763ff47ba04bea62dc7d0a0888bed004a6792b99fc5655bfccf0bab86b4`
  - arm64: `dd406c11568af778d39e12dbf58c84cd4a3e031fe856fb8191a616a266ae2fb5`
- Attestation API evidence names those subjects and the reviewed commit;
  signature/transparency verification was not independently performed.
- Release metadata is mutable and publication permits asset replacement.
  Tags/checksums fetched together are not sufficient trust anchors. Our
  source rebuilds are different artifacts and need our own signed index digest.

## Docker Hub evidence and boundaries

- No upstream tags, releases, signed binaries, or build provenance were found.
  Pin source by the exact reviewed commit, not the moving default branch.
- GitHub reports the merge commit signature as verified; last upstream push
  was 2025-09-04. This is weak maintenance evidence, not proof of compromise.
- Original dependencies include Go 1.21, Vault SDK 0.10.2/API 1.10.0 and old
  indirect modules. Supplied provider tests skip unconditionally. Semgrep's
  unpinned scanner image weakens CI reproducibility.
- Configuration expects `Scope` while its README uses `scopes`; TTL fields are
  ignored; listing decodes storage key names as JSON. Actual issuance path is
  `token/<username>/<scope>`, unlike the old README.
- The old login endpoint and DELETE-202 expectation are incompatible with the
  current documented authentication and DELETE-204 contracts.
- PAT scopes are account-wide repository permissions, not per-repository
  restrictions. Use a dedicated least-privileged account.
- PAT management using a bootstrap PAT, very short native expiry, account
  limits/throttling and OpenBao runtime behavior require dedicated live tests.
  API bearer JWTs, registry bearer tokens and PATs are different credentials.

## Residual trust

Neither community project is an official provider/OpenBao plugin. Repository
protections, maintainer identity/account security and independent reproducible
rebuilds were not established. Provenance proves build origin, not correctness
or honest authorship. No fresh complete dependency-reachability audit is
claimed. Distroless packaging does not eliminate Go-module vulnerabilities.

## Packaging follow-up evidence

The Docker Hub recipe and compatibility patch described here are not in
`main` yet: they are in a follow-up PR, held until live acceptance passes.

The Docker compatibility patch now migrates to OpenBao SDK 2.7.1 rather than
retaining the old Vault SDK. An intermediate Vault SDK refresh still carried
critical/high module advisories; it was not accepted. Existing pinned grype
scanning of the final cross-compiled ARM binaries returned zero matches for
both plugins on 2026-12-25. This does not establish exploit reachability,
upstream release integrity, native execution or live-provider compatibility.
Local native x86_64 OpenBao 2.7.1 OCI loading and mock lease lifecycles pass.
The [final native run](https://github.com/backend-bunny/container-dropshipping/actions/runs/51802633160)
also passed both plugins' amd64 and arm64 builds, extracted-binary scans and
OpenBao OCI mock lifecycles. No public multi-arch release index or
dedicated live-provider acceptance is claimed.
