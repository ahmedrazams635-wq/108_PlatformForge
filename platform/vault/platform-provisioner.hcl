# Policy for the platform's own token: manage per-app policies and roles, never read secrets.
path "sys/policies/acl/*" {
  capabilities = ["create", "update", "read"]
}
path "auth/kubernetes/role/*" {
  capabilities = ["create", "update", "read"]
}
path "secret/data/*" {
  capabilities = ["deny"]
}

# It must not be able to widen its own permissions.
path "sys/policies/acl/platform-provisioner" {
  capabilities = ["deny"]
}
