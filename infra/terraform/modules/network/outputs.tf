output "policy_names" {
  value = [kubernetes_network_policy_v1.default_deny.metadata[0].name, kubernetes_network_policy_v1.baseline.metadata[0].name]
}
