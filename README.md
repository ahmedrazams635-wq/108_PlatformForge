# PlatformForge — Enterprise Internal Developer Platform

A self-service platform where development teams create applications from approved
templates, request environments, and deploy through Git, while platform engineers keep
control of standards, approvals and audit.

**Status: Phase 2.** The whole path, from the developer portal through approval, OpenTofu
provisioning, Argo CD deployment and cluster visibility, was run against live services on a
single-node k3s cluster on 2026-12-22. It has **not** been run on kind or minikube, with the
HashiCorp Terraform or Vault binaries, or in any cloud. `HANDOFF.md` lists what was and was
not verified.

![Application page](docs/images/application.png)

## What you can do

- Sign in to a customised Backstage portal through Keycloak (OIDC).
- Browse approved templates and create a FastAPI, Node.js or static frontend application.
- Request development, staging and production environments. Staging needs a team lead's
  approval; production also needs a platform administrator to review the exact plan.
- Deploy to development, promote to staging and production, and roll back. Each action is
  a Git commit that Argo CD applies.
- See pods, quota, autoscaler, measured usage, sync status, health and drift per environment.
- Follow provisioning logs and history, failed operations and the audit trail.

## Stack

| Area | Technology | Run during verification |
|---|---|---|
| API and worker | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 | same |
| Portal | Backstage 1.58 (new frontend system), Node | Node 22 (project targets 24) |
| Identity | Keycloak 26.0 | 26.0.8, `start-dev` |
| IaC | Terraform >= 1.9, kubernetes provider ~> 2.35 | **OpenTofu** 1.9.0, provider 2.35.1 |
| Configuration | Ansible | ansible-core |
| Kubernetes | kind or minikube | **k3s** 1.31.4 |
| Delivery | Helm, Argo CD ApplicationSet | Helm 3.16.1, Argo CD 2.13.3 |
| Secrets | HashiCorp Vault | **OpenBao** 2.1.0 (API-compatible fork) |
| Metrics | Prometheus, Grafana | Prometheus 3.1.0; Grafana not run |

## Layout

    backend/          FastAPI API, provisioning worker, migrations, tests
    portal/           Backstage app with the PlatformForge plugin
    templates/        software templates (shared by the API and Backstage)
    deploy/charts/    standard Helm chart for every application
    infra/terraform/  modules and the root module the worker runs
    infra/ansible/    post-provisioning configuration
    gitops/           Argo CD project and ApplicationSet
    platform/         kind, Keycloak, Vault, reader RBAC, Prometheus, Grafana configuration
    scripts/          dev identity provider, demo, Keycloak users, live end-to-end check
    docs/             guides

## Start here

- `docs/LOCAL_DEVELOPMENT.md`: API, worker and portal with no cluster (dry run).
- `docs/DEPLOYMENT.md`: the full stack on a local Kubernetes cluster.

See also `ARCHITECTURE.md`, `SECURITY.md`, `docs/INFRASTRUCTURE.md`, `docs/API.md` and
`docs/TROUBLESHOOTING.md`.

| Overview | Templates |
|---|---|
| ![Overview](docs/images/overview.png) | ![Templates](docs/images/templates.png) |

Screenshots were taken from the verification run; all names and data in them are demo data.
