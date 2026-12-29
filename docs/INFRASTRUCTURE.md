# Infrastructure guide

| Module | Creates | Wired into the worker |
|---|---|---|
| `namespace` | namespace with Pod Security `restricted` | yes |
| `environment` | quota, limit range, team Role/binding, ConfigMap | yes |
| `network` | default deny; same namespace, DNS, Vault | yes |
| `storage` | PersistentVolumeClaim | no |
| `cloud-registry` | AWS ECR repository (paid) | no, on purpose |

`environments/application` is the root module; state is local, one file per namespace.
`environments/examples/*.tfvars` show each tier.

The policy allow-list in `services/executors.py` must contain every resource type a wired
module creates; a test enforces this.

```sh
terraform fmt -check -recursive infra/terraform
terraform -chdir=infra/terraform/environments/application init -backend=false
terraform -chdir=infra/terraform/environments/application validate
helm lint deploy/charts/platform-app
checkov -d infra/terraform --skip-download
```

Verified with OpenTofu 1.9.0 (`fmt -check`, `validate`, and real `plan`/`apply` through the
worker) and Helm 3.16.1 (`lint`, `template`, server-side dry run). HashiCorp Terraform was
not available. `modules/cloud-registry` was not validated; Checkov was not re-run after the
Phase 2 change to the provider's kubeconfig path.

To use OpenTofu set `PF_TERRAFORM_BIN=tofu`. Set `PF_KUBE_CONTEXT` and
`PF_KUBE_CONFIG_PATH` to the cluster to provision. The dependency lock file was not
committed, because one written by OpenTofu names OpenTofu's registry; run
`terraform init` once with your tool and commit the result.
