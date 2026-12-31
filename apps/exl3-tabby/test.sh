#!/usr/bin/env bash
# Smoke test for apps/exl3-tabby (CPU-only runner verification).
# Verifies non-root UID/GID 1000:1000, cuobjdump availability, TabbyAPI entrypoint
# files, and Python imports of torch + compiled exllamav3_ext.
set -euo pipefail

IMAGE="${1:?usage: test.sh <image-ref>}"

echo "==> [1/2] Verifying non-root UID/GID (1000:1000)"
uid_gid="$(docker run --rm --entrypoint id "${IMAGE}" -u):$(docker run --rm --entrypoint id "${IMAGE}" -g)"
if [ "${uid_gid}" != "1000:1000" ]; then
  echo "ERROR: expected UID:GID 1000:1000, got ${uid_gid}" >&2
  exit 1
fi

echo "==> [2/2] Verifying Python, torch, exllamav3, cuobjdump, and TabbyAPI files"
docker run --rm \
  --user 1000:1000 \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  --env HOME=/tmp \
  --entrypoint bash \
  "${IMAGE}" -euo pipefail -c '
    cuobjdump --version >/dev/null
    test -f /app/main.py
    test -f /app/.tabby-source-commit
    python3 -c "import torch, exllamav3, exllamav3_ext; print(torch.__version__)"
  '

echo "exl3-tabby smoke test PASSED."
