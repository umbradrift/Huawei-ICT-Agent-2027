#!/usr/bin/env bash
# Package, build (SWR-compatible Docker v2 manifest), and optionally push the AgentArts planner image.
# Usage:
#   bash scripts/build_agentarts_image.sh <swr-org> [tag] [arch] [--push]
# Example (cn-southwest-2 supports both arm64 and amd64):
#   bash scripts/build_agentarts_image.sh my-org v1.0.0 amd64 --push
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "Usage: $0 <swr-org> [tag=v1.0.0] [arch=amd64|arm64] [--push]" >&2
  exit 1
fi

SWR_ORG="$1"
TAG="${2:-v1.0.0}"
ARCH="${3:-amd64}"
PUSH="${4:-}"
REGION="${AGENTARTS_REGION:-cn-southwest-2}"
IMAGE="swr.${REGION}.myhuaweicloud.com/${SWR_ORG}/ict-agent-planner:${TAG}"

if [ "$ARCH" != "amd64" ] && [ "$ARCH" != "arm64" ]; then
  echo "Unsupported arch: $ARCH (expected amd64 or arm64)" >&2
  exit 1
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

ZIP_PATH="${TMP_DIR}/planner.zip"
BUILD_DIR="${TMP_DIR}/ctx"
mkdir -p "$BUILD_DIR"

echo "[1/3] Packaging allowlisted planner source archive..."
SHA="$(python3 scripts/package_planner.py "$ZIP_PATH")"
echo "      planner.zip SHA-256: ${SHA}"

python3 -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$ZIP_PATH" "$BUILD_DIR"

echo "[2/3] Building Docker image (${IMAGE}, linux/${ARCH}) with SWR-compatible media types..."
# Disable OCI image index media types for Huawei Cloud SWR Basic Edition compatibility.
export DOCKER_BUILDKIT=0
export BUILDKIT_USE_OCI_MEDIA_TYPES=0
docker build --platform "linux/${ARCH}" -t "$IMAGE" "$BUILD_DIR"

if [ "$PUSH" = "--push" ]; then
  echo "[3/3] Pushing image to Huawei Cloud SWR..."
  docker push "$IMAGE"
  echo "Done. Use image URL in AgentArts Runtime console: ${IMAGE}"
else
  echo "[3/3] Build complete (not pushed). Run 'docker login swr.${REGION}.myhuaweicloud.com' then:"
  echo "      docker push ${IMAGE}"
fi
