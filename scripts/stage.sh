#!/usr/bin/env bash
# Upload native candidates under run-specific names. Pass only immutable references onward.
set -euo pipefail
local_repo=${1:?Local repository}
prefix=${2:?Registry and image prefix}
arch=${3:?Native architecture}
run=${4:?Unique run identifier}
out=${5:?Digest directory}
mkdir -p "$out"

for target in development fpm web; do
    image="$local_repo:$target"
    remote="$prefix-$target"
    candidate="$remote:build-$run-$arch"
    digest=$(docker image inspect --format '{{.Descriptor.Digest}}' "$image")
    [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
    docker tag "$image" "$candidate"
    docker push "$candidate"
    index="$out/$target-$arch.json"
    docker buildx imagetools inspect --raw "$candidate" > "$index"
    echo "${digest#sha256:}  $index" | sha256sum -c -
    # Require one native manifest and its corresponding SBOM and build provenance.
    attest=$(jq -er --arg arch "$arch" '
        [.manifests[] | select(.platform.os == "linux" and .platform.architecture == $arch)] as $native |
        select(($native | length) == 1 and (.manifests | length) == 2) |
        .manifests[] | select(.annotations["vnd.docker.reference.digest"] == $native[0].digest) | .digest
    ' "$index")
    docker buildx imagetools inspect --raw "$remote@$attest" | jq -e '
        [.layers[].annotations["in-toto.io/predicate-type"]] |
        any(. == "https://spdx.dev/Document") and any(startswith("https://slsa.dev/provenance/"))
    ' >/dev/null
done
