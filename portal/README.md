# PlatformForge portal (Backstage)

## First-time setup: restore two Yarn files

The tool that copied this project could not write `.yarnrc.yml` or `.yarn/`. Before
installing, create `portal/.yarnrc.yml` with:

```yaml
nodeLinker: node-modules
npmMinimalAgeGate: 3d
npmPreapprovedPackages:
  - '@backstage/*'
```

Then, in `portal`, with Node 24:

```powershell
corepack enable
yarn set version 4.13.0 --yarn-path
yarn install --immutable
```

The second command downloads Yarn into `.yarn/releases` and adds `yarnPath`. The backend
`Dockerfile` needs both. These commands have not been run on your computer.

The portal was verified with Node 22 and Yarn 4.13 (`yarn tsc`, `lint:all`, `test`,
`build:all`, and in Chromium). The project targets Node 24, which was not run.

Needs Node 24 (Backstage 1.58). See `../docs/LOCAL_DEVELOPMENT.md`.
