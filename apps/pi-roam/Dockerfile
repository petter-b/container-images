# syntax=docker/dockerfile:1.29@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
# Container image for Pi Roam (@earendil-works/pi-roam).
# Multi-stage build on pinned node:26.15.1-trixie-slim:
#   - builder installs @earendil-works/pi-roam with a pinned ws security override
#     and downloads + checksum-verifies GitHub CLI (gh)
#   - runtime installs only ca-certificates + git (for plugins), removes unused
#     npm/yarn/corepack (eliminating bundled node-tar CVEs), and runs as 1000:1000.

# renovate: datasource=docker depName=node
FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS builder

# renovate: datasource=npm depName=@earendil-works/pi-roam
ARG PI_ROAM_VERSION=1.12.0
# Security patch override for ws pinned at 8.23.2 by @earendil-works/pi-roam@1.12.0
# (resolves CVE-2026-162250 and CVE-2026-162251).
# renovate: datasource=npm depName=ws
ARG WS_OVERRIDE_VERSION=8.23.4
# renovate: datasource=github-releases depName=cli/cli
ARG GH_CLI_VERSION=v2.108.0

SHELL ["/bin/bash", "-euo", "pipefail", "-c"]

WORKDIR /opt/pi-roam

# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/* \
    && GH_VER="${GH_CLI_VERSION#v}" \
    && mkdir -p /tmp/gh-install \
    && curl -fsSL -o "/tmp/gh-install/gh_${GH_VER}_linux_amd64.tar.gz" \
      "https://github.com/cli/cli/releases/download/v${GH_VER}/gh_${GH_VER}_linux_amd64.tar.gz" \
    && curl -fsSL -o /tmp/gh-install/checksums.txt \
      "https://github.com/cli/cli/releases/download/v${GH_VER}/gh_${GH_VER}_checksums.txt" \
    && expected_sha="$(awk -v f="gh_${GH_VER}_linux_amd64.tar.gz" '$2 == f { print $1 }' /tmp/gh-install/checksums.txt)" \
    && test -n "${expected_sha}" \
    && printf '%s  %s\n' "${expected_sha}" "/tmp/gh-install/gh_${GH_VER}_linux_amd64.tar.gz" | sha256sum --check \
    && tar -xzf "/tmp/gh-install/gh_${GH_VER}_linux_amd64.tar.gz" -C /tmp/gh-install \
    && install -m 0755 "/tmp/gh-install/gh_${GH_VER}_linux_amd64/bin/gh" /usr/local/bin/gh \
    && rm -rf /tmp/gh-install \
    && printf '{"private":true,"dependencies":{"@earendil-works/pi-roam":"%s"},"overrides":{"ws":"%s"}}\n' \
      "${PI_ROAM_VERSION}" "${WS_OVERRIDE_VERSION}" > package.json \
    && npm install --omit=dev --no-audit --no-fund \
    && npm cache clean --force

# renovate: datasource=docker depName=node
FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e

LABEL org.opencontainers.image.source="https://github.com/petter-b/container-images"
LABEL org.opencontainers.image.description="Pi Roam server container image (@earendil-works/pi-roam)"
LABEL org.opencontainers.image.licenses="MIT"

# renovate: datasource=npm depName=@earendil-works/pi-roam
ARG PI_ROAM_VERSION=1.12.0

SHELL ["/bin/bash", "-euo", "pipefail", "-c"]

# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates git \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf \
      /usr/local/lib/node_modules/npm \
      /usr/local/lib/node_modules/corepack \
      /usr/local/bin/npm \
      /usr/local/bin/npx \
      /usr/local/bin/corepack \
      /opt/yarn* \
      /usr/local/bin/yarn \
      /usr/local/bin/yarnpkg \
    && mkdir -p /data/pi \
    && chown 1000:1000 /data/pi

COPY --from=builder /usr/local/bin/gh /usr/local/bin/gh
COPY --from=builder /opt/pi-roam /opt/pi-roam
RUN ln -s /opt/pi-roam/node_modules/.bin/pi-roam /usr/local/bin/pi-roam

USER 1000:1000
WORKDIR /tmp

EXPOSE 8799

ENTRYPOINT ["pi-roam"]
CMD ["server", "--dir", "/data/pi", "--host", "0.0.0.0", "--port", "8799"]
