# Shared by build-images.sh and push-images.sh; sourced, not run.
#
#   IMAGE_VERSION   tag of both images (default below)
#   IMAGE_REGISTRY  registry and owner (default ghcr.io/aiosa)
#   IMAGE_PLATFORM  target platform (default linux/amd64)

IMAGE_VERSION="${IMAGE_VERSION:-0.0.3}"
IMAGE_REGISTRY="${IMAGE_REGISTRY:-ghcr.io/aiosa}"
IMAGE_PLATFORM="${IMAGE_PLATFORM:-linux/amd64}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

image_ref() {
  echo "${IMAGE_REGISTRY}/kantanji-$1:${IMAGE_VERSION}"
}

# No arguments means both images; anything else must name one.
select_images() {
  if [ "$#" -eq 0 ]; then
    set -- backend frontend
  fi
  for name in "$@"; do
    case "$name" in
      backend | frontend) ;;
      *)
        echo "Unknown image '$name'. Use: backend, frontend" >&2
        exit 2
        ;;
    esac
  done
  IMAGES=("$@")
}
