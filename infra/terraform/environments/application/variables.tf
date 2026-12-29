variable "application" {
  type = string
}
variable "team" {
  type = string
}
variable "namespace" {
  type = string
}
variable "quota_cpu" {
  type = string
}
variable "quota_memory" {
  type = string
}
variable "kube_context" {
  type = string
}
variable "quota_pods" {
  type = number
}
variable "environment" {
  type = string
  validation {
    condition     = contains(["development", "staging", "production"], var.environment)
    error_message = "Unknown environment tier."
  }
}
variable "kube_config_path" {
  type    = string
  default = "~/.kube/config"
}
