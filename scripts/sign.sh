#!/usr/bin/env bash
# Verify the exact index and the identity of the workflow that requested the certificate.
set -euo pipefail
image=${1:?Supply an image reference pinned by digest}
[[ "$image" =~ @sha256:[0-9a-f]{64}$ ]] || { echo "A SHA256 digest is required" >&2; exit 1; }
identity="https://github.com/${GITHUB_WORKFLOW_REF:?}"
cosign sign --yes "$image"
cosign verify --certificate-identity "$identity" \
    --certificate-oidc-issuer https://token.actions.githubusercontent.com "$image" >/dev/null
