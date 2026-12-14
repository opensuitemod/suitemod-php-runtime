#!/usr/bin/env bash
# Version tags only point to verified, signed indexes assembled from the two native runs.
set -euo pipefail
prefix=${1:?Registry and image prefix}
version=${2:?Version tag}
dir=${3:?Native index directory}
targets=(development fpm web)

check_absent() {
    local result
    if result=$(docker buildx imagetools inspect --raw "$1" 2>&1); then
        echo "Refusing to replace $1" >&2
        exit 1
    fi
    if [[ "$result" != *": not found" ]]; then
        echo "$result" >&2
        exit 1
    fi
}

for target in "${targets[@]}"; do
    check_absent "$prefix-$target:$version"
done

for target in "${targets[@]}"; do
    remote="$prefix-$target"
    refs=()
    for arch in amd64 arm64; do
        index="$dir/$target-$arch.json"
        jq -e --arg arch "$arch" 'any(.manifests[]; .platform.architecture == $arch)' "$index" >/dev/null
        refs+=("$remote@sha256:$(sha256sum "$index" | cut -d' ' -f1)")
    done

    merged="$remote:build-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
    docker buildx imagetools create --tag "$merged" "${refs[@]}"
    docker buildx imagetools inspect --raw "$merged" > "$dir/$target.json"
    jq -es '([.[0,1].manifests[].digest] | sort) == ([.[2].manifests[].digest] | sort)' \
        "$dir/$target-amd64.json" "$dir/$target-arm64.json" "$dir/$target.json" >/dev/null
    digest="sha256:$(sha256sum "$dir/$target.json" | cut -d' ' -f1)"
    scripts/sign.sh "$remote@$digest"
done

for target in "${targets[@]}"; do
    remote="$prefix-$target"
    digest=$(sha256sum "$dir/$target.json" | cut -d' ' -f1)
    check_absent "$remote:$version"
    docker buildx imagetools create --tag "$remote:$version" "$remote@sha256:$digest"
    actual=$(docker buildx imagetools inspect --raw "$remote:$version" | sha256sum | cut -d' ' -f1)
    [[ "$digest" == "$actual" ]]
    echo "- $remote@sha256:$digest" | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"
done
