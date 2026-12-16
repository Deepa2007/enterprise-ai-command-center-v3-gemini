# Version 3 implementation map

| Capability | Implementation | Endpoint / configuration |
|---|---|---|
| GitHub PR creation | GitHub REST API; branch commit and PR | `github.pull_request`; `GITHUB_TOKEN` |
| Email send | SMTP | `email.send`; `SMTP_*` |
| Slack message | Incoming webhook | `slack.post`; `SLACK_WEBHOOK_URL` |
| Business SQL | Separate SQLAlchemy connection, SELECT-only policy, allowlist and row cap | `POST /api/business/query` |
| Isolated pytest | Docker container, no network, non-root, resource limits, read-only source mount | `POST /api/engineering/run-tests` |
| Human approval | Pending action payload persisted; admin decision triggers connector | `/api/actions/request`, `/api/approvals` |

External services require credentials and setup. A successful approval is not proof that the external system accepted the operation; inspect the recorded result. The SQL policy is defense in depth and must be backed by a read-only DB account.
