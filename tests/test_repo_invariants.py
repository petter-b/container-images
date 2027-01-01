"""Unit tests for repository invariants and app discovery."""

from __future__ import annotations

import datetime as dt
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import discover_apps
import repo_invariants


def _write_valid_app(repo_root: Path, name: str = "demo") -> Path:
    app_dir = repo_root / "apps" / name
    app_dir.mkdir(parents=True)
    (app_dir / "app.yaml").write_text(
        "\n".join(
            [
                "---",
                f"name: {name}",
                "tag_prefix: v1",
                "version_arg: DEMO_VERSION",
                "platforms:",
                "  - linux/amd64",
                "trivy_severity: HIGH,CRITICAL",
                "trivy_ignore_unfixed: false",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (app_dir / "Dockerfile").write_text(
        "\n".join(
            [
                "# syntax=docker/dockerfile:1.7@sha256:" + "a" * 64,
                "FROM node:26.15.1-trixie@sha256:" + "b" * 64,
                f'LABEL org.opencontainers.image.source="{repo_invariants.EXPECTED_SOURCE_URL}"',
                'LABEL org.opencontainers.image.description="Demo image"',
                'LABEL org.opencontainers.image.licenses="MIT"',
                "ARG DEMO_VERSION=1.2.3",
                "USER 1000:1000",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    test_sh = app_dir / "test.sh"
    test_sh.write_text("#!/usr/bin/env bash\nset -euo pipefail\nexit 0\n", encoding="utf-8")
    test_sh.chmod(test_sh.stat().st_mode | stat.S_IXUSR)
    return app_dir


def test_validate_apps_passes_for_valid_app(tmp_path: Path) -> None:
    _write_valid_app(tmp_path)
    assert repo_invariants.validate_apps(tmp_path) == []


def test_validate_dockerfile_rejects_unpinned_from_and_root_user(tmp_path: Path) -> None:
    app_dir = _write_valid_app(tmp_path)
    (app_dir / "Dockerfile").write_text(
        "\n".join(
            [
                "# syntax=docker/dockerfile:1.7",
                "FROM node:26.15.1-trixie",
                "ARG DEMO_VERSION=1.2.3",
                "USER root",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    errors = repo_invariants.validate_apps(tmp_path)
    assert any("BuildKit frontend by digest" in err for err in errors)
    assert any("pinned by @sha256: digest" in err for err in errors)
    assert any("numeric non-root UID[:GID]" in err for err in errors)


def test_validate_workflows_rejects_unpinned_action_and_interpolation(tmp_path: Path) -> None:
    wf_dir = tmp_path / ".github" / "workflows"
    wf_dir.mkdir(parents=True)
    (wf_dir / "bad.yaml").write_text(
        "\n".join(
            [
                "---",
                "name: Bad",
                "on: push",
                "jobs:",
                "  test:",
                "    runs-on: ubuntu-latest",
                "    steps:",
                "      - uses: actions/checkout@v4",
                "      - run: echo ${{ github.event.issue.title }}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    errors = repo_invariants.validate_workflows(tmp_path)
    assert any("top-level 'permissions:'" in err for err in errors)
    assert any("timeout-minutes" in err for err in errors)
    assert any("40-char commit SHA" in err for err in errors)
    assert any("directly in run:" in err for err in errors)


def test_build_matrix_resolves_tags(tmp_path: Path) -> None:
    _write_valid_app(tmp_path, "demo")
    matrix = discover_apps.build_matrix(tmp_path, ["demo"])
    assert matrix == [
        {
            "name": "demo",
            "version_tag": "v1-1.2.3",
            "moving_tag": "v1",
            "platforms": "linux/amd64",
            "trivy_severity": "HIGH,CRITICAL",
            "trivy_ignore_unfixed": "false",
            "trivy_exit_code": "1",
            "trivy_ignorefile": "",
        }
    ]


def test_select_app_names_workflow_dispatch_unknown_fails(tmp_path: Path) -> None:
    _write_valid_app(tmp_path, "demo")
    with pytest.raises(ValueError, match="Unknown dispatch app"):
        discover_apps.select_app_names(
            tmp_path,
            event_name="workflow_dispatch",
            base_sha="",
            head_sha="HEAD",
            dispatch_app="nonexistent",
        )


def test_trivy_report_only_requires_reason(tmp_path: Path) -> None:
    app_dir = _write_valid_app(tmp_path, "demo")
    app_yaml = app_dir / "app.yaml"
    app_yaml.write_text(
        app_yaml.read_text(encoding="utf-8") + "trivy_fail_on_findings: false\n",
        encoding="utf-8",
    )
    errors = repo_invariants.validate_apps(tmp_path)
    assert any("trivy_report_only_reason" in err for err in errors)

    app_yaml.write_text(
        app_yaml.read_text(encoding="utf-8")
        + 'trivy_report_only_reason: "Upstream runner binaries"\n',
        encoding="utf-8",
    )
    assert repo_invariants.validate_apps(tmp_path) == []
    matrix = discover_apps.build_matrix(tmp_path, ["demo"])
    assert matrix[0]["trivy_exit_code"] == "0"


def test_trivyignore_requires_expiry_paths_and_statement(tmp_path: Path) -> None:
    app_dir = _write_valid_app(tmp_path, "demo")
    ignore_file = app_dir / ".trivyignore.yaml"
    ignore_file.write_text(
        "---\nvulnerabilities:\n  - id: CVE-2026-140118\n",
        encoding="utf-8",
    )
    errors = repo_invariants.validate_apps(tmp_path)
    assert any("expired_at" in err for err in errors)
    assert any("statement" in err for err in errors)
    assert any("paths" in err for err in errors)

    future_date = (dt.datetime.now(tz=dt.UTC).date() + dt.timedelta(days=30)).isoformat()
    ignore_file.write_text(
        "\n".join(
            [
                "---",
                "vulnerabilities:",
                "  - id: CVE-2026-140118",
                "    paths:",
                "      - usr/local/lib/node_modules/npm/node_modules/tar/package.json",
                f"    expired_at: {future_date}",
                '    statement: "Upstream npm bundles tar@7.5.22"',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert repo_invariants.validate_apps(tmp_path) == []
    matrix = discover_apps.build_matrix(tmp_path, ["demo"])
    assert matrix[0]["trivy_ignorefile"] == "apps/demo/.trivyignore.yaml"

    ignore_file.write_text(
        "\n".join(
            [
                "---",
                "vulnerabilities:",
                "  - id: CVE-2026-140118",
                "    paths:",
                "      - usr/local/lib/node_modules/npm/node_modules/tar/package.json",
                "    expired_at: 2020-01-01",
                '    statement: "Expired exception"',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    past_errors = repo_invariants.validate_apps(tmp_path)
    assert any("in the past" in err for err in past_errors)
