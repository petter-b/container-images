# syntax=docker/dockerfile:1.29@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
# Pre-baked GitHub Actions runner image for ARC pools and container jobs.
# Extends the official actions-runner base with locked mise tools (GitOps,
# security, lint, and Python/uv CLIs) so CI jobs start immediately with zero
# runtime downloads.

# renovate: datasource=docker depName=ghcr.io/actions/actions-runner
FROM ghcr.io/actions/actions-runner:2.339.1@sha256:c42d2486c3e48af611257202bf1616cceaa916d5b56d5a1c84a5a138d206e84f

LABEL org.opencontainers.image.source="https://github.com/petter-b/container-images"
LABEL org.opencontainers.image.description="Pre-baked GitHub Actions runner image with locked GitOps, security, and lint CLIs"
LABEL org.opencontainers.image.licenses="MIT"

# Tag suffix for ghcr.io/petter-b/container-images/ci-runner:v1-<CI_RUNNER_REF>.
ARG CI_RUNNER_REF=20261231-1

# renovate: datasource=github-releases depName=jdx/mise
ARG MISE_VERSION=v2026.12.18

SHELL ["/bin/bash", "-euo", "pipefail", "-c"]

USER 0

ENV MISE_DATA_DIR=/opt/ci-tools/mise \
    MISE_CONFIG_DIR=/opt/ci-tools/mise \
    MISE_GLOBAL_CONFIG_FILE=/opt/ci-tools/mise/config.toml \
    MISE_TRUSTED_CONFIG_PATHS=/opt/ci-tools/mise \
    MISE_CACHE_DIR=/tmp/mise-cache \
    UV_PYTHON_INSTALL_DIR=/opt/ci-tools/uv-python \
    PATH="/opt/ci-tools/mise/shims:/usr/local/bin:${PATH}"

# Bootstrap mise verified against the official release SHASUMS256.txt.
RUN mkdir -p /tmp/ci-install /opt/ci-tools/mise /opt/ci-tools/uv-python \
    && curl -fsSL -o "/tmp/ci-install/mise-${MISE_VERSION}-linux-x64.tar.gz" \
      "https://github.com/jdx/mise/releases/download/${MISE_VERSION}/mise-${MISE_VERSION}-linux-x64.tar.gz" \
    && curl -fsSL -o /tmp/ci-install/SHASUMS256.txt \
      "https://github.com/jdx/mise/releases/download/${MISE_VERSION}/SHASUMS256.txt" \
    && expected_sha="$(awk -v f="./mise-${MISE_VERSION}-linux-x64.tar.gz" '$2 == f || $2 == substr(f, 3) { print $1 }' /tmp/ci-install/SHASUMS256.txt)" \
    && test -n "${expected_sha}" \
    && printf '%s  %s\n' "${expected_sha}" "/tmp/ci-install/mise-${MISE_VERSION}-linux-x64.tar.gz" | sha256sum --check \
    && tar -xzf "/tmp/ci-install/mise-${MISE_VERSION}-linux-x64.tar.gz" -C /tmp/ci-install \
    && install -m 0755 /tmp/ci-install/mise/bin/mise /usr/local/bin/mise \
    && rm -rf /tmp/ci-install

# Pre-bake all locked mise.toml tools into the global mise config and install
# uv-managed Python 3.12. github_token (read-only GITHUB_TOKEN in CI) avoids
# GitHub API rate limits on public release downloads.
COPY mise.toml /opt/ci-tools/mise/config.toml
COPY mise.lock /opt/ci-tools/mise/mise.lock
COPY .mise /opt/ci-tools/mise/.mise
RUN --mount=type=secret,id=github_token,required=false \
    if [ -r /run/secrets/github_token ]; then \
      GITHUB_TOKEN="$(cat /run/secrets/github_token)"; \
      export GITHUB_TOKEN; \
    fi \
    && mise install --locked \
    && mise reshim \
    && uv python install 3.12 \
    && chown -R 1001:1001 /opt/ci-tools \
    && rm -rf /tmp/mise-cache

USER 1001:1001
