"""Configuration, read only from PF_* environment variables (no secrets in source)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PF_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://platformforge@localhost:5432/platformforge"

    # OIDC (Keycloak). The API only verifies tokens; it never sees passwords.
    oidc_issuer: str = "http://localhost:8080/realms/platformforge"
    oidc_audience: str = "platformforge-api"
    oidc_jwks_url: str | None = None

    cors_origins: list[str] = ["http://localhost:3000"]

    templates_dir: Path = REPO_ROOT / "templates"
    chart_dir: Path = REPO_ROOT / "deploy" / "charts" / "platform-app"
    workspace_dir: Path = REPO_ROOT / ".data" / "workspace"
    gitops_repo_dir: Path = REPO_ROOT / ".data" / "gitops"

    # "dry-run" records the intended resources and changes nothing.
    executor: str = "dry-run"
    terraform_bin: str = "terraform"
    terraform_module_dir: Path = REPO_ROOT / "infra" / "terraform" / "environments" / "application"
    terraform_state_dir: Path = REPO_ROOT / ".data" / "tfstate"
    ansible_bin: str = "ansible-playbook"
    ansible_playbook: Path = REPO_ROOT / "infra" / "ansible" / "configure-environment.yml"
    kube_context: str = "kind-platformforge"

    # Where application images are published; the chart pulls "<registry>/<application>".
    image_registry: str = "ghcr.io/example-org"
    # When set, every desired-state commit is pushed here for Argo CD to read.
    gitops_remote_url: str | None = None
    # Kubeconfig the Terraform provider uses, and a read-only API view for the portal.
    kube_config_path: str = "~/.kube/config"
    kube_api_url: str | None = None
    kube_api_token: str | None = None
    kube_ca_file: Path | None = None

    argocd_url: str | None = None
    argocd_ca_file: Path | None = None
    argocd_token: str | None = None
    vault_addr: str | None = None
    vault_token: str | None = None

    max_attempts: int = 3
    lease_seconds: int = 900
    retry_backoff_seconds: int = 10


@lru_cache
def get_settings() -> Settings:
    return Settings()
