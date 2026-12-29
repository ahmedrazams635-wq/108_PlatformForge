locals {
  labels = {
    "platformforge.io/team"        = var.team
    "platformforge.io/environment" = var.environment
  }
}

resource "kubernetes_resource_quota_v1" "this" {
  metadata {
    name      = "platform-quota"
    namespace = var.namespace
    labels    = local.labels
  }
  spec {
    hard = {
      "requests.cpu"    = var.quota_cpu
      "requests.memory" = var.quota_memory
      "limits.cpu"      = tostring(tonumber(var.quota_cpu) * 2)
      "pods"            = var.quota_pods
    }
  }
}

resource "kubernetes_limit_range_v1" "this" {
  metadata {
    name      = "platform-defaults"
    namespace = var.namespace
    labels    = local.labels
  }
  spec {
    limit {
      type            = "Container"
      default         = { cpu = "500m", memory = "256Mi" }
      default_request = { cpu = "100m", memory = "128Mi" }
    }
  }
}

# Read-only access for the owning team (group name comes from the OIDC token).
resource "kubernetes_role_v1" "viewer" {
  metadata {
    name      = "team-viewer"
    namespace = var.namespace
    labels    = local.labels
  }
  rule {
    api_groups = ["", "apps", "autoscaling"]
    resources  = ["pods", "pods/log", "services", "configmaps", "events", "deployments", "replicasets", "horizontalpodautoscalers"]
    verbs      = ["get", "list", "watch"]
  }
}

resource "kubernetes_role_binding_v1" "viewer" {
  metadata {
    name      = "team-viewer"
    namespace = var.namespace
    labels    = local.labels
  }
  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Role"
    name      = kubernetes_role_v1.viewer.metadata[0].name
  }
  subject {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Group"
    name      = "oidc:${var.team}"
  }
}

resource "kubernetes_config_map_v1" "environment" {
  metadata {
    name      = "platform-environment"
    namespace = var.namespace
    labels    = local.labels
  }
  data = {
    application = var.application
    team        = var.team
    environment = var.environment
  }
}
