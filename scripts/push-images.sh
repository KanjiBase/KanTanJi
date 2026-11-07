#!/usr/bin/env bash
# Push images built by build-images.sh. Log in first, with a token that has the
# write:packages scope:
#
#   echo "$GITHUB_TOKEN" | docker login ghcr.io -u aiosa --password-stdin
#
#   scripts/push-images.sh                   both
#   scripts/push-images.sh frontend          one
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/images.env.sh"
select_images "$@"

# Check them all first, so a missing build does not leave a half-done release.
for name in "${IMAGES[@]}"; do
  if ! docker image inspect "$(image_ref "$name")" >/dev/null 2>&1; then
    echo "$(image_ref "$name") is not built. Run scripts/build-images.sh first." >&2
    exit 1
  fi
done

for name in "${IMAGES[@]}"; do
  echo "==> Pushing $(image_ref "$name")"
  docker push "$(image_ref "$name")"
done
