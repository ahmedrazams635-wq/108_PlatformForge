"""Read-only view of what is actually running.

The platform never changes workloads through this adapter; it only issues GET requests with
a token bound to `platform/kubernetes/platform-reader.yaml`, which cannot read Secrets.
"""

import ssl

import httpx

from app.core.config import Settings

_MEMORY = {"Ki": 1 / 1024, "Mi": 1, "Gi": 1024, "K": 1000 / 1048576, "M": 1e6 / 1048576}
_CPU = {"n": 1e-6, "u": 1e-3, "m": 1}


def cpu_millicores(value: str) -> float:
    if value[-1] in _CPU:
        return float(value[:-1]) * _CPU[value[-1]]
    return float(value) * 1000


def memory_mib(value: str) -> float:
    for suffix in ("Ki", "Mi", "Gi", "K", "M"):
        if value.endswith(suffix):
            return float(value.removesuffix(suffix)) * _MEMORY[suffix]
    return float(value) / 1048576


class KubernetesReader:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self.url = settings.kube_api_url
        self.token = settings.kube_api_token
        self.ca_file = settings.kube_ca_file
        self.transport = transport

    @property
    def configured(self) -> bool:
        return bool(self.url and self.token)

    def _client(self) -> httpx.Client:
        verify = ssl.create_default_context(cafile=str(self.ca_file)) if self.ca_file else True
        return httpx.Client(
            base_url=self.url,
            timeout=5,
            transport=self.transport,
            verify=verify,
            trust_env=False,
            headers={"Authorization": f"Bearer {self.token}"},
        )

    def reachable(self) -> str:
        if not self.configured:
            return "not configured"
        try:
            with self._client() as client:
                client.get("/version").raise_for_status()
        except (httpx.HTTPError, OSError):
            return "unreachable"
        return "ok"

    def usage(self, client: httpx.Client, namespace: str) -> dict:
        """Measured consumption from metrics-server; absent is reported, never zero-filled."""
        try:
            response = client.get(f"/apis/metrics.k8s.io/v1beta1/namespaces/{namespace}/pods")
            items = response.raise_for_status().json()["items"]
        except (httpx.HTTPError, KeyError, ValueError):
            return {"available": False, "reason": "metrics-server could not be queried"}
        containers = [c["usage"] for pod in items for c in pod["containers"]]
        if not containers:
            return {"available": False, "reason": "no pod metrics have been collected yet"}
        return {
            "available": True,
            "cpu_millicores": round(sum(cpu_millicores(c["cpu"]) for c in containers), 1),
            "memory_mib": round(sum(memory_mib(c["memory"]) for c in containers), 1),
        }

    def namespace(self, namespace: str) -> dict:
        if not self.configured:
            return {"available": False, "reason": "no cluster is connected"}
        core = f"/api/v1/namespaces/{namespace}"
        try:
            with self._client() as client:

                def items(path: str) -> list:
                    return client.get(path).raise_for_status().json()["items"]

                if client.get(core).status_code == 404:
                    return {"available": False, "reason": "the namespace does not exist"}
                deployments = items(f"/apis/apps/v1/namespaces/{namespace}/deployments")
                pods = items(f"{core}/pods")
                quotas = items(f"{core}/resourcequotas")
                scalers = items(
                    f"/apis/autoscaling/v2/namespaces/{namespace}/horizontalpodautoscalers"
                )
                usage = self.usage(client, namespace)
        except (httpx.HTTPError, KeyError, ValueError, OSError):
            return {"available": False, "reason": "the cluster could not be queried"}
        return {
            "available": True,
            "deployments": [
                {
                    "name": d["metadata"]["name"],
                    "desired": d["spec"].get("replicas", 0),
                    "ready": d.get("status", {}).get("readyReplicas", 0),
                    "image": d["spec"]["template"]["spec"]["containers"][0]["image"],
                }
                for d in deployments
            ],
            "pods": [
                {
                    "name": p["metadata"]["name"],
                    "phase": p.get("status", {}).get("phase", "Unknown"),
                    "ready": all(
                        c.get("ready") for c in p.get("status", {}).get("containerStatuses", [])
                    )
                    and bool(p.get("status", {}).get("containerStatuses")),
                    "restarts": sum(
                        c.get("restartCount", 0)
                        for c in p.get("status", {}).get("containerStatuses", [])
                    ),
                }
                for p in pods
            ],
            "quota": [
                {"hard": q.get("status", {}).get("hard", {}), "used": q["status"].get("used", {})}
                for q in quotas
                if "status" in q
            ],
            "autoscalers": [
                {
                    "name": s["metadata"]["name"],
                    "min": s["spec"].get("minReplicas", 1),
                    "max": s["spec"]["maxReplicas"],
                    "current": s.get("status", {}).get("currentReplicas", 0),
                }
                for s in scalers
            ],
            "usage": usage,
        }
