---
title: vault-plugin-secrets-gitlab image
category: component
tags: [openbao, vault, plugin, gitlab, go, melange, oci-plugin]
---

# vault-plugin-secrets-gitlab image

Secrets engine plugin that creates/revokes GitLab access tokens, packaged for
OpenBao's OCI plugin loading (`plugin "secret" "gitlab" { image = ... }`).

## Key Facts

- Configs: `components/vault-plugin-secrets-gitlab/{melange.yaml,apko.yaml,apko.lock.<arch>.json,test.sh}`
- Upstream `ilijamt/vault-plugin-secrets-gitlab` **v0.12.1**, commit
  `91d81c05…` (lightweight tag), MIT, Go 1.26.3 (`go-1.26` from Wolfi).
- Image: `/vault-plugin-secrets-gitlab` (static, mode 755) is also the
  entrypoint; uid/gid 65532; Wolfi `ca-certificates-bundle`; no shell.
  Matches upstream's `FROM scratch` image, so `binary_name` is identical.
- Build flags copy upstream's `.goreleaser.yaml`; `BuildDate` = commit date.
- Annotation license `MIT AND MPL-2.0` (HashiCorp libs); the other compiled-in
  modules (Apache-2.0, BSD, MIT) are not individually declared, as for tofu-ci.
- Renovate: generic melange `# renovate:` regex, `github-tags`.

## Gotchas

- It is a **rebuild**: its SHA256 differs from upstream's release binary. The
  `sha256sum` setting in OpenBao must be taken from this image, per arch
  (command in the README).
- Run alone the binary exits 1 ("This binary is a plugin"). Smoke tests rely
  on that, not on a `--version` flag (there is none).
- OpenBao needs `linux/arm64/v8`: see the variant note in
  [[decisions/multi-arch]].
- The aarch64 lock was made without a native arm64 host: `apko lock` on the
  config minus the `@local` line, then the config name/checksum from the
  x86_64 lock and the `./packages/aarch64` repository entry. Equal to what
  `task lock` writes (locals are stripped). Next `lock-refresh` regenerates it.
