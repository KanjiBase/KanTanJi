#!/usr/bin/env bash
# Build the images locally.
#
#   scripts/build-images.sh                  both
#   scripts/build-images.sh backend          one
#   IMAGE_VERSION=0.0.2 scripts/build-images.sh
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/images.env.sh"
select_images "$@"

for name in "${IMAGES[@]}"; do
  case "$name" in
    # Root context: the image takes the shared data/ and kanjibase/ directories.
    backend) context="$REPO_ROOT" dockerfile="$REPO_ROOT/backend/Dockerfile" ;;
    frontend) context="$REPO_ROOT/frontend" dockerfile="$REPO_ROOT/frontend/Dockerfile" ;;
  esac
  echo "==> Building $(image_ref "$name")"
  docker build --platform "$IMAGE_PLATFORM" -t "$(image_ref "$name")" -f "$dockerfile" "$context"
done
