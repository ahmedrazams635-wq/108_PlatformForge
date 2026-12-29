# GitOps repository layout

The platform writes this structure into its desired-state repository (`PF_GITOPS_REPO_DIR`):

    apps/<application>/<tier>/values.yaml

`argocd/` holds the AppProject and ApplicationSet that turn each values file into one Argo CD
Application. Replace the `example-org` URLs with real repositories. Publishing the local
desired-state repository to that remote is a manual step in Phase 1.

`selfHeal` is off on purpose, so drift stays visible instead of being silently reverted.
