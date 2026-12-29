module "namespace" {
  source = "../../modules/namespace"
  name   = var.namespace
  labels = {
    "platformforge.io/team"        = var.team
    "platformforge.io/environment" = var.environment
  }
}

module "environment" {
  source       = "../../modules/environment"
  namespace    = module.namespace.name
  application  = var.application
  team         = var.team
  environment  = var.environment
  quota_cpu    = var.quota_cpu
  quota_memory = var.quota_memory
  quota_pods   = var.quota_pods
}

module "network" {
  source    = "../../modules/network"
  namespace = module.namespace.name
}
