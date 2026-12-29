# PlatformForge handoff (Phase 2)

## Portfolio identity

| Field | Value |
|---|---|
| Project ID (global) | **108** |
| Category Project No. | **Cloud & DevOps 07** |
| Worksheet / Excel table | `Cloud & DevOps` / `CloudDevOps` |
| Folder | `Cloud_DevOps_projects/108_PlatformForge` |
| ZIP backup | `Cloud_DevOps_projects/108_PlatformForge.zip` |
| Tracker row | row 12, table `A5:Y12`, status `In Progress` |

## Final architecture

Backstage portal → Platform API (FastAPI, PostgreSQL) → provisioning worker → OpenTofu /
Terraform + Ansible + Vault → Kubernetes. Deploy, promote and roll back are Git commits that
Argo CD applies with one shared Helm chart. The API reads Argo CD and the cluster
(read-only) for status. Keycloak issues the tokens; the API enforces roles and teams.
Details and diagrams: `ARCHITECTURE.md`.

## Before first use

- The copy tool cannot write `.github` folders or `mkdocs.yml`. Run the commands in
  `github-workflows-to-place/README.md`; three template tests fail without them.
- Restore `portal/.yarnrc.yml` if it is missing (`portal/README.md`).
- Phase 1 delivered without the FastAPI template's `template.yaml`,
  `template.manifest.yaml` and skeleton test. Phase 2 re-created them.

## Verification (2026-12-22, Linux sandbox)

| Check | Result |
|---|---|
| Backend tests on PostgreSQL 16 | PASS (83) |
| Ruff | PASS |
| Portal type check, lint, Prettier, unit tests (8), production build | PASS |
| Generated Node and FastAPI projects' own tests | PASS |
| `tofu fmt`, `tofu validate` (wired modules), real plan and apply | PASS |
| Helm lint, template, server-side dry run for three tiers | PASS |
| Keycloak authorisation-code sign-in, portal and script | PASS |
| Role, team, self-approval and plan-hash refusals | PASS |
| Provisioning dev, staging, production, with approvals | PASS |
| Failure: conflicting namespace, three attempts, then retry succeeds | PASS |
| Argo CD: Git commit deploys, promote, rollback, drift shown | PASS |
| `scripts/e2e_live.py` on a new application | PASS |
| Pod Security, quota and network policy refusals | PASS |
| `platform-reader` cannot read Secrets or write | PASS |
| Vault: per-app Kubernetes-auth role, other tier refused | PASS |
| Prometheus config and rules check, live scrape, dashboard queries | PASS |
| Portal in Chromium: overview, templates, apps, requests, teams, audit, catalog | PASS |
| `pip-audit` backend | no known vulnerabilities |
| `yarn npm audit` portal | 2 critical, 37 high, 38 moderate, 1 low (transitive) |

**Stand-ins used**, because the originals could not be downloaded: k3s for kind/minikube,
OpenTofu for Terraform, OpenBao for Vault. Argo CD ran as host processes rather than being
installed in the cluster. Test images were assembled without Docker from the local Node
runtime and the generated source. Metrics, sync status and usage in the screenshots are
real readings from that run; application names and users are demo data.

## NOT RUN

| Item | Why |
|---|---|
| kind or minikube; Argo CD in-cluster install | images and downloads blocked |
| HashiCorp Terraform and Vault binaries | downloads blocked |
| Vault Agent injector and secret files in a pod | no injector image |
| Project Dockerfiles, image scan, `docker compose up` | no Docker |
| Grafana server and dashboard rendering | no Grafana binary |
| Alerts actually firing | rules checked, no alert triggered |
| GitHub Actions workflows | not pushed to GitHub |
| Backstage `/create` publish to GitHub | no token |
| `cloud-registry` (AWS) module, any cloud | deliberately unused, would cost money |
| Checkov and `docker compose config` | not re-run since Phase 1 |

## Operating

`docs/DEPLOYMENT.md` (full stack), `docs/LOCAL_DEVELOPMENT.md` (no cluster),
`docs/TROUBLESHOOTING.md`.

## Known limitations

- No environment destroy workflow; a partly applied environment is cleaned up by hand.
- The platform deploys images but does not build them.
- No Git webhook is configured, so a change can take about three minutes to deploy.
- Portal catalog permissions are allow-all; the API still enforces team access.
- Templates are managed as files; there is no policy or template editing screen.
- The backend needs Linux, macOS or WSL2 (`fcntl`).
- Terraform state is local files; use a remote backend for shared use.
- See `SECURITY.md` for security limits.

## Tracker

Status stays `In Progress` until the NOT RUN items that matter to you pass. Noticed, not
changed: several existing Project IDs on the `Cloud & DevOps` sheet are stored as text.
