# Wiki Log

Append-only, newest last. Format: `## [YYYY-MM-DD] <kind> | <subject>`.

## [2026-10-23] add | initial structure, tofu-ci + signal-cli

- Repo seeded: `components/{tofu-ci,signal-cli}`, `hack/` build scripts,
  workflows `ci` / `publish` / `lock-refresh`, `Taskfile.yml`, `devbox.json`,
  `renovate.json`.
- tofu-ci: Wolfi has only `opentofu-1.11`/`-1.12`, so tofu 1.13.1 is built
  with melange from the upstream tag (`go-1.27`, upstream goreleaser flags).
- signal-cli: the melange key is ephemeral, passed with `--keyring-append`
  rather than listed in `apko.yaml`.
- Investigated `apko lock`/`--lockfile` with melange `@local` packages (apko
  v1.4.12): control hash enforced, signature not checked, packages missing
  from the lock silently dropped. Adopted a Wolfi-only committed lock +
  build-time merge (`hack/lockfile.py`). See
  [[troubleshooting/apko-lockfile-local-packages]].
- Toolchain moved to devbox at the maintainer's request (nixpkgs: melange
  0.59.2, apko 1.2.37, cosign 3.1.3).

## [2026-10-23] fix | ci: test step couldn't find the loaded image

- First PR run: build (melange + lock merge + apko 1.2.37) passed for both
  components; `Test image` failed with `No such image: …:build`. apko's
  tarball loads under a different tag. `hack/test.sh` now uses the name from
  `docker load` output.

## [2026-10-23] fix | publish: sign the index digest

- First publish (427a816) succeeded, but the signature, SBOM and provenance
  went on the amd64 manifest (`--image-refs`), not on the index the tags
  point to: `cosign verify ghcr.io/backend-bunny/tofu-ci@sha256:d5e2f2…`
  failed with "no signatures found"; `@sha256:652948…` (per-arch) verified.
- `hack/publish.sh` now takes the tag's digest from
  `docker buildx imagetools inspect`. Changing `hack/` republishes every
  component, so this also ships correctly signed digests.

## [2026-10-23] docs | AGENTS.md: Renovate scope

- AGENTS.md now states that Renovate owns action SHAs, `# renovate:` comments
  and image digests, never touches `apko.lock.json` (lock-refresh PR only),
  and must not automerge tofu-ci tofu bumps (matches `renovate.json`).

## [2026-10-23] docs | remove consumer-specific references

- README, component READMEs, apko.yaml comment and wiki no longer name
  consumers, clusters, the predecessor repo or the replaced upstream image;
  tofu-ci is described by its runtime contract only.

## [2026-10-23] add | standard OCI annotations

- Published images only carried apko's automatic `created`/`source`/
  `revision`. Added title, description, licenses, vendor, url and
  documentation to each `apko.yaml`, plus `image.version` from the build
  scripts; `hack/test.sh` enforces them. Lock `config.checksum` updated
  (comment/annotation-only config change, package set unchanged).

## [2026-10-23] add | download caches for melange builds

- signal-cli PR build failed: Maven Central returned 403 to the runner
  (artifact fine from elsewhere; transient IP block). Gradle and Go now keep
  their downloads in melange's `--cache-dir`, Wolfi build-env APKs go to
  `--apk-cache-dir`, and CI persists `.cache/` per component with
  `actions/cache`. See `components/build-pipeline.md` → Download caches.

## [2026-10-23] change | lock-refresh without a GitHub App; AGENTS.md refresh

- `lock-refresh` now opens its PR with `GITHUB_TOKEN` and runs `ci` on the
  branch via `workflow_dispatch` (exempt from the no-trigger rule); `ci`
  gained a `workflow_dispatch` trigger. Needs the repo setting "Allow GitHub
  Actions to create and approve pull requests". The App variable/secret are
  no longer used.
- Waiting on renovatebot/renovate#38142 (apko manager + `apko.lock.json`
  updates) before Renovate can take over lock refreshes. See
  [[decisions/lockfiles-refresh-prs]].
- AGENTS.md: removed private consumer/repo names, updated to the current
  design (Wolfi-only locks, devbox, OCI annotations, caches, index-digest
  signing).

## [2026-10-24] fix | renovate: melange version + commit in one regex span

- The Dependency Dashboard showed `opentofu/opentofu` v1.13.2 as Errored
  ("Error updating branch: update failure"). The `combination` strategy kept
  only the `expected-commit` line as the replace span, so the version could
  never be bumped.
- tofu-ci `melange.yaml`: the commit moved to `vars.expected-commit` right
  below `package.version`. `renovate.json` now uses one regex with an optional
  commit group. See `troubleshooting/renovate-update-failure.md`.

## [2026-10-24] docs | README header image

- Added `docs/assets/header.svg` (customs-declaration banner) at the top of
  `README.md`. It is a hand-written SVG with no external fonts or assets.
  Every checkbox on it must hold for every image: "pinned packages" (apko
  lockfile) and "SBOM, provenance, signature" are ticked; "Dockerfile",
  "root" and "apt" are struck. Not "shell": tofu-ci is a toolbox.

## [2026-10-24] change | lock-refresh PRs request maintainer review

- First refresh PR (#11: brotli 1.2.1-r0 → r1 in tofu-ci) needed the repo
  setting "Allow GitHub Actions to create and approve pull requests"; its
  dispatched `ci` ran green on ubuntu-26.04 runners, and a duplicate
  `pull_request` run sat awaiting approval (harmless; see build-pipeline
  gotchas).
- `create-pull-request` now sets `reviewers`/`assignees: backend-bunny`, so
  the maintainer is emailed the bump list. Merging stays manual; automerge
  options are recorded in [[decisions/lockfiles-refresh-prs]].

## [2026-10-29] add | haproxy component (Wolfi-only)

- `components/haproxy`: HAProxy 3.4 LTS (3.4.7) from Wolfi's
  `haproxy-3.4-nocaps`, with no melange. `-nocaps` avoids the file
  capability (EPERM under drop-ALL) and the bash dependency of `haproxy-3.4`.
- `hack/lib.sh` `component_version` falls back to the locked version of the
  package named by `# version-package:` in `apko.yaml` (new
  `hack/lockfile.py version`). Without it a Wolfi-only component would get
  only `sha-*` tags. See [[components/build-pipeline]].
- Local check: lock + apko build passed and the publish dry run printed
  `3.4.7`, `3.4.7-20261029`, `sha-*`. `task test -- haproxy` passed in a
  regular shell (version, features, no shell, `-c`, live frontend + admin
  socket, all with `--cap-drop ALL`). In the agent session Docker wasn't
  reachable and unix sockets are blocked, so only a bwrap rootfs run worked
  there.

## [2026-10-29] change | direnv `.envrc`

- Committed `.envrc` (`eval "$(devbox generate direnv --print-envrc)"`):
  `direnv allow` loads the devbox toolchain on `cd`. Noted in `README.md`
  and [[decisions/devbox-toolchain]].

## [2026-10-29] incident | tofu-ci lock drift (lmdb)

- haproxy PR CI failed in `build (tofu-ci)`: `not in lock: lmdb (x86_64)`.
  Wolfi rebuilds since #13 added `lmdb` to tofu-ci's resolved set. The
  haproxy PR changes `hack/`, so every component was rebuilt. Fix:
  dispatch `lock-refresh`, merge, then rebase. Gotcha added to
  [[components/build-pipeline]].

## [2026-10-29] change | licensing quick fixes

- Repo licensed Apache-2.0 (`LICENSE`, canonical text from apache.org).
- signal-cli: `copyright:` in `melange.yaml` (GPL-3.0-only; AGPL-3.0-only
  for the libsignal-client jar; GPL-2.0-only WITH Classpath-exception-2.0
  for `jre/`), and the same three in the `licenses` annotation (relocked).
- README Licenses section (SBOM query, source pointers, unofficial-build /
  trademark notice) and a License section per component README.
- Not done yet: our own source bundles and license texts in the images. See
  [[decisions/licensing]].

## [2026-10-30] docs | license disclaimer

- README Licenses section: user-responsibility / no-warranty paragraph,
  modelled on Docker official images' common license text.
- [[decisions/licensing]]: comparison with Docker official images and
  linuxcontainers. Next step is a per-image source manifest.

## [2026-10-30] add | per-image source manifest

- `hack/sources.py` renders `out/<c>/sources.{json,md}` from the apko SBOM
  (+ `bundled-sources.json` files in the image). `build.sh` runs it and fails
  on unpinned sources. `publish` attests it as `…/sources/v1`, and `ci` and
  `publish` show it in the job summary.
- signal-cli: pinned `expected-commit` (v0.14.9 = `3997429…`), Renovate
  datasource moved to `github-tags`, and the bundled jars + JDK are declared
  via a Gradle init script.
- melange now gets `--git-repo-url`/`--namespace` (the recipe refs were
  `unknown/unknown`).
- Checked: `verify-attestation` output uses `.payload`, so the README SBOM
  query was already right.

## [2026-10-31] add | license notices attestation

- `hack/notices.py` gathers license/notice files from each package's pinned
  source archive (41 archives, 79 MiB across all images, cached in
  `.cache/notices`), plus the jars' `META-INF` files, the JDK's `jre/legal`
  and the canonical SPDX texts. `build.sh` runs it, `publish` attests
  `…/notices/v1`, and `ci`/`publish` summarize it.
- Findings: gcc's archive is 404 on `tarballs.cgr.dev`. The name hash isn't
  the file's SHA256. libsignal isn't on Maven Central (so `license` was added
  to bundled-sources.json). glibc's licenses are `COPYINGv2`/`v3` + `LICENSES`.
- The setup-tools cache key now includes `apko.lock.json`.
- `sources.py` exports `checksum` and shares `image_files()`.
- Sizes: haproxy 266 KiB, signal-cli 708 KiB, tofu-ci 737 KiB (budget 1 MiB).

## [2026-10-31] add | python and python-dev images

- New components `python` (distroless) and `python-dev` (toolbox), modelled
  on Chainguard's `python:latest` / `latest-dev`. CPython 3.15.2 is built
  from the upstream tag with melange: Wolfi's `python-3.15` builds the 3.15
  branch and was at 3.15.1_git20261024.
- python-dev's `melange.yaml` symlinks python's; `hack/discover.sh` now
  follows symlinks. Renovate tracks `python/cpython` (3.15.x only) and skips
  the symlink.
- OpenSSL 4.0 without Wolfi's patches (v3.15.2 already supports it).
- Root README: component table rows + "Python" in the trademark note.
- See [[components/python]].
- Fix: python-dev lock failed (py3.15-pip's dep went to Wolfi's
  python-3.15-base). Pinned `python-3.15-base@local` and listed `./packages`
  also untagged. Lock generated from the user's built APKs, re-signed with a
  throwaway key in `$TMPDIR`; `apko build` + `sources.py` passed there.

## [2026-11-04] add | crowdsec-web-ui image

- New component `crowdsec-web-ui` (AGPL-3.0-only, so redistribution is
  fine). Built from tag 2026.11.3 with melange on Wolfi `nodejs-24`
  (24.22.2, same as upstream's pin). pnpm 12.16.1 via corepack (Wolfi has
  10.33). better-sqlite3 compiled from source (its prebuilt addons are
  deleted). GeoNames snapshot baked in, as upstream does. Distroless,
  `/app` layout and `/app/data` kept from upstream.
- `bundled-sources.json` lists 281 npm packages + GeoNames files.
  `sources.py` accepts versioned `pkg:npm` purls. `notices.py` harvests npm
  registry tarballs (sha512-verified). It accepts a no-license item only
  with a review `note`, which the component sets per name@version
  (`buffers@0.1.1`, the one npm package declaring no license).
- devbox: grype 0.120.0 added (local scans; CI installs it but doesn't run
  it). Scan with `GRYPE_DB_CACHE_DIR` in `$TMPDIR` from the agent sandbox.
- Decisions with the user: keep the unpinned GeoNames snapshot; per-package
  review for unlicensed deps (not a general warning); Renovate for this dep
  weekly on Monday with `minimumReleaseAge: 3 days`.
- Licensing decision: AGPL apps, CC-BY data and NOASSERTION recorded.
- Rehearsed in an apko minirootfs + bwrap (melange git-checkout can't reach
  GitHub from the agent sandbox). The user ran `task lock` + `task test`.
- grype 0.120.0: upstream's image has 200 matches / 103 ids (178 Debian, 18
  in npm's global install, 2 gosu, 1 app: csv-parse). Ours: 1 (the same
  csv-parse Medium).
- notices.json is 942 KiB, close to the 1 MiB budget (see the component
  page).
- Root README component row. See [[components/crowdsec-web-ui]].

## [2026-11-18] fix | compact license notice attestations

- PR #36's crowdsec-web-ui build produced 1,059,981 bytes of notices,
  exceeding the 1,048,576-byte budget. `hack/notices.py` now emits compact
  JSON, preserving every license text, metadata field and SHA256 reference
  without raising the limit or changing the `notices/v1` schema.
- Added standard-library rendering tests to CI: lossless compaction,
  unchanged Markdown, exact byte-limit acceptance/rejection, missing-text
  rejection and the reviewed NOASSERTION exception.
- Verified the full PR build, image smoke test and publish dry run.
  Notices are now 1,025,970 bytes (22,606 below budget); all 206 text
  hashes and references across 302 items validate.
- See [[components/build-pipeline]] -> License notices.

## [2026-11-18] change | paginated notice attestations

- Compact JSON was only a tactical fix: 22 KiB of headroom would not
  accommodate continued dependency growth. Replaced the single notice
  predicate with bounded `notices-page/v2` attestations and a
  `notices/v2` index, published last on the same image digest.
- Every predicate is limited to 512 KiB. Base64 chunks allow even a single
  large license text to span pages. The index commits to chunk order,
  sizes and SHA256 hashes, plus the complete document's size and SHA256.
- `hack/notices.py assemble` reconstructs verified predicates only after
  completeness and integrity checks. Identical signing retries are
  accepted; conflicting indexes and corrupt or missing pages fail.
- Updated publishing, CI regression tests, retrieval commands and the
  licensing/component wiki pages. Legacy `notices/v1` remains documented.
- Validation: 18 regression tests pass. The actual PR image's notices
  round-trip byte-for-byte through three pages (523,371, 523,371 and
  321,539 bytes), with a 448-byte index. Publishing command checks confirm
  pages precede the index and a failed page prevents index publication;
  no registry writes were performed.

## [2026-12-15] fix | test the local Python APK

- Lock-refresh PR #54 failed because melange's test environment selected
  Wolfi's newer Python branch snapshot instead of the just-built APK.
- Pin the test environment's `python-3.15` to `package.full-version`.
  The shared recipe applies to both Python images; no test APK cache is used.

- Local relocking also exposed duplicate Wolfi Python APKs when the branch
  snapshot sorts above the local release. Exact `name=version-r0@local`
  constraints select only our release APKs. Renovate tracks those pins, and
  both Python locks are regenerated with the signed local build.

## [2026-12-15] change | Python 3.15.3

- Update the shared Python recipe to the pinned 3.15.3 release.
- Remove Wolfi Python packages from python-dev's committed lock: the fresh
  resolver replaces them with the locally built release APKs, which are
  merged at build time. CI checks the resulting Wolfi package set.

## [2026-12-15] change | CrowdSec Web UI 2026.12.5

- Update to the pinned 2026.12.5 release and include the reviewed weekly
  Wolfi locks to resolve the missing `wolfi-openssl-cbom` dependency.

## [2026-12-19] add | arm64 (aarch64) images

- Every component ships `x86_64` + `aarch64` except signal-cli (libsignal JNI is
  x86_64-only upstream). Native builds on `ubuntu-26.04-arm`, per-arch
  `apko.lock.<arch>.json` (renamed from `apko.lock.json`), `hack/matrix.sh`,
  build matrix in `ci`/`publish`/`lock-refresh`, per-component multi-arch
  `apko publish`, per-arch SBOM attestations. See [[decisions/multi-arch]].
- x86_64 locks regenerated (apko.yaml changed, so the config checksum did);
  haproxy's aarch64 lock generated locally. The other aarch64 locks need an
  arm64 host (melange builds the `@local` packages): take them from a
  `lock-refresh` run.
- Relocking pulled in today's Wolfi: openssl now depends on empty metapackages
  `PQC-MLDSA/-MLKEM/-SLHDSA/-RFC-10024` (`PQC-RFC-10024` is
  `LicenseRef-scancode-ietf`, no SPDX text, no source). `hack/notices.py`
  fails with "no license text at all for: PQC-RFC-10024", so every build of a
  component with openssl (haproxy, python, ...) fails at the notices step.
  Independent of arm64. Fixed in `hack/notices.py`: an APK whose only files are
  its own SBOM under `var/lib/db/sbom/` (read from the image's apk db) owes no
  notice, so it is accepted with a warning and marked `"empty": true`.
- Cold arch-keyed caches made every job download its source archives at once;
  GitHub answered `429` to crowdsec-web-ui's. `notices.py` `fetch` now retries
  up to 6 times, honouring `Retry-After` (capped at 120s).

## [2026-12-19] fix | publish: merge per-arch sources/notices instead of requiring identical

- First multi-arch publish on main: tofu-ci and signal-cli published, haproxy,
  python, python-dev and crowdsec-web-ui failed in `publish.sh` with
  "sources.json differs between x86_64 and aarch64" (python-dev: notices).
  Content was equal; only package order differed (install order is per arch),
  plus libquadmath being an empty package on aarch64 (`"empty": true`).
  `sources.py merge` / `notices.py merge` now produce a sorted, order-independent
  union, which is what gets attested on the index digest. See [[decisions/multi-arch]].

## [2026-12-19] add | python: hardening audit against the OpenSSF compiler options guide

- Audited the python build: Wolfi's gcc already applies the guide through
  `openssf-compiler-options` on both arches; measured RELRO/`-z now`/PIE/NX/CET
  on the built ELF files. Added `-fzero-call-used-regs=used-gpr` and a
  hardening check in the melange `test:`. The "linker hardening options not
  enabled by '-fhardened'" warnings are from the `-flto` links and harmless.
  Details and the options deliberately not applied: [[components/python]].

## [2026-12-20] fix | python publish: artifact name clash, flaky apko lock

- `publish (python)` failed on main with `expanding python-3.15-base: ... flate:
  corrupt input`: the `build-python-*` artifact pattern also matched
  `build-python-dev-*`, so both components' APKs were extracted over each other.
  Artifacts are now `build_<component>_<arch>`. See [[decisions/multi-arch]].
- `build (python-dev, x86_64)` failed on main with the apko solver error from
  PR 55: a ~1-in-12 nondeterministic failure of `apko lock`, not tied to a
  version. `fresh_lock` retries. See [[components/python]].
- Also seen once: crowdsec-web-ui aarch64 `notices.py` got a GitHub 302 redirect
  loop for the nodejs/node archive. It then failed again on PR 61 (x86_64): the
  archive is new since the lock refresh, a failed job never saves its cache, so
  every run re-downloads it anonymously from codeload, which answers 429 or
  redirect loops (reproduced: 429 from a home IP). `notices.py` now fetches
  `github.com/<o>/<r>/archive/<ref>.tar.gz` through
  `api.github.com/repos/<o>/<r>/tarball/<ref>` when `GITHUB_TOKEN` is set
  (read-only `github.token`, passed to the build step in ci and publish, not
  forwarded across redirects). node's 124 MiB archive: 20 s locally.

## [2026-12-20] add | vault-plugin-secrets-gitlab; arm64 index variant

- New component `vault-plugin-secrets-gitlab` 0.12.1 (OpenBao OCI plugin), x86_64
  + aarch64. Go from the tag with Wolfi `go-1.26`, one static binary at
  `/vault-plugin-secrets-gitlab` (upstream's own OCI image layout, so OpenBao's
  `plugin` block works with our image name). Verified: melange test, image
  smoke test, and the binary registered and mounted in an OpenBao 2.6 dev
  server. The aarch64 lock was resolved from the Wolfi aarch64 index with the
  `@local` package left out (it is stripped from committed locks anyway); CI's
  `lockfile.py merge` checks it. See [[components/vault-plugin-secrets-gitlab]].
- `publish.sh` now rewrites the index so arm64 entries carry `variant: v8`
  (OpenBao wouldn't match apko's variant-less `linux/arm64`). Applies to all
  components. See [[decisions/multi-arch]].

## [2026-12-25] add | GitHub and Docker Hub OpenBao secrets plugins

- Pin GitHub v0.2.2 and review Docker Hub source commit d96fde0; commit the
  requested supply-chain review. GitHub is conditionally acceptable; unchanged
  Docker Hub is not recommended for production.
- Add distroless static plugin recipes, non-root OCI contracts, Docker Hub
  compatibility/module patches and focused tests. Provider-native PAT expiry,
  scope validation, bounded/redacted HTTP and idempotent revoke are mandatory.
- Migrate Docker Hub to OpenBao SDK 2.7.1 and current transitive security
  fixes; the initial Vault SDK update still scanned with critical/high
  advisories. Final cross-compiled ARM executables scan with zero grype
  matches (not a reachability assessment).
- Add devbox-pinned OpenBao/Go, native OCI mock acceptance and opt-in live
  tests with private credential files. Both local x86_64 OCI lifecycles pass
  using OpenBao 2.7.1; ARM cross-compiled static ELFs inspect correctly but do
  not constitute native execution evidence.
- Native lock-refresh can return plugin-only locks/evidence as artifacts
  without touching the weekly PR; `plugin:native-ci` dispatch is idempotent.
  Publish verifies the actual amd64 + arm64/v8 index before signing and native
  post-publish jobs consume the index digest.
- Add commit-qualified, non-overwritten plugin version tags and nix-host
  bootstrap/configuration/lease documentation. Live-provider behavior and
  registry publication remain explicit release gates. See
  [[components/openbao-secrets-plugins]].
- Native plugin-only lock-refresh run 51801759690 passed all four native
  build/OCI jobs and supplied both ARM locks. Final SDK/ACL/scanner changes
  are separately checked in run 51802633160 before release.
- Document that Docker PAT expiry/revocation blocks fresh authentication but
  does not promise immediate invalidation of already-issued registry JWTs.
- Final run 51802633160 passed all four native build/static ELF/zero-match
  scan/OpenBao OCI lifecycle jobs. Its native ARM lock artifacts match the
  committed locks. Publication and dedicated live credentials remain pending;
  packaging is offered as a draft PR, not a production-ready release.

## [2026-12-25] docs | move the upstream plugin review into the wiki

- `SECURITY-REVIEW.md` is now [[decisions/upstream-plugin-trust]]; links and
  the draft PR description follow. Removed a private consumer name from the two
  plugin READMEs (public repo rule in AGENTS.md).

## [2026-12-25] change | split the plugins; scan report-only

- Docker Hub moved to a follow-up PR: it isn't publishable before live
  acceptance, and merging publishes.
- The plugin grype scan reports only, so a new advisory can't block the
  lock-refresh PR for every component.
- A publish re-run no longer fails on an existing `<version>-<commit>` tag;
  post-publish verification logs in to GHCR (new packages start private).
- GitHub plugin gets upstream's version ldflags; tests read the version from
  `melange.yaml`.

## [2026-12-25] add | Docker Hub plugin, stacked on the GitHub one

- Restores the recipe, patch and test paths. Don't merge until live
  acceptance against Docker Hub passes: merging publishes.
