"""Desired state lives in a Git repository that Argo CD watches.

The platform only ever commits files there; it never applies workloads to a cluster.
"""

import fcntl
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path

import yaml

from app.core.errors import Conflict, NotFound, Unavailable

TAG_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
SIZES = {
    "small": {"cpu": "100m", "memory": "128Mi", "cpuLimit": "500m", "memoryLimit": "256Mi"},
    "medium": {"cpu": "250m", "memory": "256Mi", "cpuLimit": "1", "memoryLimit": "512Mi"},
    "large": {"cpu": "500m", "memory": "512Mi", "cpuLimit": "2", "memoryLimit": "1Gi"},
}


def desired_state(
    app: str,
    team: str,
    tier: str,
    size: str,
    port: int,
    namespace: str,
    image_tag: str,
    secret_refs: list[str],
    registry: str = "ghcr.io/example-org",
) -> dict:
    resources = SIZES[size]
    replicas = 2 if tier == "production" else 1
    return {
        "app": {"name": app, "team": team, "environment": tier, "namespace": namespace},
        "image": {"repository": f"{registry}/{app}", "tag": image_tag},
        "service": {"port": port},
        "replicaCount": replicas,
        "autoscaling": {
            "enabled": tier == "production",
            "minReplicas": replicas,
            "maxReplicas": 6,
            "targetCPUUtilizationPercentage": 70,
        },
        "resources": {
            "requests": {"cpu": resources["cpu"], "memory": resources["memory"]},
            "limits": {"cpu": resources["cpuLimit"], "memory": resources["memoryLimit"]},
        },
        "config": {"APP_ENVIRONMENT": tier},
        "secretRefs": secret_refs,
    }


class GitOpsRepository:
    def __init__(self, root: Path, remote_url: str | None = None):
        self.root = root
        self.remote_url = remote_url

    def _push(self) -> None:
        if not self.remote_url:
            return
        try:
            self._git("push", "-q", self.remote_url, "HEAD:refs/heads/main")
        except (Conflict, subprocess.TimeoutExpired) as exc:
            # The commit is kept locally; repeating the action pushes it without a new commit.
            raise Unavailable("the GitOps remote rejected the push; try the action again") from exc

    def _git(self, *args: str) -> str:
        # Argument vector only; no shell is ever involved.
        result = subprocess.run(
            ["git", "-C", str(self.root), *args],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if result.returncode != 0:
            raise Conflict(f"git {args[0]} failed: {result.stderr.strip()[:300]}")
        return result.stdout.strip()

    @contextmanager
    def _locked(self):
        self.root.mkdir(parents=True, exist_ok=True)
        with open(self.root.parent / f".{self.root.name}.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if not (self.root / ".git").exists():
                self._git("init", "-q", "-b", "main")
                self._git("config", "user.name", "PlatformForge")
                self._git("config", "user.email", "platform@platformforge.invalid")
            yield

    @staticmethod
    def values_path(app: str, tier: str) -> str:
        return f"apps/{app}/{tier}/values.yaml"

    def read(self, app: str, tier: str, revision: str | None = None) -> dict:
        path = self.values_path(app, tier)
        if revision:
            return yaml.safe_load(self._git("show", f"{revision}:{path}"))
        file = self.root / path
        if not file.exists():
            raise NotFound(f"no desired state for {app}/{tier}")
        return yaml.safe_load(file.read_text())

    def write(self, app: str, tier: str, state: dict, message: str) -> str:
        path = self.values_path(app, tier)
        with self._locked():
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(yaml.safe_dump(state, sort_keys=False))
            self._git("add", "--", path)
            if self._git("status", "--porcelain", "--", path):
                self._git("commit", "-q", "-m", message, "--", path)
            revision = self._git("log", "-1", "--format=%H", "--", path)
            self._push()
            return revision

    def history(self, app: str, tier: str, limit: int = 20) -> list[dict]:
        if not (self.root / ".git").exists():
            return []
        out = self._git(
            "log", f"-{limit}", "--format=%H%x1f%cI%x1f%s", "--", self.values_path(app, tier)
        )
        return [
            dict(zip(("revision", "committed_at", "message"), line.split("\x1f"), strict=True))
            for line in out.splitlines()
        ]
