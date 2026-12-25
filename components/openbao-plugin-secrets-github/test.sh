#!/usr/bin/env bash
set -euo pipefail
bash hack/test_secrets_plugin.sh "${1:?image required}" openbao-plugin-secrets-github
