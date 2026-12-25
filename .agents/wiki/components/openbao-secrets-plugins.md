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
- [Docker Hub contract](../../../components/vault-plugin-secrets-dockerhub/README.md):
  source commit `d96fde07e7026d75199b0bff612549e48057c832`, packaging version
  0.0.0. Necessary patch replaces old Vault SDK/API with OpenBao SDK 2.7.1,
  auth API, native PAT expiry, bounded HTTP, TTL persistence, redaction,
  stored-scope enforcement and revocation.
- [Supply-chain review](../decisions/upstream-plugin-trust.md): GitHub conditionally
  acceptable; Docker Hub not production-ready unchanged or without live
  acceptance. Community projects, not provider-endorsed plugins.

Recipes with local `patches/` use a source workspace and checkout `source/`;
other recipes retain `--empty-workspace`. Patch application uses zero fuzz.
Toolchain adds devbox-pinned OpenBao 2.7.1 and Go 1.27.5 for acceptance tests.

Both targets require native amd64 and arm64 builds and committed per-arch
Wolfi locks. Static binaries live at image root and ENTRYPOINT.
OpenBao extracts them and runs host processes: host user/CA trust matters;
an image's `SSL_CERT_FILE` does not configure the OpenBao host.
Declarative versions must use canonical `v0.2.2` / `v0.0.0`; unprefixed
versions can appear in the catalog but fail mounting in OpenBao 2.7.1.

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
Live revocation verifies fresh authentication. Docker registry bearer JWTs
already derived from a PAT may outlive its revocation until their own expiry;
this is distinct from the PAT's native expiry and OpenBao lease.

CI runs this on each native runner. Published artifacts get a second native
verification of the exact index digest. `verify_plugin_index.py` rejects
platform manifests and requires exactly `linux/amd64` and `linux/arm64/v8`.
The existing ARM-variant rewrite happens before resolving/signing the digest.
Commit-qualified `<version>-<commit>` tags are not overwritten by our
publisher (a re-run leaves an existing one alone); plain versions remain
aliases. Consumers pin the index digest.
After the first publish, set both new GHCR packages to **public**: clusters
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
devbox run -- task plugin:live-test -- vault-plugin-secrets-dockerhub
```

Common fields: `bao_address` (HTTPS or numeric loopback), `bao_token`
(dedicated administrative test token), `plugin_name` (declarative plugin name).
GitHub fields: `app_id`, `private_key_file` (private PEM file),
`installation_id`, `repository` (`owner/name` installed on the App),
`denied_repository` (a real private repository excluded from that App).
Docker fields: `username`, `bootstrap_pat`, `registry_repository`
(`namespace/name`, readable by the dedicated account), `manifest_digest`
(existing `sha256:...`, not a floating tag). To prove read-only restriction,
use an account that otherwise has push access to the fixture repository.

The live test asserts provider usability, denied GitHub repository / Docker
registry pull-only actions, redaction, response/lease shape, explicit revoke
and expiry-driven revocation under an eight-second OpenBao mount cap.
Docker requests 30-second native expiry and rejects absent/extended expiry.
The tests never print secrets or provider response bodies and do not force
remove failed leases. Do not enable them automatically for untrusted PRs.

The Docker live test temporarily removes only its isolated mount's config,
asserts that OpenBao revocation fails, and verifies native PAT expiry before
restoring the configuration and draining the lease. Additional Docker release
prerequisites: bootstrap PAT-management
authorization under applicable SSO/2FA, manual-token capacity, throttling and
account costs. The five-token limit in Docker docs applies to Desktop
auto-generated tokens, not manual PATs. Short native expiry precision is
documented but not verified without credentials. A failure is a blocker, not
a reason to remove expiry validation.

## Evidence / release status

- Local x86_64: both melange builds and tests, apko builds from committed
  native locks, static ELF/image smoke checks, and real OpenBao 2.7.1 OCI
  mock lifecycle passed on 2026-12-25.
- [Initial native CI](https://github.com/backend-bunny/container-dropshipping/actions/runs/51801759690)
  passed both plugins' locks/build/static ELF inspection and OpenBao OCI
  execution on x86_64 and aarch64; the native ARM locks are committed.
  [Final SDK/ACL/scanner verification](https://github.com/backend-bunny/container-dropshipping/actions/runs/51802633160)
  also passed all four native jobs. Actual public index verification awaits
  publication. Cross-compiled ELF inspection is not native execution.
- Live credentials were not supplied; neither provider's live acceptance,
  Docker short native expiry/failure safety nor capacity is claimed verified.
- No public image/index digest is recorded until authorized publication,
  signatures/provenance and both native checks have succeeded.
- Existing devbox-pinned grype scanning of both cross-compiled ARM binaries
  returned zero matches after Docker's dependency migration. An intermediate
  Vault SDK refresh still carried critical/high advisories; it was replaced,
  not accepted as the production baseline. This is a package-vulnerability
  scan, not proof of exploit reachability or absence of vulnerabilities.

| Component | Native amd64 | Native arm64/v8 |
|---|---|---|
| GitHub | [Passed build/scan/OCI lifecycle](https://github.com/backend-bunny/container-dropshipping/actions/runs/51802633160/job/160151528092) | [Passed build/scan/OCI lifecycle](https://github.com/backend-bunny/container-dropshipping/actions/runs/51802633160/job/160151528119) |
| Docker Hub | [Passed build/scan/OCI lifecycle](https://github.com/backend-bunny/container-dropshipping/actions/runs/51802633160/job/160151528117) | [Passed build/scan/OCI lifecycle](https://github.com/backend-bunny/container-dropshipping/actions/runs/51802633160/job/160151528037) |

The final native ARM lock artifacts match the committed locks. These jobs
use per-arch throwaway registries, not a public multi-arch release index.
`task plugin:pr` idempotently opens a **draft**, never merges/publishes;
complete dedicated live acceptance before promoting it.
