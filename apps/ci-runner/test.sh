#!/usr/bin/env bash
# Smoke test for apps/ci-runner. Verifies non-root runner UID/GID (1001:1001)
# and confirms every pre-baked CLI is on PATH and executable.
set -euo pipefail

IMAGE="${1:?usage: test.sh <image-ref>}"

echo "==> [1/2] Verifying non-root UID/GID (1001:1001)"
uid_gid="$(docker run --rm --entrypoint id "${IMAGE}" -u):$(docker run --rm --entrypoint id "${IMAGE}" -g)"
if [ "${uid_gid}" != "1001:1001" ]; then
  echo "ERROR: expected UID:GID 1001:1001, got ${uid_gid}" >&2
  exit 1
fi

echo "==> [2/2] Verifying all pre-baked CLIs on PATH"
docker run --rm \
  --user 1001:1001 \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  --entrypoint bash \
  "${IMAGE}" -euo pipefail -c '
    for cmd in \
      "mise --version" \
      "uv --version" \
      "python3 --version" \
      "gh --version" \
      "yq --version" \
      "kubeconform -v" \
      "kustomize version" \
      "flux --version" \
      "kubectl version --client" \
      "k3d version" \
      "kubescape version" \
      "ruff --version" \
      "shellcheck --version" \
      "shfmt --version" \
      "biome --version" \
      "yamllint --version" \
      "hadolint --version" \
      "gitleaks version" \
      "zizmor --version" \
      "actionlint --version" \
      "prek --version" \
      "rumdl --version" \
      "rg --version" \
      "basedpyright --version"; do
      echo "  checking: ${cmd}"
      eval "${cmd}" >/dev/null
    done
  '

echo "ci-runner smoke test PASSED."
