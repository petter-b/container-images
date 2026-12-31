# container-images

Public OCI container images built with GitHub Actions, verified with Trivy and
per-image smoke tests, attested with SLSA build provenance, and kept up
to date by Renovate.

Published to `ghcr.io/petter-b/container-images/<app>`.

## Images

| App | Image | Tag Pattern | Description |
| --- | --- | --- | --- |
| `pi-roam` | `ghcr.io/petter-b/container-images/pi-roam` | `v1-<version>`, `v1` | Pi Roam server (`@earendil-works/pi-roam`) |
| `ci-runner` | `ghcr.io/petter-b/container-images/ci-runner` | `v1-<ref>`, `v1` | Pre-baked GitHub Actions runner with locked GitOps & lint CLIs |
| `exl3-tabby` | `ghcr.io/petter-b/container-images/exl3-tabby` | `cuda12.8-sm86-<ref>`, `cuda12.8-sm86` | ExLlamaV3 + TabbyAPI CUDA 12.8.1 inference image (Ampere `sm_86`) |
| `voxd` | `ghcr.io/petter-b/container-images/voxd` | `v0-<ref>`, `v0` | `voxd` Rust speech server (OpenAI Audio REST + Realtime WS) |

## Local Verification

Install the locked toolchain and run the fail-closed check suite:

```bash
mise install
uv sync --locked
./scripts/check.sh
```

To install the git pre-commit hook:

```bash
mise exec -- prek install
```

## Security & Supply-Chain Guarantees

- **Strict static checks:** `hadolint`, `shellcheck`, `shfmt`, `actionlint`,
  `zizmor --persona auditor`, `gitleaks`, `yamllint`, `biome`, `rumdl`, `ruff`,
  `basedpyright` (`strict`), `pytest`, and custom typed `repo_invariants.py`.
- **Pre-publish verification (build once, promote by digest):** Every PR and
  `main` build produces a single `linux/amd64` release-candidate archive, runs
  the per-image `test.sh` smoke test and a fail-closed Trivy CVE scan on that
  exact archive, and (on `refs/heads/main` only, after static checks pass)
  promotes that exact verified artifact by digest to GHCR via `crane`.
- **Provenance:** Promoted digests receive GitHub Artifact Attestations
  (`actions/attest-build-provenance`, verifiable with `gh attestation verify`).
- **Renovate automation:** Patch, minor, and digest updates auto-merge only
  after all static, build, CVE, and smoke-test checks pass. Major updates
  require manual approval.
