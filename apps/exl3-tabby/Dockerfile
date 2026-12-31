# syntax=docker/dockerfile:1.7@sha256:a57df69d0ea827fb7266491f2813635de6f17269be881f696fbfdf2d83dda33e
# CUDA 12.8.1 runtime image for ExLlamaV3 + TabbyAPI (sm_86).

# renovate: datasource=docker depName=nvidia/cuda
FROM nvidia/cuda:12.8.1-base-ubuntu24.04@sha256:e711c99333fdfe8ae1e677b4972be6c5021f0128a1d31f775c7e58d88921b6a9

LABEL org.opencontainers.image.source="https://github.com/petter-b/container-images"
LABEL org.opencontainers.image.description="ExLlamaV3 + TabbyAPI CUDA 12.8.1 inference image (Ampere sm_86)"
LABEL org.opencontainers.image.licenses="MIT"

ARG EXL3_REF=ae654789ee8e6d836c6f9ff9f9fec0200454c850
ARG TABBY_REF=e0a192d84d636be6ed29437994440dcd1c3649f1

# Tuned for GitHub-hosted ubuntu-latest (4 vCPU / 16 GiB RAM).
ENV DEBIAN_FRONTEND=noninteractive \
    PATH=/opt/venv/bin:/usr/local/cuda/bin:$PATH \
    TORCH_CUDA_ARCH_LIST=8.6 \
    CUDA_HOME=/usr/local/cuda \
    MAX_JOBS=4 \
    PYTHONUNBUFFERED=1

SHELL ["/bin/bash", "-euo", "pipefail", "-c"]

# Replace only Ubuntu's moving apt sources with an immutable snapshot while keeping
# the pinned base image's signed CUDA repo. Keep gcc, libc6-dev, and python3.12-dev
# in the runtime image so Triton can compile GPU kernel-launcher stubs.
# hadolint ignore=DL3008
RUN rm -f /etc/apt/sources.list /etc/apt/sources.list.d/ubuntu.sources \
    && printf 'Types: deb\nURIs: https://snapshot.ubuntu.com/ubuntu/20261101T000000Z/\nSuites: noble noble-updates noble-security\nComponents: main restricted universe multiverse\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\nCheck-Valid-Until: no\n' > /etc/apt/sources.list.d/ubuntu.sources \
    && apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates python3.12 python3.12-dev python3.12-venv gcc libc6-dev \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && python3.12 -m venv /opt/venv

COPY requirements.lock /tmp/requirements.lock
RUN pip install --no-cache-dir --only-binary=:all: --require-hashes -r /tmp/requirements.lock \
    && rm /tmp/requirements.lock

# Install only the build-only tools (curl, build-essential) and exact pinned CUDA 12.8.1
# compiler/header packages needed to build exllamav3_ext, then purge them in the same layer.
# hadolint ignore=DL3008
RUN apt-get update && apt-get install -y --no-install-recommends \
      curl \
      build-essential \
      cuda-nvcc-12-8=12.8.93-1 \
      cuda-nvvm-12-8=12.8.93-1 \
      cuda-crt-12-8=12.8.93-1 \
      cuda-cudart-dev-12-8=12.8.90-1 \
      cuda-cccl-12-8=12.8.90-1 \
      cuda-driver-dev-12-8=12.8.90-1 \
      libcublas-12-8=12.8.4.1-1 \
      libcublas-dev-12-8=12.8.4.1-1 \
      libcurand-12-8=10.3.9.90-1 \
      libcurand-dev-12-8=10.3.9.90-1 \
      libcusparse-12-8=12.5.8.93-1 \
      libcusparse-dev-12-8=12.5.8.93-1 \
      libcusolver-12-8=11.7.3.90-1 \
      libcusolver-dev-12-8=11.7.3.90-1 \
      cuda-cuobjdump-12-8=12.8.90-1 \
    && apt-get clean \
    && nvcc --version | grep -F "release 12.8, V12.8.93" \
    && mkdir -p /tmp/exllama /app \
    && curl -fsSL "https://codeload.github.com/turboderp-org/exllamav3/tar.gz/${EXL3_REF}" -o /tmp/exllama.tar.gz \
    && echo '6ca67d4d4a73a6b8dafa763e9f2a76ad49dcb89fad5b9817326e45e4c1e6becd  /tmp/exllama.tar.gz' | sha256sum -c - \
    && tar -xzf /tmp/exllama.tar.gz -C /tmp/exllama --strip-components=1 \
    && CFLAGS="$(python -c 'import sysconfig; print(sysconfig.get_config_var("CFLAGS") or "")') -g0 --param=ggc-min-expand=10 --param=ggc-min-heapsize=65536" \
       pip install -v --no-cache-dir --no-build-isolation --no-deps /tmp/exllama \
    && rm -rf /tmp/exllama /tmp/exllama.tar.gz \
    && curl -fsSL "https://codeload.github.com/theroyallab/tabbyAPI/tar.gz/${TABBY_REF}" -o /tmp/tabby.tar.gz \
    && echo '0ebd9c64cf124c7965951ff3cec91460b6f67d8b703ab3f4f26659490046d7ab  /tmp/tabby.tar.gz' | sha256sum -c - \
    && tar -xzf /tmp/tabby.tar.gz -C /app --strip-components=1 \
    && printf '%s\n' "${TABBY_REF}" > /app/.tabby-source-commit \
    && rm /tmp/tabby.tar.gz \
    && apt-get purge -y --auto-remove \
      curl build-essential \
      cuda-nvcc-12-8 cuda-nvvm-12-8 cuda-crt-12-8 cuda-cudart-dev-12-8 cuda-cccl-12-8 \
      cuda-driver-dev-12-8 libcublas-dev-12-8 libcublas-12-8 libcurand-dev-12-8 libcurand-12-8 \
      libcusparse-dev-12-8 libcusparse-12-8 libcusolver-dev-12-8 libcusolver-12-8 \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/local/cuda/bin/cuobjdump /usr/local/bin/cuobjdump

USER 1000:1000
WORKDIR /app
EXPOSE 5000
CMD ["python3", "main.py", "--host", "0.0.0.0"]
