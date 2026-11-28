#!/bin/bash
set -euo pipefail

USE_CN="${USE_CN:-false}"
GITHUB_PROXY_PREFIX="${GITHUB_PROXY_PREFIX:-https://proxy.example/}"
REPO_URL="https://github.com/example/repo"

if [[ "$USE_CN" == "true" ]]; then
    REPO_URL="${GITHUB_PROXY_PREFIX}${REPO_URL}"
fi

if [[ -n "${LOCAL_PATH:-}" ]]; then
    exit 0
fi

remote_head="$(git ls-remote "$REPO_URL" HEAD)"
