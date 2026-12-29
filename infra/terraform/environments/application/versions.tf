terraform {
  required_version = ">= 1.9"
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.35"
    }
  }

  backend "local" {}
}

provider "kubernetes" {
  config_path    = var.kube_config_path
  config_context = var.kube_context
}
