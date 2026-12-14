#!/usr/bin/env bash
# The scanner reads an archive and has no access to the Docker socket or credentials.
set -euo pipefail
repo=${1:?Supply a local image repository}
scanner=anchore/grype:v0.122.1@sha256:661583704a253c0448ed63998b5ea2cd9d5a76ee71eedc4aed439b8ce3e93a1c
db=${GRYPE_VOLUME:-$(docker volume create)}
tmp=$(mktemp -d)
trap '
    rm -f "$tmp/image.tar"
    rmdir "$tmp"
    if [[ -z ${GRYPE_VOLUME:-} ]]; then docker volume rm "$db" >/dev/null; fi
' EXIT
cache=(--volume "$db:/db" --env GRYPE_DB_CACHE_DIR=/db)
docker run --rm "${cache[@]}" "$scanner" db update
status=0
for target in development fpm web; do
    echo "Scanning $repo:$target"
    docker image save --output "$tmp/image.tar" "$repo:$target"
    docker run --rm --network none "${cache[@]}" --env GRYPE_DB_AUTO_UPDATE=false \
        --env GRYPE_CHECK_FOR_APP_UPDATE=false --volume "$tmp/image.tar:/image.tar:ro" \
        "$scanner" docker-archive:/image.tar --only-fixed --fail-on high || status=1
done
exit "$status"
