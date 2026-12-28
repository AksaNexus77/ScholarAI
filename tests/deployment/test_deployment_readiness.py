"""Model 22: deployment readiness artifacts and their security invariants."""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

PROD_COMPOSE = REPO / "infrastructure" / "docker" / "docker-compose.prod.yml"
CI = REPO / ".github" / "workflows" / "ci.yml"
RUNNBOOK = REPO / "docs" / "deployment" / "DEPLOYMENT_RUNBOOK.md"
CHECKLIST = REPO / "docs" / "deployment" / "PRODUCTION_READINESS_CHECKLIST.md"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing deployment artifact: {path}"
    return path.read_text(encoding="utf-8")


def test_required_artifacts_exist() -> None:
    for path in (PROD_COMPOSE, CI, RUNNBOOK, CHECKLIST):
        assert path.is_file(), f"missing: {path}"


def test_prod_compose_hides_databases_and_has_healthchecks() -> None:
    text = _read(PROD_COMPOSE)
    # Database/Redis are not published in production.
    # (ports: [] present for db/redis/backend)
    assert text.count("ports: []") >= 3
    # Healthchecks defined for db/redis/backend.
    assert text.count("healthcheck:") >= 3
    # Single scheduler replica (safety for beat).
    assert "replicas: 1" in text
    # Required env is mandatory (no silent defaults for passwords).
    assert ":?" in text  # ${VAR:...} required syntax


def test_no_real_secrets_in_repo_artifacts() -> None:
    # Placeholders/required-var syntax only; no obvious literal credentials.
    for path in (PROD_COMPOSE, CI, RUNNBOOK, CHECKLIST):
        text = _read(path).lower()
        for secret in ("password=admin", "secret=admin", "api_key=sk-"):
            assert secret not in text


def test_ci_runs_core_checks() -> None:
    text = _read(CI)
    for step in (
        "ruff check",
        "mypy",
        "lint-imports",
        "pytest",
        "npm ci",
        "npm run typecheck",
        "npm run lint",
        "npm test",
        "npm run build",
        "docker build",
    ):
        assert step in text, f"CI missing step: {step}"


def test_ci_checkout_supports_sha256_repositories() -> None:
    # This repository uses SHA-256 object format; checkout < v6.0.3 fails.
    text = _read(CI)
    assert "actions/checkout@v7" in text
    assert "actions/checkout@v4" not in text


def test_runbook_does_not_claim_deployment_verified() -> None:
    text = _read(RUNNBOOK).lower()
    assert "not" in text and ("executed" in text or "verified" in text)
    # It must explicitly state no deployment was run in the authoring env.
    assert "not executed" in text or "not runtime-verified" in text or "not verified" in text


def test_readiness_checklist_has_acceptance_gate() -> None:
    text = _read(CHECKLIST)
    assert "Production deployment performed" in text or "deployment performed" in text.lower()
    assert "NOT TESTED" in text or "[N/T]" in text