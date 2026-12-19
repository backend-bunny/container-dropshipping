---
title: Build pipeline
category: component
tags: [melange, apko, cosign, github-actions, devbox, ci]
---

# Build pipeline

How `components/<name>/` becomes a signed image at `ghcr.io/backend-bunny/<name>`.

## Key Facts

- Scripts: `hack/{build,test,lock,publish,discover,matrix}.sh`, `hack/lib.sh`,
  `hack/lockfile.py`. Multi-arch: [[decisions/multi-arch]] (build/test/lock
  one native `$ARCH` at a time; publish merges all archs into one index). CI and `Taskfile.yml` call the same scripts.
- Tools: `devbox.json`/`devbox.lock` (see [[decisions/devbox-toolchain]]);
  CI installs them with `.github/actions/setup-tools`.
- Outputs: `packages/<arch>/` (melange APKs) and `out/<name>/<arch>/` (`image.tar`,
  `build.lock.json`, `sbom-*.spdx.json`, `melange.rsa.pub`); publish adds
  `out/<name>/{publish.lock.json,attest/,digest}`.

## Flow (hack/build.sh)

| Step | Detail |
|------|--------|
| key | `melange keygen` in a temp dir |
| melange build | `--empty-workspace --runner bubblewrap`, signed with the temp key; private key deleted right after |
| melange test | the config's `test:` pipeline, against `./packages` + Wolfi |
| lock check | `apko lock` fresh → `lockfile.py merge` with the committed lock (fails on drift) |
| apko build | `--lockfile out/<name>/<arch>/build.lock.json --keyring-append <pub>`; SBOMs to `out/<name>/` |
| source manifest | `hack/sources.py render` → `out/<name>/<arch>/sources.{json,md}`; fails on an unpinned source |

## Source manifest (hack/sources.py)

apko's SPDX SBOM already links every APK to its upstream source
(`GENERATED_FROM`: purl with `vcs_url …@<commit>`, or `checksum=`, plus a
`downloadLocation`) and its recipe (`DESCRIBED_BY`:
`pkg:github/<repo>@<commit>#<file>`). `sources.py` flattens that per APK.
Wolfi-internal packages (`wolfi-baselayout`, `krb5-conf`) have no source
link, so their recipe commit stands in. It adds every
`usr/share/doc/*/bundled-sources.json` found in the image layers (signal-cli's
Maven jars + JDK, crowdsec-web-ui's npm packages + GeoNames data).

- **Pinned** means a 40-hex commit, a checksum, a `tarballs.cgr.dev` archive,
  or (bundled) a versioned `pkg:maven`/`pkg:npm`/`pkg:apk` purl. A tag alone is not
  pinned: that's how signal-cli's `expected-commit: ""` was caught.
- **`tarballs.cgr.dev`** is Chainguard's public, content-addressed source
  archive (`<hash>-<commit>.tar.gz`). Most Wolfi sources have a copy there,
  but not all: gcc's (libgcc, libstdc++) answered 404 on 2026-10-31. The
  name's hash is **not** the file's SHA256, so it can't verify a download.
  Its retention policy is unknown.
- `publish` attests `sources.json` (identical across arches, checked by
  `publish.sh`) on the index digest
  (`--type https://github.com/backend-bunny/container-dropshipping/sources/v1`).
  `ci` and `publish` put `sources.md` in the job summary.
- melange gets `--git-repo-url`/`--namespace backend-bunny` (`hack/lib.sh`).
  Without them, our recipe refs in the SBOM read
  `pkg:github/https:/%2Funknown%2Funknown%2Funknown@…`.
- `cosign verify-attestation` prints DSSE envelopes (`.payload`), while
  `cosign download attestation` (cosign 3) prints Sigstore bundles
  (`.dsseEnvelope.payload`). The README queries use the former.

`hack/test.sh` then loads the tarball into Docker, checks `User` is 65532
and runs `components/<name>/test.sh`.

## License notices (hack/notices.py)

Runs after `sources.py` and writes `out/<name>/notices.{json,md}`,
`notices.index.json` and `notices.pages/page-*.json`. For each package:

- **Upstream files:** files at the top of its pinned source archive matching
  `licen[cs]e|copying|copyright|notice` (+ suffix, e.g. glibc's `COPYINGv2`,
  `LICENSES`), plus a `LICENSES/` dir. Symlinks are skipped (glibc's
  `COPYING.LIB`). The `checksum=` from the purl is verified when present.
- **Canonical texts:** always added for each SPDX id in the declared license,
  from `spdx/license-list-data` pinned by commit. Deprecated GNU ids
  (`LGPL-2.1`, `GPL-2.0+`) map to `-only`/`-or-later`.
- **Bundled:** Maven jars get `META-INF` license/notice files from the jar in
  the image, plus the POM licenses (parents followed, names mapped to SPDX).
  An entry's own `license` in `bundled-sources.json` wins (libsignal: not on
  Maven Central). Entries with a GitHub `source` + `ref` get that archive's
  files. The JDK gets `jre/legal/` from the image. `pkg:npm` entries get the
  license files of their registry tarball (`source`), verified against the
  entry's `checksum` (`sha512:<hex>` from `pnpm-lock.yaml`'s integrity).
- Texts are stored once by SHA256. Sizes on 2026-10-31: haproxy 266 KiB,
  signal-cli 708 KiB, tofu-ci 737 KiB. crowdsec-web-ui 942 KiB
  (2026-11-04: 92% of the budget, its 281 npm/GeoNames entries ≈ 400 KiB).
  Since 2026-11-18, the complete JSON is compact and paginated, rather than
  failing when that document exceeds 1 MiB. No license text, metadata or
  SHA256 references are removed or changed; Markdown stays readable.
- **Pagination protocol:** base64 chunks of the complete JSON are attested
  as `…/notices-page/v2`, bound to the document SHA256 and a 1-based page
  number. A `…/notices/v2` index records each decoded chunk's size and
  SHA256, plus the complete document's size and SHA256. Every serialized
  predicate (pages **and index**) is limited to 512 KiB, leaving room for
  DSSE/base64 and signing metadata. Texts larger than a page work without
  special cases. The index itself remains bounded and fails explicitly if
  an exceptionally large page list exceeds the limit.
- Publish uploads every page **before** its index, on the same image index
  digest. Repeated signing may leave identical duplicates: assembly accepts
  those. Pages for another document are reported and skipped; multiple
  distinct indexes fail with an explicit selection error.
- **Retrieval:** verify both attestation types with cosign against the same
  pinned image digest, extract predicates as compact JSON lines, then run
  `hack/notices.py assemble INDEX_JSON PAGES_JSONL OUT_JSON`. Assembly checks
  page numbers, completeness, chunk hashes/sizes and full-document
  hash/size before writing. It does **not** verify signatures itself.
  See the root README for commands. Previously published `notices/v1`
  attestations remain readable directly; the assembled v2 document has
  the same `packages`, `bundled`, `texts` structure.
- CI runs `python3 -B -m unittest discover -s hack -p 'test_*.py'` to check
  lossless rendering, large documents/texts, page boundaries, tampering,
  missing pages, publishing retries and per-predicate byte limits.
- **Fails only if an item has no text at all**, unless it is a bundled
  entry with license `NOASSERTION` **and** a `note`: the component reviewed
  it by name@version (crowdsec-web-ui's `buffers@0.1.1`). That's a warning
  carrying the note. Canonical-only items and
  404'd archives are warnings in the job summary. Other download errors
  fail the build after 3 tries, so a network blip can't silently drop a
  notice.
- Downloads go to `.cache/notices/{sources,spdx,maven}`, keyed by
  sha256(URL) (every URL is pinned). A 404 isn't cached, so it is re-checked
  on every build, in case the archive comes back.
- Known gap: some MIT/BSD jars (argparse4j, dbus-java) carry no copyright
  line in the jar or the POM, so they only get the canonical MIT text.

## Download caches

`hack/lib.sh` passes melange `--cache-dir .cache/melange/<component>` (mounted
at `/var/cache/melange` in the build) and `--apk-cache-dir .cache/apk`
(Wolfi APKs for the build environment). Components point their language
caches there: signal-cli `GRADLE_USER_HOME=/var/cache/melange/gradle`,
tofu-ci `GOMODCACHE`/`GOCACHE` under `/var/cache/melange`.

CI persists `.cache` per component with `actions/cache` in
`.github/actions/setup-tools` (input `component`), keyed on the arch and the hash of the
component's `melange.yaml` **and** `apko.lock.<arch>.json`, with a prefix restore
key. Without the lock in the key, a Wolfi-only component (haproxy) had a
constant key and never saved new source archives. PR runs read main's
caches but write PR-scoped ones; main never restores a PR's cache.

- **Not cached on purpose:** `melange test` gets no `--apk-cache-dir` (it
  installs the just-built local APK, which must never come from a cache), and
  apko gets no `--cache-dir`: a warm apko cache served a stale *local* APK
  in [[troubleshooting/apko-lockfile-local-packages]].
- **Why:** Maven Central intermittently answers 403 to GitHub-hosted runner
  IPs. A signal-cli PR build failed on `kotlin-stdlib-2.4.10.pom` that way
  on 2026-10-23.
- To reset a cache: delete it under the repo's Actions → Caches, or bump
  `epoch` in `melange.yaml` (changes the key; also rebuilds the package).

## OCI annotations

**Version of a Wolfi-only component** (no `melange.yaml`, e.g. haproxy):
`hack/lib.sh` `component_version` reads `# version-package: <name>` from
`apko.yaml` and prints that package's version from `apko.lock.<arch>.json` with
the `-rN` dropped (`hack/lockfile.py version`). A refresh PR that bumps the
package therefore publishes a new version tag. A Wolfi epoch bump (`-r1`)
re-points the same version tag, as an `epoch` bump does for melange
components. Without the comment there is no version tag, only `sha-*`.

Each `apko.yaml` declares `org.opencontainers.image.{title,description,licenses,vendor,url,documentation}`
under `annotations:`. `build.sh`/`publish.sh` add `image.version` (from
`melange.yaml`), and apko adds `image.created` plus, via `--vcs`,
`image.source`/`image.revision` (index only). apko writes the `annotations:`
to the index, the per-arch manifest **and** the config `Labels`
(checked with apko 1.2.37). GHCR shows the index's `description` on the
package page. `hack/test.sh` fails if title/description/licenses/url (and
version, when there is one) are missing, so new components must set them.

## Workflows

| Workflow | Trigger | Permissions | Does |
|----------|---------|-------------|------|
| `ci` | pull_request, workflow_dispatch (from lock-refresh) | `contents: read` | discover changed components → build, test, publish dry run; `ci-ok` is the single required check |
| `publish` | push to main, dispatch | job: `packages`, `id-token`, `attestations: write` | build, test, `apko publish` (3 tags), `cosign sign`, `cosign attest --type spdxjson` + `…/sources/v1`, `attest-build-provenance` |
| `lock-refresh` | Mon 05:17 UTC, dispatch | `contents: read`; `pr` job: `contents`, `pull-requests`, `actions: write` | `hack/lock.sh` per component → one PR on `chore/lock-refresh` → dispatches `ci` on it |

Change discovery (`hack/discover.sh BASE`): `components/<name>/**` selects
that component. A file symlinked from another component (python-dev's
`melange.yaml`) also selects the component holding the link. `hack/`, `.github/` or `devbox.*` select all of them, as does
a missing BASE (new branch, dispatch).

Publish concurrency group: `publish-<component>-<ref>`, queued (not
cancelled).

## Gotchas

- **Lock-refresh PRs show "1 workflow awaiting approval".** Besides the
  `ci` run that `lock-refresh` dispatches, GitHub creates a `pull_request` run
  for the bot's PR and parks it for approval (author: `github-actions[bot]`).
  It's a duplicate: the dispatched run puts `ci-ok` on the same head commit.
  Leave it or cancel it; approving it just builds everything twice. First
  seen on PR #11 (2026-10-24).
- **"lock is out of step with the resolved package set" on an unrelated
  PR.** Between refresh PRs, Wolfi can rebuild a package with a new
  dependency. Every build of that component then fails the `lockfile.py merge`
  check, including a publish from `main`. Pinned version bumps alone don't
  fail it; a package added to or dropped from the set does. A PR touching
  `hack/`, `.github/` or `devbox.*` rebuilds every component and hits it
  first. Fix: dispatch `lock-refresh`, merge its PR, rebase. Don't relock an
  unrelated component inside the feature PR. Seen 2026-10-29: tofu-ci needed
  `lmdb` (new dependency after Wolfi rebuilds), first caught by the haproxy PR.
- **"GitHub Actions is not permitted to create or approve pull requests"**
  from `lock-refresh`'s `pr` job: enable Settings → Actions → General →
  "Allow GitHub Actions to create and approve pull requests" (and in the org
  settings if it is greyed out).

- **melange needs unprivileged user namespaces.** Ubuntu 24.04 AppArmor blocks
  them for binaries without a profile, and devbox's bwrap lives in
  `/nix/store`. `setup-tools` runs
  `sysctl kernel.apparmor_restrict_unprivileged_userns=0` (the runner VM is
  ephemeral). Chainguard's `setup-melange` instead adds a profile for
  `/usr/bin/bwrap`, which doesn't cover the nix binary.
- **Build deps are discovered iteratively**: a
  from-source build can fail on a missing Wolfi package. Add it to
  `environment.contents.packages` and retry.
- **Wolfi names differ from Debian** (`libzmq3-dev` → `zeromq-dev`,
  `libcurl4-openssl-dev` → `curl-dev`). Check the index:
  `https://packages.wolfi.dev/os/x86_64/APKINDEX.tar.gz`.
- **Go builds:** `busybox` is required in build packages (the pipeline runs
  `sh`), set `GOTOOLCHAIN=local`, prefer `CGO_ENABLED=0`. The `go-1.xx`
  package must satisfy the `go` directive in upstream's `go.mod`.
- **Use `--empty-workspace`**: without it melange copies the config dir into
  the workspace and `git-checkout` clones into a non-empty dir.
- **Melange records the repo's HEAD commit** in `.PKGINFO`, so local APK
  hashes change on every commit. See [[troubleshooting/apko-lockfile-local-packages]].
- **apko keyring paths:** the ephemeral pubkey is passed with
  `--keyring-append`, never listed in `apko.yaml` (so it isn't in the lock).
  `@local ./packages` is relative to the repo root: run scripts from there.
- **Transient `apko InitKeyring` nil-pointer panic** has been seen
  in CI (concurrent keyring write). Retry before debugging.
- **apko tarballs don't load under the tag you gave `apko build`** (it may add
  an arch suffix such as `-amd64`). `hack/test.sh` uses the name `docker load`
  prints. First CI run failed with `No such image: …:build`.
- **Sign the index digest, not apko's `--image-refs`.** `apko publish` pushes
  an image index (the tags point at it), but `--image-refs` lists the per-arch
  manifests inside it. The first publish signed/attested the amd64 manifest,
  so `cosign verify` on the tag's digest found no signatures.
  `hack/publish.sh` now resolves the tag's digest with
  `docker buildx imagetools inspect`.
- **No shell in distroless images**: probes must be `httpGet`/`tcpSocket`.
