# Security

## Controls in place (covered by automated tests unless noted)

Checked on the live stack on 2026-12-22: Keycloak authorisation-code sign-in and token
claims; team isolation and role refusals; self-approval refusal; production plan hash
review; Pod Security `restricted`, quota and network policy refusing what they should; the
reader account unable to get Secrets or write; an application's Vault role reading its own
path and refused on another tier's; the platform's Vault token refused on secret values.


- RS256 only; signature, issuer, audience and expiry are required.
- Role and team checks in the API; other teams' objects are not disclosed.
- No self-approval; production needs lead approval and administrator plan review.
- Users never supply commands, Terraform, paths or variables files. Executors use argument
  vectors without a shell. Terraform applies the saved plan and checks its SHA-256.
- Policy check: allow-listed resource types, no deletes.
- Strict request schemas; names and tags match patterns; templates render in a Jinja sandbox.
- Audit events are append-only through a database trigger.
- Only Vault paths are stored, never secret values. Policies are per application and tier.
- Chart defaults: non-root, read-only filesystem, no capabilities, seccomp, limits (static check).
- Unexpected worker errors are reduced to their type name before users see them.

## Assumptions

- TLS terminates in front of the API, portal and Keycloak. Compose ports bind to loopback.
- Whoever can write to the GitOps repository can change what runs; protect that branch.
- The worker's kubeconfig and Vault token are highly privileged.

## Known limitations

1. `scripts/dev_oidc.py` has **no passwords**. Use it only on your own machine.
2. `/metrics`, `/docs` and `/openapi.json` are unauthenticated.
3. No rate limiting and no request size limit beyond field validation.
4. Portal permissions are `allow-all`: every signed-in user sees the whole catalog and docs.
5. The audit trigger does not stop a database superuser, who can disable it.
6. Plan files and local Terraform state sit unencrypted in `.data/`.
7. Network policies need a CNI that enforces them. k3s did; kind's default may not.
8. Vault Agent injection was not run: only the annotations and the Kubernetes-auth policy
   and role behind them were checked.
9. Dependency scan (2026-12-22): `pip-audit` found no known vulnerabilities in the
   backend. The portal has 2 critical, 37 high, 38 moderate and 1 low advisories, in
   transitive dependencies of Backstage tooling.
10. The project's Dockerfiles were never built and no image was scanned.
11. The verification ran everything over plain HTTP on loopback, with Keycloak and Vault in
    development mode. That is not a production configuration.
12. The browser holds the access token in memory and the portal backend keeps the refresh
    session in an HTTP-only cookie (Backstage's OIDC provider). Sign-out does not revoke
    tokens already issued; they expire on Keycloak's schedule.

## Secret rotation design (not implemented)

The owner writes a new version to the KV v2 path; the Vault agent refreshes the mounted
file; the application reloads it, or a config annotation triggers a rolling restart. Vault's
audit device records reads and writes. Database credentials should move to dynamic secrets.
