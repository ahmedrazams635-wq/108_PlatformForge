# API

Base path `/api/v1`. Send `Authorization: Bearer <token>`. Interactive docs: `/docs`.

Lists take `limit` (1-100) and `offset` and return `{items,total,limit,offset}`.
Errors: `{"error":{"code","message","request_id","details"?}}`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/healthz` | Healthz |
| GET | `/readyz` | Readyz |
| GET | `/api/v1/me` | Me |
| GET | `/api/v1/users` | Users |
| GET | `/api/v1/teams` | Teams |
| POST | `/api/v1/teams` | Create Team |
| GET | `/api/v1/templates` | List Templates |
| GET | `/api/v1/applications` | Applications |
| POST | `/api/v1/applications` | Create Application |
| GET | `/api/v1/applications/{app_id}` | Application |
| GET | `/api/v1/environments` | Environments |
| POST | `/api/v1/applications/{app_id}/environments` | Request Environment |
| GET | `/api/v1/provisioning-requests` | Requests |
| GET | `/api/v1/provisioning-requests/{req_id}` | Request Detail |
| POST | `/api/v1/provisioning-requests/{req_id}/decision` | Decision |
| POST | `/api/v1/provisioning-requests/{req_id}/cancel` | Cancel |
| POST | `/api/v1/provisioning-requests/{req_id}/retry` | Retry |
| POST | `/api/v1/environments/{env_id}/deployments` | Deploy |
| GET | `/api/v1/environments/{env_id}/deployments` | Deployment History |
| POST | `/api/v1/environments/{env_id}/promote` | Promote |
| POST | `/api/v1/environments/{env_id}/rollback` | Rollback |
| GET | `/api/v1/environments/{env_id}/sync-status` | Sync Status |
| POST | `/api/v1/environments/{env_id}/secret-refs` | Add Secret Ref |
| GET | `/api/v1/audit-events` | Audit Events |
| GET | `/api/v1/platform/overview` | Overview |
| GET | `/api/v1/environments/{env_id}/resources` | Resources |
