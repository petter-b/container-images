#!/usr/bin/env bash
# Smoke test for apps/voxd. Verifies non-root UID/GID 1000:1000, runtime
# binaries (voxd, ffmpeg, espeak-ng) under read-only rootfs, and bounded
# server startup readiness via GET /healthz returning HTTP 200.
set -euo pipefail

IMAGE="${1:?usage: test.sh <image-ref>}"
CONTAINER_ID=""
TMP_DIR=""

cleanup() {
  local exit_code=$?
  if [ -n "${CONTAINER_ID}" ]; then
    if [ "${exit_code}" -ne 0 ]; then
      echo "==> Container logs on failure:" >&2
      docker logs "${CONTAINER_ID}" >&2 || true
    fi
    docker rm -f "${CONTAINER_ID}" >/dev/null 2>&1 || true
  fi
  if [ -n "${TMP_DIR}" ]; then
    rm -rf "${TMP_DIR}"
  fi
}
trap cleanup EXIT

echo "==> [1/3] Verifying non-root UID/GID (1000:1000)"
uid_gid="$(docker run --rm --entrypoint id "${IMAGE}" -u):$(docker run --rm --entrypoint id "${IMAGE}" -g)"
if [ "${uid_gid}" != "1000:1000" ]; then
  echo "ERROR: expected UID:GID 1000:1000, got ${uid_gid}" >&2
  exit 1
fi

echo "==> [2/3] Verifying voxd, ffmpeg, and espeak-ng under read-only rootfs"
docker run --rm \
  --user 1000:1000 \
  --read-only \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  "${IMAGE}" --help >/dev/null

docker run --rm \
  --user 1000:1000 \
  --read-only \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  --entrypoint ffmpeg \
  "${IMAGE}" -version >/dev/null

docker run --rm \
  --user 1000:1000 \
  --read-only \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  --entrypoint espeak-ng \
  "${IMAGE}" -q --ipa -v en-us "hello" >/dev/null

echo "==> [3/3] Verifying voxd server /healthz readiness under read-only rootfs"
TMP_DIR="$(mktemp -d)"
cat >"${TMP_DIR}/config.toml" <<'EOF'
[server]
bind = "0.0.0.0:8000"
EOF
chmod 0644 "${TMP_DIR}/config.toml"

CONTAINER_ID="$(
  docker run -d \
    --user 1000:1000 \
    --read-only \
    --cap-drop=ALL \
    --security-opt=no-new-privileges:true \
    --tmpfs /tmp:rw,noexec,nosuid,size=64m \
    --env TMPDIR=/tmp \
    -v "${TMP_DIR}/config.toml:/etc/voxd/config.toml:ro" \
    -p 127.0.0.1::8000 \
    "${IMAGE}"
)"

host_port="$(docker port "${CONTAINER_ID}" 8000/tcp | head -n 1 | awk -F: '{print $NF}')"
if [ -z "${host_port}" ]; then
  echo "ERROR: failed to resolve mapped host port for 8000/tcp" >&2
  exit 1
fi

ready=false
http_status=""
for _ in $(seq 1 30); do
  running="$(docker inspect -f '{{.State.Running}}' "${CONTAINER_ID}" 2>/dev/null || echo false)"
  if [ "${running}" != "true" ]; then
    echo "ERROR: voxd container exited before becoming ready" >&2
    exit 1
  fi
  http_status="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 2 "http://127.0.0.1:${host_port}/healthz" || true)"
  if [ "${http_status}" = "200" ]; then
    ready=true
    break
  fi
  sleep 1
done

if [ "${ready}" != "true" ]; then
  echo "ERROR: voxd /healthz did not return HTTP 200 on port ${host_port} within 30s (last status: ${http_status:-none})" >&2
  exit 1
fi

readyz_status="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 2 "http://127.0.0.1:${host_port}/readyz" || true)"
if [ "${readyz_status}" != "503" ]; then
  echo "ERROR: expected GET /readyz -> HTTP 503 with zero configured models, got ${readyz_status:-none}" >&2
  exit 1
fi

echo "voxd smoke test PASSED (GET /healthz -> HTTP ${http_status}, GET /readyz -> HTTP ${readyz_status} on 127.0.0.1:${host_port})."
