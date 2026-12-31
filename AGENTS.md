# Agent Instructions

This repository builds and publishes public OCI container images to
`ghcr.io/petter-b/container-images/<app>`.

## Non-negotiable invariants

1. **Fail-closed verification:** Before committing or opening a PR, run
   `./scripts/check.sh`. Do not bypass hooks, do not weaken linters, and do not
   add `# type: ignore`, `# noqa`, or `hadolint ignore=` suppressions without a
   concrete, documented justification.
2. **Digest-pinned bases and actions:**
   - Every `Dockerfile` must pin `# syntax=...` and every `FROM` image by
     `@sha256:` digest.
   - Every GitHub Actions `uses:` reference must be pinned to a full 40-char
     commit SHA with a trailing version comment (`# vX.Y.Z`).
3. **Non-root by default:** Every container image must set a numeric non-root
   `USER <uid>:<gid>` unless `allow_root_user: true` and `root_user_reason` are
   explicitly declared in `apps/<name>/app.yaml`.
4. **No mutable `:latest` tags:** Never reference `:latest` in Dockerfiles,
   workflows, or smoke tests.
5. **Every image must have a smoke test:** Every `apps/<name>/` directory must
   contain `app.yaml`, `Dockerfile`, and an executable `test.sh` that validates
   the built image before anything is pushed to GHCR.
6. **Least-privilege CI:** Workflows must declare minimal explicit
   `permissions:`, set `timeout-minutes:`, set `persist-credentials: false` on
   `actions/checkout`, and never interpolate `${{ ... }}` directly into `run:`
   blocks.
7. **Supply-chain hygiene:** Renovate manages version bumps. Never hardcode
   secrets, tokens, or private repository URLs anywhere in this public repo.

## Adding or updating an image

1. Create `apps/<name>/` with:
   - `app.yaml` — declarative build, tag, and Trivy scan policy (validated by
     `scripts/repo_invariants.py`).
   - `Dockerfile` — pinned `# syntax=` and `FROM ...@sha256:...`, required OCI
     labels, `ARG <version_arg>=...`, and `# renovate:` comments for every
     external version pin.
   - `test.sh` — executable (`chmod +x`) smoke test taking the built image
     reference as `$1`.
2. Run `./scripts/check.sh` and confirm zero errors.
3. For Python script changes, use `uv run` (never mutate global Python).
4. On PR, GitHub Actions runs `ci.yaml` and builds + scans + smoke-tests only
   the changed `apps/<name>/` images (`push: false`). Merging to `main` builds,
   scans, smoke-tests, promotes the verified digest to GHCR, and attaches SLSA
   build provenance attestations.
