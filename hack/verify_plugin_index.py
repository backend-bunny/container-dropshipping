#!/usr/bin/env python3
"""Verify the actual registry index (stdin), never an arch-specific manifest."""

import json
import sys


def verify(index):
    if index.get("mediaType") not in (
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
    ):
        raise ValueError("expected a multi-architecture index, not a platform manifest")
    platforms = [
        (m.get("platform", {}).get("os"), m.get("platform", {}).get("architecture"),
         m.get("platform", {}).get("variant", ""))
        for m in index.get("manifests", [])
    ]
    if sorted(platforms) != sorted([("linux", "amd64", ""), ("linux", "arm64", "v8")]):
        raise ValueError(f"expected exactly linux/amd64 and linux/arm64/v8; got {platforms}")


if __name__ == "__main__":
    verify(json.load(sys.stdin))
    print("PASS published index: linux/amd64 + linux/arm64/v8")
