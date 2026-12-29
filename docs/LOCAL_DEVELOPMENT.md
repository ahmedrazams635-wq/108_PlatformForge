# Local development

Needs: Python 3.13, PostgreSQL 16, git, Node 24 (portal). Use Linux, macOS or **WSL2**:
the GitOps lock uses `fcntl`, which native Windows does not have.

## API, worker and demo

```sh
createdb platformforge && createdb platformforge_test
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export PF_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/platformforge
export PF_OIDC_ISSUER=http://localhost:8081
alembic upgrade head
python ../scripts/dev_oidc.py &     # development identity provider, loopback only
uvicorn app.main:app --port 8000 &
python -m app.worker &
python ../scripts/demo.py
```

## Portal

```sh
cd portal
corepack enable && yarn install
pip install mkdocs-techdocs-core      # for TechDocs
export AUTH_SESSION_SECRET=$(openssl rand -hex 16)
export AUTH_OIDC_METADATA_URL=http://localhost:8081/.well-known/openid-configuration
export PORTAL_CLIENT_SECRET=local-dev-only
export GITHUB_TOKEN=unused            # set a real token only to publish from /create
yarn start
```

Open http://localhost:3000/platform and sign in as `dana` (developer), `lee` (team lead),
`ada` or `alan` (administrators). First create the team: run the demo once, or `POST
/api/v1/teams` as an administrator. Applications appear in the catalog within a few minutes.

## Tests

```sh
cd backend
export PF_TEST_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/platformforge_test
pytest && ruff check .
cd ../portal && yarn tsc && yarn lint:all && yarn test --watchAll=false && yarn build:all
```

The test database is **wiped** by the tests. Never point it at data you want to keep.

## Using Keycloak instead

`cp .env.example .env`, set your own values, `docker compose up`. Create users in the
`platformforge` realm (or run `scripts/keycloak_users.py`), then set
`PF_OIDC_ISSUER=http://localhost:8080/realms/platformforge` and
`AUTH_OIDC_METADATA_URL=$PF_OIDC_ISSUER/.well-known/openid-configuration`. Keycloak sign-in was
verified with a standalone Keycloak 26.0.8, not through Compose.
