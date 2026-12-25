# Shared by the hack/*.sh scripts (sourced; cwd is the repo root).

# Architecture to build/lock, in apko/Wolfi naming (x86_64, aarch64). Builds are
# native (no emulation): CI runs each arch on a matching runner.
ARCH=${ARCH:-$(uname -m)}
REGISTRY=${REGISTRY:-ghcr.io/backend-bunny}
MELANGE_RUNNER=${MELANGE_RUNNER:-bubblewrap}
# Download caches reused across builds (CI restores/saves this dir per
# component): language deps at /var/cache/melange inside the build, and the
# Wolfi APKs for melange's build environment.
CACHE_DIR=${CACHE_DIR:-.cache}
# Recorded as the recipe source in melange's SBOMs (auto-detection yields
# "unknown/unknown").
REPO_URL=https://github.com/backend-bunny/container-dropshipping

# Reproducible timestamps for melange and apko: the commit being built.
SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$(git log -1 --format=%ct)}
export SOURCE_DATE_EPOCH

component_dir() {
  local dir=components/${1:?component name required}
  if [[ ! -f $dir/apko.yaml ]]; then
    echo "error: no such component: $1 (expected $dir/apko.yaml)" >&2
    return 1
  fi
  echo "$dir"
}

# Architectures component $1 ships (apko.yaml's `archs:` list), one per line.
component_archs() {
  awk '/^archs:/ { in_archs = 1; next }
       in_archs && /^  - / { print $2; next }
       in_archs { exit }' "components/${1:?component name required}/apko.yaml"
}

# Committed lock of component $1 for architecture $2 (default $ARCH).
lock_file() {
  echo "components/${1:?component name required}/apko.lock.${2:-$ARCH}.json"
}

# Fail unless component $1 ships architecture $ARCH.
require_arch() {
  if ! component_archs "$1" | grep -Fxq "$ARCH"; then
    echo "error: $1 does not ship $ARCH (archs: $(component_archs "$1" | paste -sd' '))" >&2
    return 1
  fi
}

# Upstream version: melange.yaml's package.version or, for Wolfi-only
# components, the locked version of the package named by apko.yaml's
# `# version-package: <name>` comment. Empty if neither exists.
component_version() {
  local dir=components/$1 pkg
  if [[ -f $dir/melange.yaml ]]; then
    awk '/^  version:/ { gsub(/"/, "", $2); print $2; exit }' "$dir/melange.yaml"
    return
  fi
  pkg=$(awk '/^# version-package:/ { print $3; exit }' "$dir/apko.yaml")
  [[ -n $pkg ]] || return 0
  # The first arch's lock is authoritative for the version (and so the tags).
  python3 hack/lockfile.py version "$(lock_file "$1" "$(component_archs "$1" | head -n1)")" "$pkg"
}

# apko arguments adding the upstream version as an OCI annotation (and label),
# for components that have one. Usage: mapfile -t args < <(version_annotation c)
version_annotation() {
  local version
  version=$(component_version "$1")
  [[ -z $version ]] || printf '%s\n' --annotations "org.opencontainers.image.version:$version"
}

# Build (and, unless $4 is "notest", test) component $1's melange package
# into ./packages/$ARCH, signed with a throwaway key. The private key is deleted as
# soon as the APKs are signed; its public half is copied to $3 for apko.
# Key generation happens in a subdir of $2, a temp dir the caller removes.
build_packages() {
  local c=$1 tmp=$2 pub=$3 mode=${4:-test} dir=components/$1
  rm -rf "packages/$ARCH"
  : > "$pub"
  [[ -f $dir/melange.yaml ]] || return 0

  local key=$tmp/keygen
  mkdir -p "$key"
  (cd "$key" && melange keygen >/dev/null)
  mkdir -p "$CACHE_DIR/melange/$c" "$CACHE_DIR/apk"
  local sources=(--empty-workspace)
  # Patched components check out upstream into source/, beside local patches.
  [[ ! -d $dir/patches ]] || sources=(--source-dir "$dir")
  melange build "$dir/melange.yaml" \
    --arch "$ARCH" --runner "$MELANGE_RUNNER" "${sources[@]}" \
    --cache-dir "$CACHE_DIR/melange/$c" --apk-cache-dir "$CACHE_DIR/apk" \
    --git-repo-url "$REPO_URL" --namespace backend-bunny \
    --signing-key "$key/melange.rsa" --out-dir packages
  cp "$key/melange.rsa.pub" "$pub"
  rm -rf "$key"

  if [[ $mode != notest ]]; then
    melange test "$dir/melange.yaml" \
      --arch "$ARCH" --runner "$MELANGE_RUNNER" \
      --repository-append ./packages --keyring-append "$pub" \
      --repository-append https://packages.wolfi.dev/os \
      --keyring-append https://packages.wolfi.dev/os/wolfi-signing.rsa.pub
  fi
}

# `apko lock` of component $1 against the current ./packages, written to $3.
fresh_lock() {
  local c=$1 pub=$2 out=$3 keys=()
  [[ -s $pub ]] && keys=(--keyring-append "$pub")
  # apko's solver is nondeterministic: python-dev's `apko lock` fails about 1 in
  # 12 runs ("solving py3.15-pip ... cmd:python3.15") and succeeds, with the same
  # result as every other success, on a retry.
  local attempt
  for attempt in 1 2 3 4 5; do
    apko lock "components/$c/apko.yaml" --arch "$ARCH" "${keys[@]}" --output "$out" && return 0
    echo "apko lock attempt $attempt/5 failed for $c" >&2
  done
  return 1
}
