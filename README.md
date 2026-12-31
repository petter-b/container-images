# container-images

Public OCI container images built with GitHub Actions, verified with Trivy and
per-image smoke tests, attested with SLSA build provenance + SBOM, and kept up
to date by Renovate.

Published to `ghcr.io/petter-b/container-images/<app>`.

## Images

| App | Image | Tag Pattern | Description |
| --- | --- | --- | --- |
| `pi-roam` | `ghcr.io/petter-b/container-images/pi-roam` | `v1-<version>`, `v1` | Pi Roam server (`@earendil-works/pi-roam`) |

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
- **Pre-publish verification:** Every PR and `main` build runs a per-image
  `test.sh` smoke test and a fail-closed Trivy CVE scan before pushing.
- **Provenance:** Published images include BuildKit SBOM + SLSA provenance
  metadata and GitHub Artifact Attestations (`gh attestation verify`).
- **Renovate automation:** Patch, minor, and digest updates auto-merge only
  after all static, build, CVE, and smoke-test checks pass. Major updates
  require manual approval.
