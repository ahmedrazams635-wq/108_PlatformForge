"""Argo CD and Vault adapters. An unconfigured or failing integration is reported
as unavailable; status is never invented."""

import ssl

import httpx

from app.core.config import Settings
from app.core.errors import Unavailable


class ArgoCD:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self.url = settings.argocd_url
        self.token = settings.argocd_token
        self.ca_file = settings.argocd_ca_file
        self.transport = transport

    def _client(self) -> httpx.Client:
        verify = ssl.create_default_context(cafile=str(self.ca_file)) if self.ca_file else True
        return httpx.Client(
            base_url=self.url,
            timeout=5,
            transport=self.transport,
            verify=verify,
            headers={"Authorization": f"Bearer {self.token}"},
        )

    def reachable(self) -> str:
        if not (self.url and self.token):
            return "not configured"
        try:
            with self._client() as client:
                client.get("/api/version").raise_for_status()
        except (httpx.HTTPError, OSError):
            return "unreachable"
        return "ok"

    def status(self, application: str) -> dict:
        if not (self.url and self.token):
            return {"available": False, "reason": "Argo CD is not configured"}
        try:
            with self._client() as client:
                response = client.get(f"/api/v1/applications/{application}")
                if response.status_code in (403, 404):
                    return {"available": False, "reason": "application is not registered"}
                status = response.raise_for_status().json()["status"]
        except (httpx.HTTPError, KeyError, ValueError, OSError):
            return {"available": False, "reason": "Argo CD could not be queried"}
        sync = status.get("sync", {})
        return {
            "available": True,
            "sync": sync.get("status", "Unknown"),
            "health": status.get("health", {}).get("status", "Unknown"),
            # A multi-source application reports one revision per source.
            "revision": sync.get("revision") or (sync.get("revisions") or [None])[-1],
            "operation": status.get("operationState", {}).get("phase"),
            "message": next(
                (c.get("message") for c in status.get("conditions", [])),
                status.get("operationState", {}).get("message"),
            ),
            "history": [
                {
                    "id": h.get("id"),
                    "revision": h.get("revision") or (h.get("revisions") or [None])[-1],
                    "deployed_at": h.get("deployedAt"),
                }
                for h in reversed(status.get("history", [])[-10:])
            ],
            "drifted": [
                f"{r.get('kind')}/{r.get('name')}"
                for r in status.get("resources", [])
                if r.get("status") == "OutOfSync"
            ],
        }


def secret_path(app: str, tier: str) -> str:
    return f"secret/data/apps/{app}/{tier}"


def vault_policy(app: str, tier: str) -> str:
    """Least privilege: one application in one environment may only read its own path."""
    return f'path "{secret_path(app, tier)}/*" {{\n  capabilities = ["read"]\n}}\n'


class Vault:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self.addr = settings.vault_addr
        self.token = settings.vault_token
        self.transport = transport

    @property
    def configured(self) -> bool:
        return bool(self.addr and self.token)

    def reachable(self) -> str:
        if not self.configured:
            return "not configured"
        try:
            with httpx.Client(base_url=self.addr, timeout=3, transport=self.transport) as client:
                client.get("/v1/sys/health").raise_for_status()
        except httpx.HTTPError:
            return "unreachable"
        return "ok"

    def ensure_access(self, app: str, tier: str, namespace: str) -> None:
        """Create the policy and the Kubernetes-auth role bound to one service account."""
        name = f"{app}-{tier}"
        try:
            with httpx.Client(
                base_url=self.addr,
                timeout=10,
                transport=self.transport,
                headers={"X-Vault-Token": self.token},
            ) as client:
                client.put(
                    f"/v1/sys/policies/acl/{name}", json={"policy": vault_policy(app, tier)}
                ).raise_for_status()
                client.post(
                    f"/v1/auth/kubernetes/role/{name}",
                    json={
                        "bound_service_account_names": [app],
                        "bound_service_account_namespaces": [namespace],
                        "token_policies": [name],
                        "token_ttl": "1h",
                    },
                ).raise_for_status()
        except httpx.HTTPError as exc:
            raise Unavailable(f"Vault configuration failed: {type(exc).__name__}") from exc
