#!/usr/bin/env bash
# Smoke test for apps/pi-roam. Mirrors the hardened read-only rootfs runtime
# contract used in Kubernetes (non-root UID 1000, read-only rootfs, /tmp tmpfs).
set -euo pipefail

IMAGE="${1:?usage: test.sh <image-ref>}"

echo "==> Verifying non-root UID/GID"
uid_gid="$(docker run --rm --entrypoint id "${IMAGE}" -u):$(docker run --rm --entrypoint id "${IMAGE}" -g)"
if [ "${uid_gid}" != "1000:1000" ]; then
  echo "ERROR: expected UID:GID 1000:1000, got ${uid_gid}" >&2
  exit 1
fi

echo "==> Verifying pi-roam CLI under read-only rootfs"
docker run --rm \
  --read-only \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --env HOME=/tmp \
  --env TMPDIR=/tmp \
  "${IMAGE}" --help >/dev/null

echo "pi-roam smoke test PASSED."
