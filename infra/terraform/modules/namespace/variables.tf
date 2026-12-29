variable "name" {
  type = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,61}[a-z0-9]$", var.name))
    error_message = "Invalid namespace name."
  }
}
variable "labels" {
  type    = map(string)
  default = {}
}
