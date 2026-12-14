# Runtime releases

The runtime has its own version. The supported targets are `development`,
`fpm` and `web` on Linux AMD64 and ARM64. Until the first release, build
from the [source instructions](README.md). A workflow or candidate tag alone
does not mean a release is available.

## Version and support policy

Use `vMAJOR.MINOR.PATCH`. A major change breaks the documented application
or installer contract. A minor change adds compatible features. Patch versions
cover compatible fixes, including security rebuilds. Maintain the newest
stable release. Review the changelog for PHP requirements, migration steps
and any changes in writable paths before upgrading.

Publish a new version for each rebuild. A pinned base digest fixes the base
image, but Debian and Alpine packages receive updates during a fresh build.
Use the signed release digest to select the exact tested content. There is
no rolling `latest` tag.

## Verify an image

Each version provides three repositories under `ghcr.io/opensuitemod/` named
`suitemod-php-runtime-development`, `suitemod-php-runtime-fpm` and
`suitemod-php-runtime-web`. Copy the version and the corresponding multi-platform
index digest from the release notes. With Cosign 3 and Docker Buildx installed,
set `VERSION` and `DIGEST` (including `sha256:`) and run the following for each
target you use.

```sh
target=fpm
image="ghcr.io/opensuitemod/suitemod-php-runtime-$target@${DIGEST:?}"
cosign verify \
  --certificate-identity "https://github.com/opensuitemod/suitemod-php-runtime/.github/workflows/release.yml@refs/tags/${VERSION:?}" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com "$image"
docker buildx imagetools inspect "$image" --format '{{ json .SBOM }}'
docker buildx imagetools inspect "$image" --format '{{ json .Provenance }}'
docker pull "$image"
```

The signature covers the index, including its platform manifests and the
attached software bills of materials (SBOMs) and provenance. Use the same
verified digest in the consuming Dockerfile. Pair PHP-FPM and Nginx from
the same version and keep previous digests for recovery.

## Maintainer checks

Public pull requests and pushes to main run the [native checks](.github/workflows/ci.yml).
A [weekly build](.github/workflows/security.yml) tests a fresh snapshot and
scans all three images. These checks are manual in a private checkout.
Dependabot checks Docker, Compose and Actions weekly. Also review the scanner
digests in `scripts/`, the Cosign version and any changes to PHP library
dependencies when updating the bases.

To rehearse on one machine, use a clean checkout, Bash, Git, jq, GNU coreutils
and Docker with Buildx and the containerd image store. Use a fresh local
repository name. Allow several GB for the scanner database and image archives.

```sh
repo="runtime-check-$(git rev-parse --short HEAD)-$$"
scripts/build-candidate.sh "$repo" snapshot
scripts/scan.sh "$repo"
```

Grype checks vulnerabilities with available fixes. A high or critical match
or scanner error fails the workflow. Review upstream advisories separately,
including issues without a fix. The weekly job scans the current source build.
When an advisory affects a released digest, assess that digest and issue a
patched version as needed.

## Rehearse on GitHub before tagging

Run [Rehearse ARM64 and keyless signing](.github/workflows/rehearse.yml)
manually from the reviewed `main` revision in the official repository.

```sh
gh workflow run rehearse.yml --ref main
```

The job requires a native ARM64 runner. It builds, tests and scans all three
images, checks the platform and attestations in a loopback registry, then
signs the web index with the same [Cosign check](scripts/sign.sh) as a release.
Sigstore records the digest and workflow identity in its public transparency
log, even when the source repository is private. The registry is temporary.
The job has no package write access and creates no Git tag or release.

Check the run summary for the digest and the `rehearse.yml@refs/heads/main`
identity. A release must still verify its own tag identity and combined index.

## Publish with owner approval

1. Review the changelog, third-party licenses, both native CI runs and
   application installation tests. Protect release tags and restrict package
   writes. Approve the exact revision and create its version tag.
2. In the public `opensuitemod/suitemod-php-runtime` repository, run
   [Publish reviewed runtime images](.github/workflows/release.yml) at that
   tag, confirming the identical version input. With GitHub CLI, use
   `gh workflow run release.yml --ref "$VERSION" -f version="$VERSION"`.
   Pushing a tag alone does not publish images.
3. Each runner builds once, tests and scans the images, then pushes temporary
   `build-*` tags. The final job verifies the staged digests, combines both
   architectures, signs each index with GitHub OIDC and checks the signature
   before assigning version tags. Only the final job can request an OIDC token.
4. Record all three digests from the job summary in the release notes. On
   first publication, check package visibility. Verify anonymous pulls and
   signatures for all three images before announcing the version.

Registry writes across repositories are separate operations. If publication
stops partway through, withhold the announcement, investigate and use a new
version if any final tag exists. The workflow refuses to replace an existing
version. Retain manifests and attestations referenced by supported releases
when cleaning up temporary tags.
