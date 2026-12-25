#!/usr/bin/env python3
"""Download/register/execute an OCI plugin in OpenBao on the native host.

Mock acceptance tests, not proof of live-provider usability. Requires a
digest-pinned registry image accessible to OpenBao (no Docker extraction).
"""

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request


def api(base, path, token, data=None, method=None, expected=200):
    request = urllib.request.Request(
        base + path,
        data=None if data is None else json.dumps(data).encode(),
        headers={"X-Vault-Token": token, "Authorization": "Bearer " + token,
                 "Content-Type": "application/json"},
        method=method or ("GET" if data is None else "POST"),
    )
    try:
        with urllib.request.urlopen(request, timeout=35) as response:
            status, body = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, body = error.code, error.read()
    if status != expected:
        # Provider/API responses can contain secrets: never include them in errors.
        raise RuntimeError(f"{path}: expected HTTP {expected}, got {status}")
    return json.loads(body) if body else {}


def wait_ready(check, process):
    for _ in range(200):
        if process.poll() is not None:
            raise RuntimeError("test service exited; private logs retained only until cleanup")
        try:
            if check():
                return
        except (OSError, RuntimeError):
            pass
        time.sleep(0.1)
    raise RuntimeError("test service readiness timed out")


def package_version(component):
    """The component's version, so Renovate bumps don't stale the tests."""
    recipe = Path(__file__).parent.parent / "components" / component / "melange.yaml"
    return re.search(r'^  version: "([^"]+)"', recipe.read_text(), re.MULTILINE).group(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=["openbao-plugin-secrets-github", "vault-plugin-secrets-dockerhub"])
    parser.add_argument("image", help="registry reference pinned by multi-arch index digest")
    args = parser.parse_args()
    if "@sha256:" not in args.image:
        parser.error("image must be digest-pinned")
    version = package_version(args.component)
    github = args.component.endswith("github")
    with tempfile.TemporaryDirectory(prefix="bao-oci-") as tmp:
        root = Path(tmp)
        subprocess.run(["go", "build", "-o", str(root / "fixture"), "hack/plugin_fixture.go"], check=True)
        processes = []
        try:
            with (root / "fixture.log").open("wb") as fixture_log, (root / "bao.log").open("wb") as bao_log:
                fixture = subprocess.Popen([str(root / "fixture"), str(root / "ready.json")], stdout=fixture_log, stderr=fixture_log)
                processes.append(fixture)
                wait_ready(lambda: (root / "ready.json").exists(), fixture)
                ready = json.loads((root / "ready.json").read_text())
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", 0))
                    port = sock.getsockname()[1]
                plugins = root / "plugins"
                plugins.mkdir()
                config = f"""
plugin_directory = {json.dumps(str(plugins))}
plugin_auto_download = true
plugin_auto_register = true
plugin_download_behavior = "fail"
plugin "secret" {json.dumps(args.component)} {{
  image = {json.dumps(args.image)}
  version = {json.dumps("v" + version)}
  binary_name = {json.dumps(args.component)}
  env = {json.dumps([
      "OPENBAO_GITHUB_ALLOW_INSECURE_HTTP=true",
      "OPENBAO_DOCKERHUB_ALLOW_INSECURE_HTTP=true",
      "OPENBAO_DOCKERHUB_TEST_URL=" + ready["url"],
  ])}
}}
"""
                # The root token is synthetic, random, and never printed.
                token = secrets.token_hex(32)
                config_path = root / "bao.hcl"
                config_path.write_text(config)
                env = dict(os.environ, BAO_DEV_ROOT_TOKEN_ID=token)
                bao = subprocess.Popen(["bao", "server", "-dev", "-dev-listen-address=127.0.0.1:" + str(port),
                                        "-config=" + str(config_path)], env=env, stdout=bao_log, stderr=bao_log)
                processes.append(bao)
                base = f"http://127.0.0.1:{port}"
                wait_ready(lambda: api(base, "/v1/sys/health", token), bao)
                wait_ready(lambda: any(
                    p.get("name") == args.component and p.get("version") == "v" + version
                    for p in api(base, "/v1/sys/plugins/catalog?detailed=true", token)
                    .get("data", {}).get("detailed", [])
                ), bao)
                if not any(p.is_file() and os.access(p, os.X_OK) for p in plugins.rglob("*")):
                    raise RuntimeError("OpenBao did not extract an executable")
                api(base, "/v1/sys/mounts/fixture", token,
                    {"type": args.component, "plugin_version": "v" + version}, expected=204)
                if github:
                    api(base, "/v1/fixture/config", token,
                        {"app_id": 1, "prv_key": ready["key"], "base_url": ready["url"]}, expected=204)
                    config_read = api(base, "/v1/fixture/config", token)["data"]
                    if config_read.get("prv_key") != "<configured>":
                        raise RuntimeError("private key read is not redacted")
                    api(base, "/v1/fixture/permissionset/reader", token,
                        {"installation_id": 1, "repositories": ["fixture"], "permissions": {"contents": "read"}}, expected=204)
                    issue = "/v1/fixture/token/reader"
                    api(base, issue, token, {"permissions": {"contents": "write"}}, expected=400)
                else:
                    api(base, "/v1/fixture/config/dedicated", token,
                        {"password": "synthetic-bootstrap", "scopes": ["read"], "ttl": 8, "max_ttl": 8}, expected=204)
                    config_read = api(base, "/v1/fixture/config/dedicated", token)["data"]
                    if "password" in config_read:
                        raise RuntimeError("bootstrap credential read is not redacted")
                    api(base, "/v1/fixture/token/dedicated/admin", token, {"label": "fixture"}, expected=500)
                    issue = "/v1/fixture/token/dedicated/read"
                payload = None if github else {"label": "fixture"}
                api(base, "/v1/sys/policies/acl/fixture-client", token, {
                    "policy": 'path "' + issue.removeprefix("/v1/") + '" { capabilities = ["create", "read", "update"] }'
                }, expected=204)
                caller = api(base, "/v1/auth/token/create", token, {
                    "policies": ["fixture-client"], "no_default_policy": True, "ttl": "60s"
                })["auth"]["client_token"]
                api(base, "/v1/fixture/config" + ("" if github else "/dedicated"),
                    caller, {}, expected=403)
                api(base, "/v1/fixture/token" + ("" if github else "/dedicated/admin"),
                    caller, {}, expected=403)
                issued = api(base, issue, caller, payload)
                if not issued.get("lease_id") or issued.get("renewable") or not 0 < issued.get("lease_duration", 0) <= 8:
                    raise RuntimeError("incorrect non-renewable lease response")
                api(ready["url"], "/usable", issued["data"]["token"])
                # Explicit revoke must delete upstream, not only the local lease.
                api(base, "/v1/sys/leases/revoke", token, {"lease_id": issued["lease_id"]}, expected=204)
                api(ready["url"], "/usable", issued["data"]["token"], expected=401)
                expiry = api(base, issue, caller, payload)
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    state = api(ready["url"], "/control", "")
                    if state["revoked"] >= 2:
                        break
                    time.sleep(0.5)
                else:
                    raise RuntimeError("lease expiry did not revoke upstream within 30 seconds")
                api(ready["url"], "/usable", expiry["data"]["token"], expected=401)
                api(ready["url"], "/control?fail=true", "")
                api(base, issue, caller, payload, expected=500)
                print(f"PASS OpenBao OCI download/extraction/registration/execution ({os.uname().machine}): {args.component}")
                print("PASS mock issuance, stored scope restrictions, redaction, usability, explicit revoke, lease expiry, provider failure")
        finally:
            for process in reversed(processes):
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    main()
