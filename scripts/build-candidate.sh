#!/usr/bin/env bash
# Build once on a native runner. Keep the verified images for scanning and promotion.
set -euo pipefail
repo=${1:?Supply a fresh local image repository}
version=${2:?Supply a version or snapshot}
revision=$(git rev-parse HEAD)
scanner=docker/buildkit-syft-scanner:stable-1@sha256:a190379321cf51fba8c284a1834555b55e7bf58d577d574db23370461defc430

for target in development fpm web; do
    docker buildx build --load --target "$target" --tag "$repo:$target" \
        --label "org.opencontainers.image.revision=$revision" \
        --label "org.opencontainers.image.version=$version" \
        --provenance=mode=max --attest "type=sbom,generator=$scanner" .
    # A classic Docker image store silently discards attestations.
    docker image inspect --format '{{json .Descriptor}}' "$repo:$target" |
        jq -e '.mediaType == "application/vnd.oci.image.index.v1+json"' >/dev/null
done

python3 -B tests/verify.py --images "$repo"
