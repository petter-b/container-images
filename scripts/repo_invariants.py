"""Fail-closed repository invariant checks for petter-b/container-images.

Enforces strict structural, Dockerfile, and GitHub Actions security invariants
so humans and AI agents get immediate, actionable feedback on violations.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

import yaml

EXPECTED_SOURCE_URL = "https://github.com/petter-b/container-images"
MIN_SHORT_REF_LENGTH = 4
# Only architectures actively built, smoke-tested, and Trivy-scanned in CI.
VALID_PLATFORMS = frozenset({"linux/amd64"})
VALID_TRIVY_SEVERITIES = frozenset({"UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"})
ALLOWED_APP_YAML_KEYS = frozenset(
    {
        "name",
        "tag_prefix",
        "version_arg",
        "short_ref_length",
        "platforms",
        "trivy_severity",
        "trivy_ignore_unfixed",
        "trivy_fail_on_findings",
        "trivy_report_only_reason",
        "allow_root_user",
        "root_user_reason",
    }
)

SYNTAX_DIGEST_RE = re.compile(r"^#\s*syntax=\S+@sha256:[0-9a-f]{64}$")
FROM_RE = re.compile(
    r"^FROM\s+(?:--platform=\S+\s+)?(?P<image>\S+)(?:\s+AS\s+(?P<alias>\S+))?$",
    re.IGNORECASE,
)
DIGEST_SUFFIX_RE = re.compile(r"@sha256:[0-9a-f]{64}$")
USER_RE = re.compile(r"^USER\s+(?P<user>\S+)$", re.IGNORECASE)
NUMERIC_NONROOT_USER_RE = re.compile(r"^(?P<uid>[1-9]\d*)(?::(?P<gid>[1-9]\d*))?$")
ARG_RE = re.compile(r"^ARG\s+(?P<name>[A-Z0-9_]+)=(?P<value>\S+)$")
LABEL_SOURCE_RE = re.compile(r'org\.opencontainers\.image\.source="([^"]+)"')
LABEL_DESC_RE = re.compile(r'org\.opencontainers\.image\.description="([^"]+)"')
LABEL_LICENSE_RE = re.compile(r'org\.opencontainers\.image\.licenses="([^"]+)"')
PINNED_ACTION_RE = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")
LATEST_TAG_RE = re.compile(r":latest(?:\b|$)")
VULN_ID_RE = re.compile(r"^(?:CVE-\d{4}-\d{4,}|GHSA-[0-9a-z]{4}-[0-9a-z]{4}-[0-9a-z]{4})$")
ALLOWED_TRIVYIGNORE_ENTRY_KEYS = frozenset({"id", "paths", "expired_at", "statement"})


@dataclass(frozen=True)
class AppSpec:
    """Validated declarative metadata for an image under apps/<name>/."""

    name: str
    tag_prefix: str
    version_arg: str
    short_ref_length: int | None
    platforms: tuple[str, ...]
    trivy_severity: str
    trivy_ignore_unfixed: bool
    trivy_fail_on_findings: bool
    trivy_report_only_reason: str | None
    allow_root_user: bool
    root_user_reason: str | None


@dataclass
class _DockerfileScan:
    """Accumulated state while scanning a Dockerfile."""

    rel: str
    spec: AppSpec
    stage_aliases: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)
    from_count: int = 0
    last_user: str | None = None
    found_version_arg: bool = False
    found_source_label: bool = False
    found_desc_label: bool = False
    found_license_label: bool = False


def _as_str_dict(
    raw: object,
    context: str,
    *,
    allow_yaml_on_key: bool = False,
) -> dict[str, object]:
    if not isinstance(raw, dict):
        msg = f"{context}: expected YAML mapping, got {type(raw).__name__}"
        raise TypeError(msg)
    result: dict[str, object] = {}
    for key, value in cast("dict[object, object]", raw).items():
        if allow_yaml_on_key and key is True:
            result["on"] = value
            continue
        if not isinstance(key, str):
            msg = f"{context}: expected string keys, got {type(key).__name__}"
            raise TypeError(msg)
        result[key] = value
    return result


def _parse_platforms(raw: object, rel: str, errors: list[str]) -> tuple[str, ...]:
    if not isinstance(raw, list) or not raw:
        errors.append(f"{rel}: 'platforms' must be a non-empty list")
        return ()
    platforms: list[str] = []
    for item in cast("list[object]", raw):
        if not isinstance(item, str) or item not in VALID_PLATFORMS:
            allowed = sorted(VALID_PLATFORMS)
            errors.append(f"{rel}: invalid platform '{item}'; allowed: {allowed}")
        else:
            platforms.append(item)
    return tuple(platforms)


def _parse_trivy_severity(raw: object, rel: str, errors: list[str]) -> str:
    if not isinstance(raw, str) or not raw.strip():
        errors.append(f"{rel}: 'trivy_severity' must be a comma-separated string")
        return "HIGH,CRITICAL"
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    invalid = [part for part in parts if part not in VALID_TRIVY_SEVERITIES]
    if not parts or invalid:
        errors.append(f"{rel}: invalid trivy_severity values {invalid}")
    return ",".join(parts)


def _parse_short_ref_length(raw: object, rel: str, errors: list[str]) -> int | None:
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < MIN_SHORT_REF_LENGTH:
        errors.append(
            f"{rel}: 'short_ref_length' must be an integer >= {MIN_SHORT_REF_LENGTH} or omitted"
        )
        return None
    return raw


def _parse_bool_field(
    data: dict[str, object],
    key: str,
    *,
    default: bool,
    rel: str,
    errors: list[str],
) -> bool:
    raw = data.get(key, default)
    if not isinstance(raw, bool):
        errors.append(f"{rel}: '{key}' must be a boolean")
        return default
    return raw


def _parse_optional_reason(
    raw: object,
    label: str,
    *,
    required: bool,
    trigger_desc: str,
    errors: list[str],
) -> str | None:
    if required and (not isinstance(raw, str) or not raw.strip()):
        errors.append(f"{label} is required when {trigger_desc}")
        return None
    if raw is not None and not isinstance(raw, str):
        errors.append(f"{label} must be a string")
        return None
    return raw


def parse_app_spec(app_yaml_path: Path, expected_name: str) -> tuple[AppSpec | None, list[str]]:
    """Parse and validate apps/<name>/app.yaml."""
    errors: list[str] = []
    rel = app_yaml_path.as_posix()
    try:
        loaded: object = yaml.safe_load(app_yaml_path.read_text(encoding="utf-8"))
        data = _as_str_dict(loaded, rel)
    except (OSError, yaml.YAMLError, TypeError) as exc:
        return None, [f"{rel}: failed to parse YAML: {exc}"]

    unknown_keys = sorted(set(data) - ALLOWED_APP_YAML_KEYS)
    if unknown_keys:
        errors.append(f"{rel}: unknown keys {unknown_keys}")

    name = data.get("name")
    if not isinstance(name, str) or name != expected_name:
        errors.append(f"{rel}: 'name' must equal directory name '{expected_name}'")

    tag_prefix = data.get("tag_prefix")
    if not isinstance(tag_prefix, str) or not tag_prefix.strip():
        errors.append(f"{rel}: 'tag_prefix' must be a non-empty string")

    version_arg = data.get("version_arg")
    if not isinstance(version_arg, str) or not re.fullmatch(r"[A-Z0-9_]+", version_arg):
        errors.append(f"{rel}: 'version_arg' must be an uppercase Dockerfile ARG identifier")

    short_ref_length = _parse_short_ref_length(data.get("short_ref_length"), rel, errors)
    platforms = _parse_platforms(data.get("platforms"), rel, errors)
    trivy_severity = _parse_trivy_severity(
        data.get("trivy_severity", "HIGH,CRITICAL"),
        rel,
        errors,
    )
    trivy_ignore_unfixed = _parse_bool_field(
        data, "trivy_ignore_unfixed", default=False, rel=rel, errors=errors
    )
    trivy_fail_on_findings = _parse_bool_field(
        data, "trivy_fail_on_findings", default=True, rel=rel, errors=errors
    )
    trivy_report_only_reason = _parse_optional_reason(
        data.get("trivy_report_only_reason"),
        f"{rel}: 'trivy_report_only_reason'",
        required=not trivy_fail_on_findings,
        trigger_desc="trivy_fail_on_findings is false",
        errors=errors,
    )
    allow_root_user = _parse_bool_field(
        data, "allow_root_user", default=False, rel=rel, errors=errors
    )
    root_user_reason = _parse_optional_reason(
        data.get("root_user_reason"),
        f"{rel}: 'root_user_reason'",
        required=allow_root_user,
        trigger_desc="allow_root_user is true",
        errors=errors,
    )

    if errors:
        return None, errors

    return (
        AppSpec(
            name=cast("str", name),
            tag_prefix=cast("str", tag_prefix),
            version_arg=cast("str", version_arg),
            short_ref_length=short_ref_length,
            platforms=platforms,
            trivy_severity=trivy_severity,
            trivy_ignore_unfixed=trivy_ignore_unfixed,
            trivy_fail_on_findings=trivy_fail_on_findings,
            trivy_report_only_reason=trivy_report_only_reason,
            allow_root_user=allow_root_user,
            root_user_reason=root_user_reason,
        ),
        [],
    )


def extract_dockerfile_arg(dockerfile_path: Path, arg_name: str) -> str | None:
    """Extract the default value of a Dockerfile ARG."""
    for raw_line in dockerfile_path.read_text(encoding="utf-8").splitlines():
        match = ARG_RE.match(raw_line.strip())
        if match and match.group("name") == arg_name:
            return match.group("value")
    return None


def _scan_dockerfile_line(stripped: str, lineno: int, scan: _DockerfileScan) -> None:
    rel = scan.rel
    if LATEST_TAG_RE.search(stripped):
        scan.errors.append(f"{rel}:{lineno}: mutable ':latest' tag is forbidden")

    from_match = FROM_RE.match(stripped)
    if from_match:
        scan.from_count += 1
        image = from_match.group("image")
        alias = from_match.group("alias")
        is_external = image != "scratch" and image not in scan.stage_aliases
        if is_external and not DIGEST_SUFFIX_RE.search(image):
            scan.errors.append(
                f"{rel}:{lineno}: FROM image '{image}' must be pinned by @sha256: digest"
            )
        if alias:
            scan.stage_aliases.add(alias)
        return

    user_match = USER_RE.match(stripped)
    if user_match:
        scan.last_user = user_match.group("user")
        return

    arg_match = ARG_RE.match(stripped)
    if arg_match and arg_match.group("name") == scan.spec.version_arg:
        scan.found_version_arg = True

    source_match = LABEL_SOURCE_RE.search(stripped)
    if source_match:
        scan.found_source_label = True
        if source_match.group(1) != EXPECTED_SOURCE_URL:
            scan.errors.append(
                f"{rel}:{lineno}: org.opencontainers.image.source must be '{EXPECTED_SOURCE_URL}'"
            )
    if LABEL_DESC_RE.search(stripped):
        scan.found_desc_label = True
    if LABEL_LICENSE_RE.search(stripped):
        scan.found_license_label = True


def _check_dockerfile_summary(scan: _DockerfileScan) -> list[str]:
    rel = scan.rel
    spec = scan.spec
    errors: list[str] = []
    if scan.from_count == 0:
        errors.append(f"{rel}: must contain at least one FROM instruction")
    if not scan.found_version_arg:
        errors.append(
            f"{rel}: missing required 'ARG {spec.version_arg}=<value>' declared in app.yaml"
        )
    if not scan.found_source_label:
        errors.append(
            f'{rel}: missing LABEL org.opencontainers.image.source="{EXPECTED_SOURCE_URL}"'
        )
    if not scan.found_desc_label:
        errors.append(f'{rel}: missing LABEL org.opencontainers.image.description="..."')
    if not scan.found_license_label:
        errors.append(f'{rel}: missing LABEL org.opencontainers.image.licenses="..."')

    if not spec.allow_root_user:
        if scan.last_user is None:
            errors.append(f"{rel}: missing non-root USER instruction (e.g. USER 1000:1000)")
        elif not NUMERIC_NONROOT_USER_RE.fullmatch(scan.last_user):
            errors.append(
                f"{rel}: final USER '{scan.last_user}' must be a numeric non-root UID[:GID] "
                "(or explicitly justified in app.yaml with allow_root_user: true)"
            )
    return errors


def validate_dockerfile(dockerfile_path: Path, spec: AppSpec) -> list[str]:
    """Validate strict Dockerfile security and metadata invariants."""
    rel = dockerfile_path.as_posix()
    lines = dockerfile_path.read_text(encoding="utf-8").splitlines()
    if not lines:
        return [f"{rel}: Dockerfile is empty"]

    scan = _DockerfileScan(rel=rel, spec=spec)
    if not SYNTAX_DIGEST_RE.match(lines[0].strip()):
        scan.errors.append(
            f"{rel}:1: first line must pin BuildKit frontend by digest "
            "(# syntax=docker/dockerfile:1.x@sha256:...)"
        )

    for lineno, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        _scan_dockerfile_line(stripped, lineno, scan)

    scan.errors.extend(_check_dockerfile_summary(scan))
    return scan.errors


def _validate_trivyignore_entry(
    entry_raw: object,
    label: str,
    errors: list[str],
) -> None:
    try:
        entry = _as_str_dict(entry_raw, label)
    except TypeError as exc:
        errors.append(str(exc))
        return

    unknown = sorted(set(entry) - ALLOWED_TRIVYIGNORE_ENTRY_KEYS)
    if unknown:
        errors.append(f"{label}: unknown keys {unknown}")

    vuln_id = entry.get("id")
    if not isinstance(vuln_id, str) or not VULN_ID_RE.fullmatch(vuln_id):
        errors.append(f"{label}: 'id' must be a valid CVE or GHSA identifier")

    expired_at = entry.get("expired_at")
    parsed_date: dt.date | None = None
    if isinstance(expired_at, dt.date) and not isinstance(expired_at, dt.datetime):
        parsed_date = expired_at
    elif isinstance(expired_at, str):
        try:
            parsed_date = dt.date.fromisoformat(expired_at)
        except ValueError:
            parsed_date = None
    if parsed_date is None:
        errors.append(f"{label}: 'expired_at' must be an ISO date (YYYY-MM-DD)")
    elif parsed_date < dt.datetime.now(tz=dt.UTC).date():
        errors.append(f"{label}: 'expired_at' ({parsed_date.isoformat()}) is in the past")

    statement = entry.get("statement")
    if not isinstance(statement, str) or not statement.strip():
        errors.append(f"{label}: non-empty 'statement' is required")

    paths = entry.get("paths")
    if not isinstance(paths, list) or not paths:
        errors.append(f"{label}: non-empty 'paths' list is required to scope ignore")
    else:
        errors.extend(
            f"{label}: each entry in 'paths' must be a non-empty string"
            for path_item in cast("list[object]", paths)
            if not isinstance(path_item, str) or not path_item.strip()
        )


def validate_trivyignore(trivyignore_path: Path) -> list[str]:
    """Validate optional apps/<name>/.trivyignore.yaml is path-scoped and expiring."""
    rel = trivyignore_path.as_posix()
    try:
        loaded: object = yaml.safe_load(trivyignore_path.read_text(encoding="utf-8"))
        data = _as_str_dict(loaded, rel)
    except (OSError, yaml.YAMLError, TypeError) as exc:
        return [f"{rel}: failed to parse YAML: {exc}"]

    errors: list[str] = []
    unknown_top = sorted(set(data) - {"vulnerabilities"})
    if unknown_top:
        errors.append(f"{rel}: only 'vulnerabilities' top-level key is allowed, got {unknown_top}")

    vulns = data.get("vulnerabilities")
    if not isinstance(vulns, list) or not vulns:
        errors.append(f"{rel}: 'vulnerabilities' must be a non-empty list")
        return errors

    for idx, entry_raw in enumerate(cast("list[object]", vulns), start=1):
        _validate_trivyignore_entry(entry_raw, f"{rel}: vulnerabilities[{idx}]", errors)
    return errors


def validate_apps(repo_root: Path) -> list[str]:
    """Validate every app directory under apps/."""
    apps_dir = repo_root / "apps"
    if not apps_dir.is_dir():
        return ["apps/: directory does not exist"]

    app_dirs = sorted(path for path in apps_dir.iterdir() if path.is_dir())
    if not app_dirs:
        return ["apps/: must contain at least one app directory"]

    errors: list[str] = []
    for app_dir in app_dirs:
        app_yaml = app_dir / "app.yaml"
        dockerfile = app_dir / "Dockerfile"
        test_script = app_dir / "test.sh"

        if not app_yaml.is_file():
            errors.append(f"{app_dir.as_posix()}: missing app.yaml")
            continue

        spec, spec_errors = parse_app_spec(app_yaml, app_dir.name)
        errors.extend(spec_errors)

        if not dockerfile.is_file():
            errors.append(f"{app_dir.as_posix()}: missing Dockerfile")
        elif spec is not None:
            errors.extend(validate_dockerfile(dockerfile, spec))

        if not test_script.is_file():
            errors.append(f"{app_dir.as_posix()}: missing test.sh smoke test")
        elif not os.access(test_script, os.X_OK):
            errors.append(f"{test_script.as_posix()}: must be executable (chmod +x)")

        trivyignore = app_dir / ".trivyignore.yaml"
        if trivyignore.is_file():
            errors.extend(validate_trivyignore(trivyignore))

    return errors


def _validate_workflow_steps(rel: str, job_name: str, steps_raw: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(steps_raw, list):
        return [f"{rel}: job '{job_name}' steps must be a list"]

    for idx, step_raw in enumerate(cast("list[object]", steps_raw), start=1):
        try:
            step = _as_str_dict(step_raw, f"{rel}: job '{job_name}' step {idx}")
        except TypeError:
            continue
        uses = step.get("uses")
        if isinstance(uses, str):
            if not PINNED_ACTION_RE.fullmatch(uses):
                errors.append(
                    f"{rel}: job '{job_name}' step {idx} uses '{uses}' "
                    "which must be pinned to a 40-char commit SHA"
                )
            if uses.startswith("actions/checkout@"):
                with_raw = step.get("with")
                persist: object = None
                if with_raw is not None:
                    with_dict = _as_str_dict(with_raw, f"{rel}: job '{job_name}' step {idx} with")
                    persist = with_dict.get("persist-credentials")
                if persist is not False:
                    errors.append(
                        f"{rel}: job '{job_name}' step {idx} actions/checkout "
                        "must set persist-credentials: false"
                    )
        run_cmd = step.get("run")
        if isinstance(run_cmd, str) and "${{" in run_cmd:
            errors.append(
                f"{rel}: job '{job_name}' step {idx} interpolates '${{{{ ... }}}}' "
                "directly in run:; pass via env:"
            )
    return errors


def validate_workflows(repo_root: Path) -> list[str]:
    """Validate strict GitHub Actions security invariants."""
    workflows_dir = repo_root / ".github" / "workflows"
    if not workflows_dir.is_dir():
        return [".github/workflows/: directory does not exist"]

    workflow_files = sorted(
        [*workflows_dir.glob("*.yaml"), *workflows_dir.glob("*.yml")],
    )
    if not workflow_files:
        return [".github/workflows/: must contain at least one workflow"]

    errors: list[str] = []
    for wf_path in workflow_files:
        rel = wf_path.relative_to(repo_root).as_posix()
        try:
            loaded: object = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
            data = _as_str_dict(loaded, rel, allow_yaml_on_key=True)
        except (OSError, yaml.YAMLError, TypeError) as exc:
            errors.append(f"{rel}: failed to parse YAML: {exc}")
            continue

        if "permissions" not in data:
            errors.append(
                f"{rel}: top-level 'permissions:' must be declared (use 'permissions: {{}}')"
            )

        jobs_raw = data.get("jobs")
        if not isinstance(jobs_raw, dict) or not jobs_raw:
            errors.append(f"{rel}: 'jobs' must be a non-empty mapping")
            continue

        jobs = _as_str_dict(cast("object", jobs_raw), f"{rel}: jobs")
        for job_name, job_raw in jobs.items():
            try:
                job = _as_str_dict(job_raw, f"{rel}: job '{job_name}'")
            except TypeError as exc:
                errors.append(str(exc))
                continue

            timeout = job.get("timeout-minutes")
            if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout <= 0:
                errors.append(
                    f"{rel}: job '{job_name}' must declare positive integer 'timeout-minutes'"
                )

            if "permissions" not in job:
                errors.append(
                    f"{rel}: job '{job_name}' must declare explicit least-privilege 'permissions'"
                )

            errors.extend(_validate_workflow_steps(rel, job_name, job.get("steps")))

    return errors


def check_repo(repo_root: Path) -> list[str]:
    """Run all repository invariant checks."""
    return [
        *validate_apps(repo_root),
        *validate_workflows(repo_root),
    ]


def main() -> int:
    """CLI entrypoint."""
    repo_root = Path(__file__).resolve().parent.parent
    errors = check_repo(repo_root)
    if errors:
        sys.stderr.write("Repository invariant check FAILED:\n")
        for err in errors:
            sys.stderr.write(f"  - {err}\n")
        return 1
    sys.stdout.write("Repository invariant check PASSED.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
