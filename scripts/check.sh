#!/usr/bin/env bash
# Fail-closed repository verification entrypoint for humans, AI agents, and CI.
# Every tool is required; missing tools fail closed instead of skipping.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}"

run_tool() {
  if command -v mise >/dev/null 2>&1; then
    mise exec -- "$@"
  else
    "$@"
  fi
}

require_tool() {
  local tool="$1"
  if command -v mise >/dev/null 2>&1; then
    if ! mise which "${tool}" >/dev/null 2>&1; then
      printf 'ERROR: required tool "%s" not found. Run: mise install && uv sync --locked\n' "${tool}" >&2
      exit 1
    fi
  elif ! command -v "${tool}" >/dev/null 2>&1; then
    printf 'ERROR: required tool "%s" not found. Run: mise install && uv sync --locked\n' "${tool}" >&2
    exit 1
  fi
}

for tool in uv ruff basedpyright hadolint shellcheck shfmt yamllint biome rumdl actionlint zizmor gitleaks crane; do
  require_tool "${tool}"
done

echo "==> [1/12] Repository invariants"
run_tool uv run --locked python scripts/repo_invariants.py

echo "==> [2/12] Python unit tests (pytest)"
run_tool uv run --locked pytest

echo "==> [3/12] Python lint (ruff check)"
run_tool ruff check scripts tests

echo "==> [4/12] Python format (ruff format --check)"
run_tool ruff format --check scripts tests

echo "==> [5/12] Python strict type check (basedpyright)"
run_tool basedpyright

echo "==> [6/12] Dockerfile lint (hadolint)"
dockerfiles=()
while IFS= read -r df; do
  dockerfiles+=("${df}")
done < <(find apps -type f -name 'Dockerfile' | sort)
if [ "${#dockerfiles[@]}" -eq 0 ]; then
  echo "ERROR: no Dockerfiles found under apps/" >&2
  exit 1
fi
for df in "${dockerfiles[@]}"; do
  run_tool hadolint "${df}"
done

echo "==> [7/12] Shell lint (shellcheck)"
shell_scripts=()
while IFS= read -r sh_file; do
  shell_scripts+=("${sh_file}")
done < <(find scripts apps -type f -name '*.sh' | sort)
if [ "${#shell_scripts[@]}" -gt 0 ]; then
  run_tool shellcheck -x "${shell_scripts[@]}"
fi

echo "==> [8/12] Shell format (shfmt)"
if [ "${#shell_scripts[@]}" -gt 0 ]; then
  run_tool shfmt -d -i 2 -ci "${shell_scripts[@]}"
fi

echo "==> [9/12] YAML lint (yamllint)"
run_tool yamllint -c .yamllint.yaml .

echo "==> [10/12] JSON lint & format (biome)"
run_tool biome check .

echo "==> [11/12] Markdown lint (rumdl)"
run_tool rumdl check .

echo "==> [12/12] GitHub Actions & secrets security (actionlint, zizmor, gitleaks)"
run_tool actionlint
run_tool zizmor --persona auditor .github/workflows
run_tool gitleaks dir --config .gitleaks.toml --no-banner .
run_tool gitleaks git --config .gitleaks.toml --no-banner .

echo "ALL CHECKS PASSED."
