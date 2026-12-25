# Wiki Index

Operational knowledge for **backend-bunny/container-dropshipping**. Read this
before troubleshooting; update it after every change (and append to
[log.md](log.md)).

## Components

| Page | Summary |
|------|---------|
| [components/build-pipeline.md](components/build-pipeline.md) | hack/ scripts, workflows, devbox toolchain, change discovery, publish/sign flow, source manifest, paginated license notices with integrity-checked reconstruction, download caches and gotchas |
| [components/tofu-ci.md](components/tofu-ci.md) | OpenTofu 1.13.1 CI toolbox for GitLab Kubernetes-executor jobs; tofu built with melange (not in Wolfi) |
| [components/signal-cli.md](components/signal-cli.md) | signal-cli, Gradle/JDK 25 from source, jlink-trimmed runtime, distroless |
| [components/haproxy.md](components/haproxy.md) | HAProxy 3.4 LTS straight from Wolfi (`-nocaps`, no melange), distroless; version from the lock |
| [components/crowdsec-web-ui.md](components/crowdsec-web-ui.md) | CrowdSec Web UI 2026.12.5 (Node 24, pnpm via corepack), better-sqlite3 built from source, GeoNames baked in, npm packages in bundled-sources.json, distroless; upstream grype baseline |
| [components/vault-plugin-secrets-gitlab.md](components/vault-plugin-secrets-gitlab.md) | OpenBao/Vault GitLab token plugin 0.12.1, Go from source, one static binary at `/vault-plugin-secrets-gitlab` for OpenBao's OCI plugin loading, distroless, amd64 + arm64/v8 |
| [components/openbao-secrets-plugins.md](components/openbao-secrets-plugins.md) | GitHub App v0.2.2 and pinned/patched Docker Hub PAT plugins; native OCI acceptance, live-test prerequisites, supply-chain verdict and remaining release gates |
| [components/python.md](components/python.md) | python (distroless) + python-dev (toolbox), CPython 3.15.3 from the tag with melange (Wolfi builds the branch), exact-version apko constraints and melange tests, shared recipe via symlink, Renovate 3.15.x |

## Decisions

| Page | Summary |
|------|---------|
| [decisions/ephemeral-melange-keys-keyless-cosign.md](decisions/ephemeral-melange-keys-keyless-cosign.md) | Throwaway melange key per build; image trust from keyless cosign + attestations |
| [decisions/lockfiles-refresh-prs.md](decisions/lockfiles-refresh-prs.md) | Committed apko lockfiles (Wolfi-only), weekly refresh PR via GITHUB_TOKEN + dispatched ci; waiting on Renovate's apko manager (renovatebot/renovate#38142) |
| [decisions/devbox-toolchain.md](decisions/devbox-toolchain.md) | melange/apko/cosign pinned with devbox (nixpkgs), shared by CI and local |
| [decisions/multi-arch.md](decisions/multi-arch.md) | x86_64 + aarch64 on native runners, per-arch locks, build matrix → one index per component, per-arch SBOMs, arm64 index variant v8, signal-cli stays x86_64 (libsignal JNI) |
| [decisions/upstream-plugin-trust.md](decisions/upstream-plugin-trust.md) | Supply-chain/security verdict on the GitHub and Docker Hub plugin upstreams: reviewed commits, finding, evidence, residual trust |
| [decisions/licensing.md](decisions/licensing.md) | Repo Apache-2.0; image licenses via annotation + SBOM; README notices; source manifest + license notices attestations per image; AGPL apps, CC-BY data, NOASSERTION; open: own source archive |

## Troubleshooting

| Page | Summary |
|------|---------|
| [troubleshooting/apko-lockfile-local-packages.md](troubleshooting/apko-lockfile-local-packages.md) | How `apko build --lockfile` treats melange-built `@local` packages (control hash enforced, silent drops), and the merge workaround |
| [troubleshooting/renovate-update-failure.md](troubleshooting/renovate-update-failure.md) | Renovate "Error updating branch: update failure" on melange version + `expected-commit`: one regex span, not `combination` |
