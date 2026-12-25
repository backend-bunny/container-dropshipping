#!/usr/bin/env python3
"""Opt-in live acceptance against a dedicated OpenBao and provider account.

Credentials are read only from a private JSON file, never CLI arguments/logs.
The approved OCI plugin must already be declaratively registered on this server.
"""

import argparse
import base64
from datetime import datetime, timezone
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
    parser.add_argument("component", choices=["openbao-plugin-secrets-github", "vault-plugin-secrets-dockerhub"])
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
    github = args.component.endswith("github")
    mount = "plugin-acceptance-" + uuid.uuid4().hex
    prefix = "/v1/" + mount
    plugin_name = credentials["plugin_name"]
    version = "v" + package_version(args.component)
    api(base, "/v1/sys/mounts/" + mount, token, {"type": plugin_name, "plugin_version": version}, expected=204)
    try:
        api(base, "/v1/sys/mounts/" + mount + "/tune", token, {"max_lease_ttl": "8s", "default_lease_ttl": "8s"}, expected=204)
        if github:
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
            issue, payload = prefix + "/token/reader", None
            api(base, issue, token, {"permissions": {"contents": "write"}}, expected=400)
        else:
            username = credentials["username"]
            config = {"password": credentials["bootstrap_pat"], "scopes": ["read"], "ttl": 30, "max_ttl": 30}
            api(base, prefix + "/config/" + username, token, config, expected=204)
            if "password" in api(base, prefix + "/config/" + username, token)["data"]:
                raise RuntimeError("bootstrap credential read is not redacted")
            issue, payload = prefix + "/token/" + username + "/read", {"label": mount}
            api(base, prefix + "/token/" + username + "/admin", token, payload, expected=500)

        def usability(secret, allowed=True):
            if github:
                repository = credentials["repository"] if allowed else credentials["denied_repository"]
                api("https://api.github.com", "/repos/" + repository, secret, expected=200 if allowed else 404)
                return
            parameters = urllib.parse.urlencode({
                "service": "registry.docker.io",
                "scope": "repository:" + credentials["registry_repository"] + ":pull,push,delete",
            })
            basic = base64.b64encode((credentials["username"] + ":" + secret).encode()).decode()
            # Registry challenges require Basic username/PAT, not a Hub API bearer.
            import urllib.request
            import urllib.error
            request = urllib.request.Request("https://auth.docker.io/token?" + parameters,
                                             headers={"Authorization": "Basic " + basic})
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    registry = json.load(response)["token"]
            except urllib.error.HTTPError as error:
                if not allowed and error.code in (401, 403):
                    return
                raise RuntimeError(f"registry authentication failed: HTTP {error.code}") from None
            if not allowed:
                raise RuntimeError("revoked/expired PAT still authenticates to registry")
            claims = json.loads(base64.urlsafe_b64decode(registry.split(".")[1] + "==="))
            actions = {a for access in claims.get("access", []) for a in access.get("actions", [])}
            if actions != {"pull"}:
                raise RuntimeError("registry credential does not have exactly pull permission")
            api("https://registry-1.docker.io",
                "/v2/" + credentials["registry_repository"] + "/manifests/" + credentials["manifest_digest"],
                registry, method="HEAD")

        issued = api(base, issue, token, payload)
        if not issued.get("lease_id") or issued.get("renewable") or not 0 < issued.get("lease_duration", 0) <= 8:
            raise RuntimeError("incorrect live lease shape")
        if github:
            permissions = issued["data"]["permissions"]
            if permissions.get("contents") != "read" or any(level not in ("read", "none") for level in permissions.values()):
                raise RuntimeError("provider returned broader GitHub permissions")
        elif issued["data"]["scope"] != "read":
            raise RuntimeError("incorrect Docker Hub response scope")
        usability(issued["data"]["token"])
        if github:
            usability(issued["data"]["token"], False)
        api(base, "/v1/sys/leases/revoke", token, {"lease_id": issued["lease_id"]}, expected=204)
        if github:
            api("https://api.github.com", "/installation/repositories", issued["data"]["token"], expected=401)
        else:
            usability(issued["data"]["token"], False)
        expiry = api(base, issue, token, payload)
        time.sleep(expiry["lease_duration"] + 10)
        if github:
            api("https://api.github.com", "/installation/repositories", expiry["data"]["token"], expected=401)
        else:
            usability(expiry["data"]["token"], False)
            # Exercise provider expiry independently of successful OpenBao revocation.
            independent = api(base, issue, token, payload)
            api(base, prefix + "/config/" + credentials["username"], token, method="DELETE", expected=204)
            try:
                api(base, "/v1/sys/leases/revoke", token, {"lease_id": independent["lease_id"]}, expected=500)
                expires_at = datetime.fromisoformat(independent["data"]["expires_at"].replace("Z", "+00:00"))
                remaining = (expires_at - datetime.now(timezone.utc)).total_seconds()
                if not 0 < remaining <= 30:
                    raise RuntimeError("unexpected native PAT expiry bound")
                time.sleep(remaining + 3)
                usability(independent["data"]["token"], False)
            finally:
                api(base, prefix + "/config/" + credentials["username"], token, config, expected=204)
            api(base, "/v1/sys/leases/revoke", token, {"lease_id": independent["lease_id"]}, expected=204)
        print(f"PASS live {args.component} ({os.uname().machine}): issuance, restrictions, upstream usability, explicit revoke, lease expiry")
        if not github:
            print("PASS native PAT expiry while OpenBao revocation fails")
    finally:
        # Unmount performs lease revocation. Never force-delete leases on failure.
        api(base, "/v1/sys/mounts/" + mount, token, method="DELETE", expected=204)


if __name__ == "__main__":
    main()
