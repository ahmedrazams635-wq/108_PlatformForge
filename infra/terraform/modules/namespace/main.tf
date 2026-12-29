resource "kubernetes_namespace_v1" "this" {
  metadata {
    name = var.name
    labels = merge(var.labels, {
      "app.kubernetes.io/managed-by"       = "platformforge"
      "pod-security.kubernetes.io/enforce" = "restricted"
    })
  }
}
