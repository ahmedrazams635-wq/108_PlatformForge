# Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Request stays `queued` | the worker is not running, or a backoff delay has not passed |
| `401 invalid token` | `PF_OIDC_ISSUER` must equal the token's `iss` exactly |
| `503 identity provider is unreachable` | check the issuer or `PF_OIDC_JWKS_URL` |
| `403 no platform role` | give the user a realm role and check the role mapper |
| `409 environment is not ready` | finish provisioning first |
| `409 workspace directory already exists` | left over in `.data/workspace`; remove it |
| Portal catalog empty of new apps | wait for the refresh; check `PF_WORKSPACE_DIR` is the default |
| Docs page fails to build | `pip install mkdocs-techdocs-core` |
| Docs page says a newer version exists | press Refresh after the first build |
| `No module named fcntl` | run the backend in WSL2 or Linux |
| Tests cannot connect | create the test database and set `PF_TEST_DATABASE_URL` |
| A Git change is not deployed yet | Argo CD polls every three minutes; refresh the app or add a webhook |
| Deploy answers 503 "remote rejected the push" | check `PF_GITOPS_REMOTE_URL` access, then repeat the action |
| "namespaces ... already exists" | something else created it; remove it or choose another name, then Retry |
| Usage "not available" | metrics-server is missing or has not scraped the pods yet |
| Argo CD "application is not registered" | the ApplicationSet has not picked up the new values file yet |
| Pods `ImagePullBackOff` | build and push or load `<PF_IMAGE_REGISTRY>/<app>:<tag>` |
