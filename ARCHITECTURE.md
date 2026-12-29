# Architecture

## 1. Overall platform

```mermaid
flowchart LR
  U[Developer / platform engineer] --> P[Backstage portal]
  P -->|OIDC sign-in| K[Keycloak]
  P -->|bearer token| A[Platform API]
  A --> DB[(PostgreSQL)]
  W[Provisioning worker] --> DB
  W --> T[Terraform] --> C[Kubernetes]
  W --> N[Ansible]
  W --> V[Vault]
  A --> G[(GitOps repository)]
  R[Argo CD] -->|watches| G
  R -->|syncs| C
  A -->|read status| R
  A -->|read-only| C
  M[Prometheus] -->|/metrics| A
  M --> F[Grafana]
```

| Component | Owns | Must not |
|---|---|---|
| Portal | presentation, catalog, docs | make authorisation decisions |
| API | authn/z, records, approvals, desired state | change infrastructure directly |
| Worker | running fixed executors for queued requests | accept input from users |
| Terraform | namespace, quota, limits, RBAC, network policy | manage workloads |
| Helm + Argo CD | workloads inside those namespaces | manage quotas or RBAC |

## 2. Developer to provisioning

```mermaid
sequenceDiagram
  actor D as Developer
  actor L as Team lead
  actor X as Platform admin
  participant A as API
  participant Q as PostgreSQL
  participant W as Worker
  D->>A: request environment
  A->>Q: request (queued or pending_approval)
  A-->>D: 202 Accepted
  L->>A: approve (staging, production)
  W->>Q: claim with FOR UPDATE SKIP LOCKED
  W->>W: plan, then policy check
  alt production
    W->>Q: awaiting_plan_review
    X->>A: approve plan_hash
    W->>Q: claim again
  end
  W->>W: apply saved plan, configure, Vault access
  W->>Q: succeeded, or retry, or failed
```

States: `pending_approval → queued → planning → [awaiting_plan_review → queued] → applying →
configuring → succeeded`, with `rejected`, `cancelled` and `failed`. Every transition is
checked against one table (`services/provisioning.py`) and logged.

Failure handling:

- Transient errors are retried with exponential backoff, up to `PF_MAX_ATTEMPTS`.
- Policy violations and configuration errors fail at once.
- A dead worker's lease expires (`PF_LEASE_SECONDS`) and another worker recovers the job.
- A unique partial index allows one live request per environment.
- A retry after an apply error re-plans, so production needs a fresh plan review.
- A partly applied environment is not destroyed automatically.

## 3. GitOps deployment

```mermaid
flowchart LR
  D[deploy / promote / rollback] --> A[API] -->|commit values.yaml| G[(GitOps repo)]
  G --> S[ApplicationSet] --> App[Argo CD Application]
  H[Shared Helm chart] --> App --> C[Namespace]
  App -->|sync, health, drift| A
```

Development takes a new image tag; staging and production can only receive the tag running
in the tier below. Rollback commits an earlier image tag again, so history is never
rewritten. A deployment record means "committed to Git", **not** "running": running state
comes only from Argo CD and the cluster, and is shown as unavailable when they are not
connected.

Each commit is pushed to `PF_GITOPS_REMOTE_URL`. If the push fails the API answers 503 and
keeps the commit; repeating the action pushes it without creating a second deployment.

A Git change becomes a deployment like this: the API commits
`apps/<name>/<tier>/values.yaml`; the ApplicationSet turns each such file into an Argo CD
Application; Argo CD polls Git (every three minutes by default, sooner with a webhook),
renders the shared chart with that file and syncs the namespace.

## 4. Authentication and authorisation

```mermaid
sequenceDiagram
  participant B as Browser
  participant P as Portal backend
  participant K as Keycloak
  participant A as API
  B->>P: sign in
  P->>K: authorisation code flow
  K-->>B: access token (aud platformforge-api, roles, groups)
  B->>A: Bearer token
  A->>K: fetch signing keys (cached)
  A->>A: verify RS256, issuer, audience, expiry
  A->>A: role and team checks
```

| Action | developer | team-lead | platform-admin |
|---|---|---|---|
| Create app, request environment (own team) | yes | yes | any team |
| Deploy or promote to dev/staging | yes | yes | yes |
| Deploy to production, add production secret reference | no | own team | yes |
| Approve staging or production request (not own) | no | own team | yes |
| Review production plan (not own) | no | no | yes |
| Create teams, list users | no | no | yes |

Objects of other teams answer 404. Keycloak is the source of truth for users, roles and
membership; the API mirrors them on each request for display.

## 5. Kubernetes environment

```mermaid
flowchart TB
  subgraph NS[Namespace app-tier, Pod Security restricted]
    Q[ResourceQuota + LimitRange]
    NP[default-deny + DNS, same-namespace, Vault]
    RB[team-viewer Role and binding]
    SA[ServiceAccount] --> DP[Deployment: probes, hardened] --> SV[Service]
    CM[ConfigMap] --> DP
    HPA[HPA, production] --> DP
  end
  I[Namespaces labelled platformforge.io/ingress] --> SV
```

## Design decisions

- **Visibility is read-only.** The API reads the cluster with the `platform-reader` service
  account (`platform/kubernetes/`), which cannot write or read Secrets. Usage comes from
  metrics-server; reserved quota is reported separately and never presented as usage.
- **PostgreSQL as the job queue.** Records and queue change in one transaction; no broker.
- **One skeleton, two engines.** The API renders templates for platform-created apps.
  Backstage software templates use the same files to publish to GitHub (needs a token; not
  run). Only the platform path registers the app for environments and deployments.
- **Portal calls the API with the user's own token**, so there is no all-powerful service
  account between them.
- **Argo CD `selfHeal` is off** so drift is visible.
