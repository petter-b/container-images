# syntax=docker/dockerfile:1.29@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
# Container image for voxd (https://github.com/petter-b/voxd):
# Low-latency, model-swappable Rust speech server (OpenAI Audio REST + Realtime WS).

ARG VOXD_REF=faf25198c959a673a6bb390031d5c303ccaebeb7

# renovate: datasource=docker depName=rust
FROM rust:1.100.0-slim-trixie@sha256:24516ae4487ab804e3db145c93f7240e58e225587ab9b7c62ea31a218727bf67 AS builder

ARG VOXD_REF

SHELL ["/bin/bash", "-euo", "pipefail", "-c"]

# Debian trixie packages are intentionally unpinned to pick up security updates
# on rebuild (base image digest is pinned above). libssl-dev + pkg-config are
# required by transitive openssl-sys in Cargo.lock.
# hadolint ignore=DL3008
RUN DEBIAN_FRONTEND=noninteractive apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      ca-certificates curl git g++ pkg-config libssl-dev \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /src/voxd \
    && curl -fsSL "https://codeload.github.com/petter-b/voxd/tar.gz/${VOXD_REF}" -o /tmp/voxd.tar.gz \
    && tar -xzf /tmp/voxd.tar.gz -C /src/voxd --strip-components=1 \
    && rm /tmp/voxd.tar.gz

WORKDIR /src/voxd

RUN cargo build --release --locked \
    && install -m 0755 target/release/voxd /usr/local/bin/voxd

# renovate: datasource=docker depName=debian
FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979

LABEL org.opencontainers.image.source="https://github.com/petter-b/container-images"
LABEL org.opencontainers.image.description="voxd Rust speech server (OpenAI Audio REST + Realtime WebSocket)"
LABEL org.opencontainers.image.licenses="Apache-2.0"

SHELL ["/bin/bash", "-euo", "pipefail", "-c"]

# Debian trixie packages are intentionally unpinned so apt-get upgrade + install
# pick up current security fixes on rebuild (base image digest is pinned above).
# hadolint ignore=DL3008
RUN DEBIAN_FRONTEND=noninteractive apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y --no-install-recommends \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      ca-certificates ffmpeg espeak-ng libstdc++6 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/bin/voxd /usr/local/bin/voxd

USER 1000:1000
WORKDIR /tmp

EXPOSE 8000

ENTRYPOINT ["voxd"]
CMD ["--config", "/etc/voxd/config.toml"]
