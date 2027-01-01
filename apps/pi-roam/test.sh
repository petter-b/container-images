#!/usr/bin/env bash
# Smoke test for apps/pi-roam. Mirrors the hardened read-only rootfs runtime
# contract used in Kubernetes (non-root UID/GID 1000:1000, read-only rootfs,
# writable /data/pi and /tmp) and verifies bounded server startup readiness.
set -euo pipefail

IMAGE="${1:?usage: test.sh <image-ref>}"
CONTAINER_ID=""

cleanup() {
  local exit_code=$?
  if [ -n "${CONTAINER_ID}" ]; then
    if [ "${exit_code}" -ne 0 ]; then
      echo "==> Container logs on failure:" >&2
      docker logs "${CONTAINER_ID}" >&2 || true
    fi
    docker rm -f "${CONTAINER_ID}" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

echo "==> [1/3] Verifying non-root UID/GID"
uid_gid="$(docker run --rm --entrypoint id "${IMAGE}" -u):$(docker run --rm --entrypoint id "${IMAGE}" -g)"
if [ "${uid_gid}" != "1000:1000" ]; then
  echo "ERROR: expected UID:GID 1000:1000, got ${uid_gid}" >&2
  exit 1
fi

echo "==> [2/3] Verifying pi-roam, npm, and gh CLIs under read-only rootfs"
docker run --rm \
  --user 1000:1000 \
  --read-only \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --env HOME=/tmp \
  --env TMPDIR=/tmp \
  "${IMAGE}" --help >/dev/null

docker run --rm \
  --user 1000:1000 \
  --read-only \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --env HOME=/tmp \
  --env TMPDIR=/tmp \
  --entrypoint npm \
  "${IMAGE}" --version

docker run --rm \
  --user 1000:1000 \
  --read-only \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --env HOME=/tmp \
  --env TMPDIR=/tmp \
  --entrypoint gh \
  "${IMAGE}" --version

echo "==> [3/3] Verifying default Pi Roam server readiness under read-only rootfs"
# Mount writable /data (not /data/pi directly) with separate HOME so /data/pi is
# a subdirectory owned by Pi Roam rather than a mountpoint root or HOME itself.
CONTAINER_ID="$(
  docker run -d \
    --user 1000:1000 \
    --read-only \
    --cap-drop=ALL \
    --security-opt=no-new-privileges:true \
    --tmpfs /data:rw,uid=1000,gid=1000,mode=0700,size=64m \
    --tmpfs /tmp:rw,noexec,nosuid,size=64m \
    --env HOME=/tmp \
    --env TMPDIR=/tmp \
    -p 127.0.0.1::8799 \
    "${IMAGE}"
)"

host_port="$(docker port "${CONTAINER_ID}" 8799/tcp | head -n 1 | awk -F: '{print $NF}')"
if [ -z "${host_port}" ]; then
  echo "ERROR: failed to resolve mapped host port for 8799/tcp" >&2
  exit 1
fi

ready=false
http_status=""
for _ in $(seq 1 30); do
  running="$(docker inspect -f '{{.State.Running}}' "${CONTAINER_ID}" 2>/dev/null || echo false)"
  if [ "${running}" != "true" ]; then
    echo "ERROR: pi-roam container exited before becoming ready" >&2
    exit 1
  fi
  http_status="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 2 "http://127.0.0.1:${host_port}/" || true)"
  # Unauthenticated GET / on a fresh Pi Roam server returns 403 (owner sign-in required).
  # Accept 200/302/401/403 and reject 404 or any 5xx error.
  if [[ "${http_status}" =~ ^(200|302|401|403)$ ]]; then
    ready=true
    break
  fi
  sleep 1
done

if [ "${ready}" != "true" ]; then
  echo "ERROR: pi-roam server did not return expected HTTP status (200/302/401/403) on port ${host_port} within 30s (last status: ${http_status:-none})" >&2
  exit 1
fi

echo "pi-roam smoke test PASSED (server ready on 127.0.0.1:${host_port}, HTTP ${http_status})."
