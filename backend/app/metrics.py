"""Prometheus metrics computed from the database at scrape time."""

from prometheus_client import CollectorRegistry, Counter, generate_latest
from prometheus_client.core import GaugeMetricFamily
from sqlalchemy import func, select

from app.core.db import session_factory
from app.models import Deployment, Environment, ProvisioningRequest, now

registry = CollectorRegistry()
HTTP = Counter(
    "platformforge_http_requests", "HTTP requests", ["method", "status"], registry=registry
)


class DatabaseCollector:
    def collect(self):
        with session_factory()() as db:
            requests = GaugeMetricFamily(
                "platformforge_provisioning_requests", "Requests by status", labels=["status"]
            )
            for status, count in db.execute(
                select(ProvisioningRequest.status, func.count()).group_by(
                    ProvisioningRequest.status
                )
            ):
                requests.add_metric([status], count)
            envs = GaugeMetricFamily(
                "platformforge_environments", "Environments", labels=["tier", "status"]
            )
            for tier, status, count in db.execute(
                select(Environment.tier, Environment.status, func.count()).group_by(
                    Environment.tier, Environment.status
                )
            ):
                envs.add_metric([tier, status], count)
            deployments = GaugeMetricFamily(
                "platformforge_deployments", "Desired-state changes recorded", labels=["kind"]
            )
            for kind, count in db.execute(
                select(Deployment.kind, func.count()).group_by(Deployment.kind)
            ):
                deployments.add_metric([kind], count)
            oldest = db.scalar(
                select(func.min(ProvisioningRequest.not_before)).where(
                    ProvisioningRequest.status == "queued"
                )
            )
            waiting = GaugeMetricFamily(
                "platformforge_queue_oldest_seconds", "Age of the oldest runnable queued request"
            )
            waiting.add_metric([], max((now() - oldest).total_seconds(), 0) if oldest else 0)
        yield requests
        yield envs
        yield deployments
        yield waiting


registry.register(DatabaseCollector())


def render() -> bytes:
    return generate_latest(registry)
