#!/usr/bin/env python3
"""Opt-in live acceptance against a dedicated OpenBao and provider account.

Credentials are read only from a private JSON file, never CLI arguments/logs.
The approved OCI plugin must already be declaratively registered on this server.
"""

import argparse
import json
import os
from pathlib import Path
import stat
import time
import urllib.parse
import uuid

from test_plugin_oci import api, package_version


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=["openbao-plugin-secrets-github"])
    args = parser.parse_args()
    path = os.environ.get("OPENBAO_PLUGIN_LIVE_CREDENTIALS_FILE")
    if not path:
        parser.error("set OPENBAO_PLUGIN_LIVE_CREDENTIALS_FILE to a private JSON file")
    source = Path(path)
    info = source.stat()
    if source.is_symlink() or not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        parser.error("credentials file must be a regular, owner-only file owned by this user")
    credentials = json.loads(source.read_text())
    base, token = credentials["bao_address"], credentials["bao_token"]
    url = urllib.parse.urlparse(base)
    if url.scheme != "https" and not (url.scheme == "http" and url.hostname in ("127.0.0.1", "::1")):
        parser.error("OpenBao must use HTTPS or numeric loopback HTTP")
    mount = "plugin-acceptance-" + uuid.uuid4().hex
    prefix = "/v1/" + mount
    plugin_name = credentials["plugin_name"]
    version = "v" + package_version(args.component)
    api(base, "/v1/sys/mounts/" + mount, token, {"type": plugin_name, "plugin_version": version}, expected=204)
    try:
        api(base, "/v1/sys/mounts/" + mount + "/tune", token, {"max_lease_ttl": "8s", "default_lease_ttl": "8s"}, expected=204)
        api(base, prefix + "/config", token, {
            "app_id": credentials["app_id"],
            "prv_key": Path(credentials["private_key_file"]).read_text(),
        }, expected=204)
        if api(base, prefix + "/config", token)["data"]["prv_key"] != "<configured>":
            raise RuntimeError("private key read is not redacted")
        api(base, prefix + "/permissionset/reader", token, {
            "installation_id": credentials["installation_id"],
            "repositories": [credentials["repository"].split("/", 1)[1]],
            "permissions": {"contents": "read"},
        }, expected=204)
        issue = prefix + "/token/reader"
        api(base, issue, token, {"permissions": {"contents": "write"}}, expected=400)

        issued = api(base, issue, token)
        if not issued.get("lease_id") or issued.get("renewable") or not 0 < issued.get("lease_duration", 0) <= 8:
            raise RuntimeError("incorrect live lease shape")
        permissions = issued["data"]["permissions"]
        if permissions.get("contents") != "read" or any(level not in ("read", "none") for level in permissions.values()):
            raise RuntimeError("provider returned broader GitHub permissions")
        secret = issued["data"]["token"]
        api("https://api.github.com", "/repos/" + credentials["repository"], secret)
        api("https://api.github.com", "/repos/" + credentials["denied_repository"], secret, expected=404)
        api(base, "/v1/sys/leases/revoke", token, {"lease_id": issued["lease_id"]}, expected=204)
        api("https://api.github.com", "/installation/repositories", secret, expected=401)
        expiry = api(base, issue, token)
        time.sleep(expiry["lease_duration"] + 10)
        api("https://api.github.com", "/installation/repositories", expiry["data"]["token"], expected=401)
        print(f"PASS live {args.component} ({os.uname().machine}): issuance, restrictions, upstream usability, explicit revoke, lease expiry")
    finally:
        # Unmount performs lease revocation. Never force-delete leases on failure.
        api(base, "/v1/sys/mounts/" + mount, token, method="DELETE", expected=204)


if __name__ == "__main__":
    main()
