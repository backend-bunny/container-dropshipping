#!/usr/bin/env bash
set -euo pipefail
bash hack/test_secrets_plugin.sh "${1:?image required}" vault-plugin-secrets-dockerhub
