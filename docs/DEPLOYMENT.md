# Deployment guide: the full stack on a local cluster

The steps below were verified on **k3s** with OpenTofu and OpenBao, with Argo CD running as
host processes. The **kind**, **minikube** and Argo CD install commands were **not run**.

## 1. Cluster

```sh
kind create cluster --config platform/kind/cluster.yaml     # context kind-platformforge
# or: minikube start --cni=calico --addons=metrics-server
```

Network policies are only enforced by a CNI that supports them. Usage figures and the
autoscaler need metrics-server.

```sh
kubectl apply -f platform/kubernetes/platform-reader.yaml
```

## 2. Argo CD and Git

1. Install Argo CD from its official manifest or chart.
2. Push this repository and an empty GitOps repository to a Git server. Replace
   `example-org` URLs in `gitops/argocd/*.yaml`.
3. `kubectl apply -n argocd -f gitops/argocd/`
4. Create a read-only account for the platform: add `accounts.platformforge: apiKey` to
   `argocd-cm`, allow `applications, get, */*` in `argocd-rbac-cm`, then
   `argocd account generate-token --account platformforge`.

## 3. Vault

Install Vault with the agent injector, then:

```sh
vault auth enable kubernetes
vault write auth/kubernetes/config kubernetes_host=https://kubernetes.default.svc
vault policy write platform-provisioner platform/vault/platform-provisioner.hcl
vault token create -policy=platform-provisioner
```

## 4. Keycloak

`docker compose up keycloak` (or any Keycloak 26) imports the `platformforge` realm, which
has no users. For local demo users, export `KC_BOOTSTRAP_ADMIN_PASSWORD` (the admin
password) and `DEMO_PASSWORD`, then run `python scripts/keycloak_users.py`.

## 5. Platform

The worker needs `terraform` (or `tofu`), `ansible-playbook`, `git` and a kubeconfig, so
run it on a host rather than in the Compose container.

| Variable | Meaning |
|---|---|
| `PF_DATABASE_URL` | PostgreSQL URL |
| `PF_OIDC_ISSUER` | must equal the token's `iss` |
| `PF_EXECUTOR` | `terraform` (default `dry-run`) |
| `PF_TERRAFORM_BIN`, `PF_ANSIBLE_BIN` | tool paths |
| `PF_KUBE_CONTEXT`, `PF_KUBE_CONFIG_PATH` | cluster to provision |
| `PF_GITOPS_REMOTE_URL` | repository Argo CD reads; the host needs push access |
| `PF_IMAGE_REGISTRY` | images are `<registry>/<application>:<tag>` |
| `PF_KUBE_API_URL`, `PF_KUBE_API_TOKEN`, `PF_KUBE_CA_FILE` | read-only cluster view |
| `PF_ARGOCD_URL`, `PF_ARGOCD_TOKEN`, `PF_ARGOCD_CA_FILE` | sync status |
| `PF_VAULT_ADDR`, `PF_VAULT_TOKEN` | per-application policies and roles |

```sh
kubectl create token platform-reader -n platformforge-system --duration=8h   # PF_KUBE_API_TOKEN
cd backend && alembic upgrade head
uvicorn app.main:app --port 8000 &
python -m app.worker &
```

Then start the portal (`docs/LOCAL_DEVELOPMENT.md`), with
`AUTH_OIDC_METADATA_URL` pointing at Keycloak.

## 6. Images

The platform deploys images; it does not build them. Build each generated project with its
Dockerfile, then push it to `PF_IMAGE_REGISTRY` or load it into the cluster
(`kind load docker-image`, `minikube image load`).

## 7. Check

```sh
export DEMO_PASSWORD=... PORTAL_CLIENT_SECRET=...
python scripts/e2e_live.py --name orders-api --kubectl kubectl
```

It needs images `orders-api:0.1.0` and `0.2.0` under the registry. It takes several minutes
because Argo CD polls Git.

Do not point this at a paid cloud account without deciding to. `modules/cloud-registry`
is the only cloud module and nothing references it.
