"""Discover target apps and compute GitHub Actions build matrix JSON."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import TypedDict

from repo_invariants import extract_dockerfile_arg, parse_app_spec

ZERO_SHA = "0" * 40
MIN_APP_PATH_PARTS = 2


class MatrixEntry(TypedDict):
    """Serialized matrix element consumed by .github/workflows/build.yaml."""

    name: str
    version_tag: str
    moving_tag: str
    platforms: str
    trivy_severity: str
    trivy_ignore_unfixed: str
    trivy_exit_code: str
    trivy_ignorefile: str


def list_all_apps(repo_root: Path) -> list[str]:
    """Return sorted app directory names under apps/."""
    apps_dir = repo_root / "apps"
    return sorted(path.name for path in apps_dir.iterdir() if path.is_dir())


def changed_files_between(repo_root: Path, base_sha: str, head_sha: str) -> list[str]:
    """Return repository-relative changed file paths between base_sha and head_sha."""
    result = subprocess.run(
        ["git", "diff", "--name-only", f"{base_sha}..{head_sha}"],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def select_app_names(
    repo_root: Path,
    *,
    event_name: str,
    base_sha: str,
    head_sha: str,
    dispatch_app: str,
) -> list[str]:
    """Select which apps should be built for this workflow event."""
    all_apps = list_all_apps(repo_root)

    if event_name == "workflow_dispatch":
        if dispatch_app:
            if dispatch_app not in all_apps:
                msg = f"Unknown dispatch app '{dispatch_app}'; available: {all_apps}"
                raise ValueError(msg)
            return [dispatch_app]
        return all_apps

    if not base_sha or base_sha == ZERO_SHA:
        return all_apps

    changed = changed_files_between(repo_root, base_sha, head_sha)
    if any(
        path in {".github/workflows/build.yaml", "scripts/discover_apps.py"} for path in changed
    ):
        return all_apps

    selected: set[str] = set()
    for path in changed:
        parts = Path(path).parts
        if len(parts) >= MIN_APP_PATH_PARTS and parts[0] == "apps" and parts[1] in all_apps:
            selected.add(parts[1])
    return sorted(selected)


def build_matrix(repo_root: Path, app_names: list[str]) -> list[MatrixEntry]:
    """Resolve build matrix metadata for each selected app."""
    entries: list[MatrixEntry] = []
    for app_name in app_names:
        app_dir = repo_root / "apps" / app_name
        spec, errors = parse_app_spec(app_dir / "app.yaml", app_name)
        if spec is None or errors:
            msg = f"Invalid app.yaml for '{app_name}': {errors}"
            raise ValueError(msg)

        raw_version = extract_dockerfile_arg(app_dir / "Dockerfile", spec.version_arg)
        if raw_version is None:
            msg = f"Missing ARG {spec.version_arg}=... in apps/{app_name}/Dockerfile"
            raise ValueError(msg)

        tag_ref = (
            raw_version[: spec.short_ref_length]
            if spec.short_ref_length is not None
            else raw_version
        )
        trivyignore_path = app_dir / ".trivyignore.yaml"
        trivy_ignorefile = (
            f"apps/{spec.name}/.trivyignore.yaml" if trivyignore_path.is_file() else ""
        )
        entries.append(
            MatrixEntry(
                name=spec.name,
                version_tag=f"{spec.tag_prefix}-{tag_ref}",
                moving_tag=spec.tag_prefix,
                platforms=",".join(spec.platforms),
                trivy_severity=spec.trivy_severity,
                trivy_ignore_unfixed="true" if spec.trivy_ignore_unfixed else "false",
                trivy_exit_code="1" if spec.trivy_fail_on_findings else "0",
                trivy_ignorefile=trivy_ignorefile,
            )
        )
    return entries


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint printing compact JSON matrix to stdout."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event-name", required=True)
    parser.add_argument("--base-sha", default="")
    parser.add_argument("--head-sha", default="HEAD")
    parser.add_argument("--dispatch-app", default="")
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parent.parent
    app_names = select_app_names(
        repo_root,
        event_name=args.event_name,
        base_sha=args.base_sha,
        head_sha=args.head_sha,
        dispatch_app=args.dispatch_app,
    )
    matrix = build_matrix(repo_root, app_names)
    sys.stdout.write(json.dumps(matrix, separators=(",", ":")) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
