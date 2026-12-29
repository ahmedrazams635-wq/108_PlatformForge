variable "namespace" {
  type = string
}
variable "name" {
  type = string
}
variable "size_gi" {
  type = number
  validation {
    condition     = var.size_gi >= 1 && var.size_gi <= 50
    error_message = "size_gi must be between 1 and 50."
  }
}
variable "storage_class" {
  type    = string
  default = "standard"
}
