# Standalone example: terraform -chdir=../application plan -var-file=../examples/staging.tfvars
application  = "example-api"
team         = "payments"
environment  = "staging"
namespace    = "example-api-stg"
quota_cpu    = "4"
quota_memory = "8Gi"
quota_pods   = 20
kube_context = "kind-platformforge"
