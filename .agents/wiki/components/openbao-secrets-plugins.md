---
title: OpenBao GitHub and Docker Hub secrets plugins
category: component
tags: [openbao, plugins, oci, github, dockerhub, multi-arch]
---

# OpenBao secrets plugins

Scope is packaging, provider compatibility, and acceptance evidence only.
Renovate/operator configuration and cluster deployment are not included.

## Recipes and trust

- [GitHub contract](../../../components/openbao-plugin-secrets-github/README.md):
  v0.2.2, `dfd835ff45d60c9e8c89dd82146df4c11bb4881e`, unmodified,
  Wolfi Go 1.27, OpenBao SDK 2.7.1. App key redaction, stored permission sets,
  provider-native expiry and lease-backed revoke.
- **Docker Hub is not in `main` yet.** Its patched recipe is in a follow-up PR,
  held until it passes live acceptance against Docker Hub.
- [Supply-chain review](../decisions/upstream-plugin-trust.md): GitHub conditionally
  acceptable; Docker Hub not production-ready unchanged or without live
  acceptance. Community projects, not provider-endorsed plugins.

Toolchain adds devbox-pinned OpenBao 2.7.1 and Go 1.27.5 for acceptance tests.

The target requires native amd64 and arm64 builds and committed per-arch
Wolfi locks. The static binary lives at the image root and is the ENTRYPOINT.
OpenBao extracts it and runs a host process: host user/CA trust matters;
an image's `SSL_CERT_FILE` does not configure the OpenBao host.
Declarative versions must use canonical `v0.2.2`; unprefixed versions can
appear in the catalog but fail mounting in OpenBao 2.7.1.

## Acceptance pipeline

`task plugin:oci-test -- <component>` publishes the native build to an isolated
loopback registry, starts OpenBao 2.7.1 with an OCI stanza, and verifies real
download/extraction/registration/execution. Go's synthetic fixture checks
provider issuance contracts; tests cover redaction, stored-scope rejection,
token usability, explicit revoke, expiry-driven revoke and provider errors.
No provider credentials are needed or printed.
Image smoke tests scan the extracted executable with the pinned grype,
including compiled Go modules. **Report only:** failing there would block the
weekly lock-refresh PR, and with it every component's Wolfi updates. Read the
findings in the job log.

CI runs this on each native runner. Published artifacts get a second native
verification of the exact index digest. `verify_plugin_index.py` rejects
platform manifests and requires exactly `linux/amd64` and `linux/arm64/v8`.
The existing ARM-variant rewrite happens before resolving/signing the digest.
Commit-qualified `<version>-<commit>` tags are not overwritten by our
publisher (a re-run leaves an existing one alone); plain versions remain
aliases. Consumers pin the index digest.
After the first publish, set the new GHCR package to **public**: clusters
pull anonymously. CI's verification logs in, so it doesn't prove that.

## Live tests: explicit opt-in

Use a dedicated OpenBao test server with the approved digest-pinned plugin
already declaratively registered (see component stanzas), and dedicated
provider accounts/App installations. Never point this test at a shared
production mount: it creates and removes its own isolated mount but needs
mount-management privileges. Run on **each native architecture**.

Create an owner-only JSON file outside the repository. Supply its path through
`OPENBAO_PLUGIN_LIVE_CREDENTIALS_FILE`; do not put credentials in the shell,
build arguments, workflow inputs, committed files or logs:

```sh
devbox run -- task plugin:live-test -- openbao-plugin-secrets-github
```

Common fields: `bao_address` (HTTPS or numeric loopback), `bao_token`
(dedicated administrative test token), `plugin_name` (declarative plugin name).
GitHub fields: `app_id`, `private_key_file` (private PEM file),
`installation_id`, `repository` (`owner/name` installed on the App),
`denied_repository` (a real private repository excluded from that App).

The live test asserts provider usability, a denied repository, redaction,
response/lease shape, explicit revoke and expiry-driven revocation under an
eight-second OpenBao mount cap. The tests never print secrets or provider
response bodies and do not force remove failed leases. Do not enable them
automatically for untrusted PRs.

## Evidence / release status

- Local x86_64: melange build and tests, apko build from the committed native
  lock, static ELF/image smoke checks, and the real OpenBao 2.7.1 OCI mock
  lifecycle passed on 2026-12-25.
- [Native CI](https://github.com/backend-bunny/container-dropshipping/actions/runs/51802633160)
  passed on [amd64](https://github.com/backend-bunny/container-dropshipping/actions/runs/51802633160/job/160151528092)
  and [arm64/v8](https://github.com/backend-bunny/container-dropshipping/actions/runs/51802633160/job/160151528119).
  Those jobs use per-arch throwaway registries, not a public multi-arch index:
  verifying the published index awaits publication.
- Live credentials were not supplied; live acceptance is not claimed.
- No public image/index digest is recorded until authorized publication,
  signatures/provenance and both native checks have succeeded.
- `task plugin:pr` idempotently opens or updates a **draft**, never
  merges or publishes.
