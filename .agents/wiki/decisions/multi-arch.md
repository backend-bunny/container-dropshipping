---
title: Multi-arch images (x86_64 + aarch64)
category: decision
tags: [arm64, aarch64, ci, apko, melange, lockfile, publish]
date: 2026-12-19
---

# Multi-arch images (x86_64 + aarch64)

## Context

Until 2026-12-19 everything was `x86_64` only (all consumers were amd64). arm64
consumers now exist, so every image ships both architectures, except
signal-cli (below).

## Decision

- **Native builds, no emulation.** `hack/matrix.sh` turns the discovered
  components into a `{component, arch, runner}` matrix from each `apko.yaml`'s
  `archs:` (`x86_64` → `ubuntu-26.04`, `aarch64` → `ubuntu-26.04-arm`).
  Standard arm64 runners are free for public repos. melange builds
  (CPython, Gradle/JDK, Go) under QEMU would be far slower, and `melange test`
  and the image smoke test must run the real binaries. devbox.lock already
  carried `aarch64-linux` for every tool.
- **`ARCH`** (`hack/lib.sh`) defaults to `uname -m`; CI sets it from the matrix.
  `hack/{build,test,lock}.sh` work on one arch at a time; outputs are
  `out/<c>/<arch>/` and `packages/<arch>/` (melange's own layout).
- **One lock per arch**: `components/<c>/apko.lock.<arch>.json`. A lock must be
  generated where the arch's `@local` melange packages can be built (their
  SCA deps such as `so:ld-linux-aarch64.so.1` are arch-specific, so
  they can't be resolved from another arch's build). All locks record the
  `apko.yaml` checksum, so **any config change stales every arch's lock**:
  relock the host arch (`task lock -- <c>`) and take the other from a
  `lock-refresh` run (artifact `lock-<c>-<arch>`). Wolfi-only components can be
  locked for any arch anywhere (`ARCH=aarch64 task lock -- haproxy`).
  `lock-refresh` runs the lock matrix on native runners and one PR holds all.
- **Publish** (`publish.yml`): `build` matrix (component × arch: build, test,
  upload `out/<c>/<arch>` minus `image.tar` + `packages/<arch>`) → `publish`
  matrix (per component): download the artifacts, `hack/publish.sh` merges the
  per-arch build locks (`lockfile.py combine`) and runs one
  `apko publish --arch x86_64,aarch64`, giving one index. Each arch's melange
  public key (ephemeral, one per build) goes to `--keyring-append`.
  `publish` runs `if: !cancelled()` after *all* builds so one failing component
  doesn't block the others; a component missing an arch's artifacts fails in
  `publish.sh`, so an index is never pushed with a missing arch.
- **Attestations on the index digest:** cosign signature, one SPDX SBOM per
  arch (predicates name their arch), provenance, and the sources + license
  notices, which describe the image rather than an arch. `publish.sh` merges
  the per-arch manifests (`sources.py merge`, `notices.py merge`) into a sorted
  union in `out/<c>/attest/`: apko installs packages in a different order per
  arch, and some packages exist on one arch only (libquadmath is real on
  x86_64 and an empty stub on aarch64; a package counts as "installs no files"
  only if it does so on every arch). The first publish on main failed on a
  "must be identical" check for exactly these reasons.
- **Artifact names are `build_<component>_<arch>`**, matched with
  `build_<component>_*`. With `build-<component>-*`, python's publish job also
  downloaded python-dev's artifacts; `merge-multiple` then wrote both builds of
  `packages/aarch64/python-3.15-base-*.apk` to the same path and apko failed with
  "flate: corrupt input". Never use a pattern that is a prefix of another
  component's name.
- **Cache key** includes the arch (`setup-tools` input `arch`).
- **arm64 index entries get `variant: v8`** (2026-12-20). apko writes
  `linux/arm64` with no variant (`ToOCIPlatform` only sets one for armv6/v7).
  OpenBao's OCI plugin loader asks for `linux/arm64/v8` and found no match.
  `publish.sh` re-pushes the index right after `apko publish` with
  `docker buildx imagetools create` (`hack/index_variant.py` builds the
  arguments: one descriptor per manifest, plus the index annotations, since
  buildx can't take an index document). Manifests and layers are unchanged and
  the rewrite happens before the digest is read, so the signed digest is the
  rewritten index's. Applies to every component with an `aarch64` arch.

## signal-cli stays x86_64

Upstream's libsignal-client jar bundles only the x86_64 Linux JNI library
(`libsignal_jni_amd64.so`). arm64 needs libsignal built from source with Rust
(the community repos exquo/signal-libs-build and AlexMakesSoftware/signal-cli-arm64
do this on ARM runners). Not done yet: the AGPL source would need pinning in
`bundled-sources.json`, and the build is heavy. Revisit when a consumer needs it.

## Gotchas

- Adding `aarch64` to `archs:` changes `apko.yaml`, so the existing x86_64
  locks were regenerated at the same time (also picking up that day's Wolfi
  bumps).
- `apko lock --arch aarch64` of a Wolfi-only component works from an x86_64
  host, as does `apko build` for a foreign arch; running or testing the image
  does not.
- Local `hack/test.sh` only tests the host arch.
