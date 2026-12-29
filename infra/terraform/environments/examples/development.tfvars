# Standalone example: terraform -chdir=../application plan -var-file=../examples/development.tfvars
application  = "example-api"
team         = "payments"
environment  = "development"
namespace    = "example-api-dev"
quota_cpu    = "2"
quota_memory = "2Gi"
quota_pods   = 10
kube_context = "kind-platformforge"
