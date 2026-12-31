# syntax=docker/dockerfile:1.7@sha256:a57df69d0ea827fb7266491f2813635de6f17269be881f696fbfdf2d83dda33e
# Container image for Pi Roam (@earendil-works/pi-roam).
# Uses pinned Node (trixie includes git/ca-certificates for plugins) and installs
# the pinned npm package so /data/pi holds only runtime state.

# renovate: datasource=docker depName=node
FROM node:26.15.1-trixie@sha256:92161bd46fb90ae229ff170d73c37f231bb152f52d2264b72b8ac5d00c760f21

LABEL org.opencontainers.image.source="https://github.com/petter-b/container-images"
LABEL org.opencontainers.image.description="Pi Roam server container image (@earendil-works/pi-roam)"
LABEL org.opencontainers.image.licenses="MIT"

# renovate: datasource=npm depName=@earendil-works/pi-roam
ARG PI_ROAM_VERSION=1.12.0

SHELL ["/bin/bash", "-euo", "pipefail", "-c"]

RUN npm install --global --no-audit --no-fund "@earendil-works/pi-roam@${PI_ROAM_VERSION}" \
    && npm cache clean --force \
    && mkdir -p /data/pi \
    && chown 1000:1000 /data/pi

USER 1000:1000
WORKDIR /data/pi

EXPOSE 8799

ENTRYPOINT ["pi-roam"]
CMD ["server", "--dir", "/data/pi", "--host", "0.0.0.0", "--port", "8799"]
