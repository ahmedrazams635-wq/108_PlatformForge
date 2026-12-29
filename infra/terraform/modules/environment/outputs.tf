output "quota_name" {
  value = kubernetes_resource_quota_v1.this.metadata[0].name
}
