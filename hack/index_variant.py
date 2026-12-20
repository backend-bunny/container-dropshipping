#!/usr/bin/env python3
"""Give arm64 entries of an OCI image index the `v8` platform variant.

apko publishes arm64 images as `linux/arm64` without a variant. Container
runtimes that resolve an explicit `linux/arm64/v8` platform (OpenBao's OCI
plugin loader, for one) find no match in such an index. The image manifests
and layers are untouched; only the index changes.

  index_variant.py < index.json
      Prints, NUL-separated, the arguments that make `docker buildx imagetools
      create` rebuild the index with the variants added (one descriptor per
      manifest, plus the index annotations). buildx takes no index document.
"""

import json
import sys


def add_variants(index):
    """The index with `variant: v8` on every arm64 platform that has none."""
    for manifest in index["manifests"]:
        platform = manifest.get("platform", {})
        if platform.get("architecture") == "arm64" and not platform.get("variant"):
            platform["variant"] = "v8"
    return index


def create_args(index):
    """`imagetools create` arguments (before the tags) that reproduce the fixed index."""
    fixed = add_variants(index)
    args = []
    for key, value in sorted(fixed.get("annotations", {}).items()):
        args += ["--annotation", f"index:{key}={value}"]
    args += [json.dumps(m, separators=(",", ":")) for m in fixed["manifests"]]
    return args


if __name__ == "__main__":
    sys.stdout.write("".join(a + "\0" for a in create_args(json.load(sys.stdin))))
