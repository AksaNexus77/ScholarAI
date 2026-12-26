"""Static validation for local Compose and container build definitions.

Docker is not installed in the authoring environment, so these tests inspect
the YAML/Dockerfile definitions instead of running `docker compose config` or
starting containers.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]

REPO_ROOT = Path(__file__).resolve().parents[2]
COMPOSE_PATH = REPO_ROOT / "docker-compose.yml"
BACKEND_DOCKERFILE = REPO_ROOT / "infrastructure" / "docker" / "backend.Dockerfile"
WEB_DOCKERFILE = REPO_ROOT / "infrastructure" / "docker" / "web.Dockerfile"
INIT_ROLE_SQL = REPO_ROOT / "infrastructure" / "docker" / "postgres" / "init-app-role.sql"
DOCKERIGNORE = REPO_ROOT / ".dockerignore"

EXPECTED_SERVICES = {"db", "redis", "migrate", "api", "worker", "scheduler", "web"}


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    data = yaml.safe_load(COMPOSE_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_compose_defines_required_services(compose: dict[str, Any]) -> None:
    services = compose["services"]
    assert set(services) == EXPECTED_SERVICES
    assert services["db"]["image"] == "postgres:16-alpine"
    assert services["redis"]["image"] == "redis:7-alpine"


def test_backend_roles_share_one_image_and_web_builds_separately(
    compose: dict[str, Any],
) -> None:
    services = compose["services"]
    for name in ("migrate", "api", "worker", "scheduler"):
        build = services[name]["build"]
        assert build["dockerfile"] == "infrastructure/docker/backend.Dockerfile"
        assert services[name]["image"] == "scholarai-backend:local"
    assert services["web"]["build"]["dockerfile"] == "infrastructure/docker/web.Dockerfile"
    assert services["web"]["image"] == "scholarai-web:local"


def test_only_localhost_ports_are_published_and_workers_have_none(
    compose: dict[str, Any],
) -> None:
    services = compose["services"]
    published = {
        name: service.get("ports", []) for name, service in services.items() if service.get("ports")
    }
    assert set(published) == {"db", "redis", "api", "web"}
    for name, ports in published.items():
        assert len(ports) == 1, name
        assert ports[0].startswith("127.0.0.1:"), ports[0]
    assert "ports" not in services["worker"]
    assert "ports" not in services["scheduler"]
    assert "ports" not in services["migrate"]


def test_persistent_named_volumes_and_no_source_code_bind_mounts(
    compose: dict[str, Any],
) -> None:
    volumes = compose["volumes"]
    assert set(volumes) == {"pgdata", "redisdata"}
    services = compose["services"]
    assert "pgdata:/var/lib/postgresql/data" in services["db"]["volumes"]
    assert "redisdata:/data" in services["redis"]["volumes"]

    for name, service in services.items():
        for mount in service.get("volumes", []):
            source = str(mount).split(":", 1)[0]
            if source.startswith("."):
                # Only read-only SQL init scripts may be bind-mounted.
                assert source.endswith(".sql"), (name, mount)
                assert mount.endswith(":ro"), (name, mount)
                assert source.startswith("./infrastructure/docker/postgres/"), (name, mount)


def test_healthchecks_and_dependency_conditions(compose: dict[str, Any]) -> None:
    services = compose["services"]
    for name in ("db", "redis", "api", "web"):
        assert services[name]["healthcheck"]["test"], name
    for name in ("worker", "scheduler", "migrate"):
        assert services[name]["healthcheck"]["disable"] is True, name

    assert services["db"]["healthcheck"]["test"][0] == "CMD-SHELL"
    assert "pg_isready" in services["db"]["healthcheck"]["test"][1]
    assert services["redis"]["healthcheck"]["test"] == ["CMD", "redis-cli", "ping"]

    for name in ("api", "worker", "scheduler"):
        deps = services[name]["depends_on"]
        assert deps["db"]["condition"] == "service_healthy"
        assert deps["redis"]["condition"] == "service_healthy"
        assert deps["migrate"]["condition"] == "service_completed_successfully"
    assert services["migrate"]["depends_on"]["db"]["condition"] == "service_healthy"
    assert services["web"]["depends_on"]["api"]["condition"] == "service_healthy"


def test_redis_durability_and_noeviction_configuration(compose: dict[str, Any]) -> None:
    command = compose["services"]["redis"]["command"]
    assert "--appendonly" in command
    assert command[command.index("--appendonly") + 1] == "yes"
    assert "--maxmemory-policy" in command
    assert command[command.index("--maxmemory-policy") + 1] == "noeviction"


def test_postgres_init_creates_non_bypassrls_app_role() -> None:
    sql = INIT_ROLE_SQL.read_text(encoding="utf-8")
    assert "NOBYPASSRLS" in sql
    assert "NOSUPERUSER" in sql
    assert "POSTGRES_APP_USER" in sql
    compose_text = COMPOSE_PATH.read_text(encoding="utf-8")
    assert "init-app-role.sql:/docker-entrypoint-initdb.d/10-init-app-role.sql:ro" in compose_text
    assert "DATABASE_APP_ROLE_URL" in compose_text


def test_no_secrets_committed_in_compose_or_dockerfiles() -> None:
    files = [COMPOSE_PATH, BACKEND_DOCKERFILE, WEB_DOCKERFILE, INIT_ROLE_SQL]
    forbidden = ("-----BEGIN", "ghp_", "sk-live", "AKIA")
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert "env_file" not in text, path
        assert "COPY .env" not in text, path
        assert "COPY . ." not in text, path
        for marker in forbidden:
            assert marker not in text, (path, marker)
    # Any credential value in Compose must be a clearly labelled local placeholder.
    for path in (COMPOSE_PATH, BACKEND_DOCKERFILE, WEB_DOCKERFILE):
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if (
                "PASSWORD" in line
                and "=" in line
                and not stripped.startswith("#")
                and "local-dev-only" not in line
            ):
                pytest.fail(f"unlabelled credential line in {path}: {line}")
    assert "local-dev-only-not-a-secret" not in INIT_ROLE_SQL.read_text(encoding="utf-8")


def test_dockerfiles_are_multi_stage_pinned_and_non_root() -> None:
    for path in (BACKEND_DOCKERFILE, WEB_DOCKERFILE):
        text = path.read_text(encoding="utf-8")
        stages = [line for line in text.splitlines() if line.startswith("FROM ")]
        assert len(stages) >= 2, path
        assert all(":latest" not in line for line in stages), path
        assert "USER 10001:10001" in text, path
        assert "HEALTHCHECK" in text, path
    backend = BACKEND_DOCKERFILE.read_text(encoding="utf-8")
    assert "FROM python:3.13-slim" in backend
    assert "COPY . ." not in backend
    web = WEB_DOCKERFILE.read_text(encoding="utf-8")
    assert "FROM node:20-alpine" in web
    assert "npm ci" in web
    assert "NEXT_PUBLIC_API_BASE_URL" in web


def test_dockerignore_excludes_env_git_and_local_artifacts() -> None:
    patterns = set(DOCKERIGNORE.read_text(encoding="utf-8").splitlines())
    for required in (".git", ".venv", ".env", ".env.*", "!.env.example"):
        assert required in patterns, required
    assert "apps/web/node_modules" in patterns
    assert "apps/web/.next" in patterns


def test_legacy_infra_directory_removed() -> None:
    assert not (REPO_ROOT / "infra").exists()
