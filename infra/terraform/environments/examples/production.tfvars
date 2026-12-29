# Standalone example: terraform -chdir=../application plan -var-file=../examples/production.tfvars
application  = "example-api"
team         = "payments"
environment  = "production"
namespace    = "example-api-prod"
quota_cpu    = "8"
quota_memory = "16Gi"
quota_pods   = 40
kube_context = "kind-platformforge"
