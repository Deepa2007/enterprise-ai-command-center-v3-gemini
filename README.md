# Enterprise AI Command Center — Version 3

A runnable development foundation for a combined Enterprise Business Assistant and AI Software Engineering Assistant.

## Version 3 capabilities
- FastAPI application with JWT login and an initial administrator account.
- Real OpenAI chat-model integration when `OPENAI_API_KEY` is configured.
- LangGraph supervisor that routes requests to Business or Engineering agents.
- Persistent conversations and messages in SQLite (PostgreSQL supported through `DATABASE_URL`).
- Knowledge ingestion for TXT, Markdown, PDF and DOCX; chunking; optional OpenAI embeddings; persistent retrieval with lexical fallback.
- Approval-gated email, Slack and GitHub pull-request actions when their credentials are configured.
- Audit events, health endpoint, simple web UI, API docs and tests.

## Important boundaries
This is a Version 3 development baseline, not a production-certified autonomous system. The GitHub connector creates pull requests from explicitly supplied file content; it does not inspect or autonomously modify an arbitrary local repository. The engineering test runner executes a fixed pytest command inside an optional Docker sandbox; it is disabled by default. SQL is restricted to configured tables and SELECT statements, but must also use a database account granted SELECT-only permissions. Approved connector actions execute synchronously in the API process and require credentials. Add a durable job queue, idempotency and independent worker service before production. SSO/MFA, tenant isolation and enterprise document ACLs are not included.

## Quick start (Windows PowerShell)
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```
Edit `.env`:
- Set `JWT_SECRET` to a long random value.
- Set `BOOTSTRAP_ADMIN_PASSWORD` to a strong unique password.
- Set `OPENAI_API_KEY` to your API key to enable real model responses.
- Keep `REQUIRE_LLM=false` if you want the app to start without an API key (it uses a transparent local fallback).

Generate secrets:
```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "import secrets; print(secrets.token_urlsafe(24))"
```

Run:
```powershell
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000 . API docs: http://127.0.0.1:8000/docs

Login with username `admin` and the password you set in `.env`.
Upload knowledge documents in the Knowledge section or via `POST /api/knowledge/upload`.
Start a conversation via the Assistant section or `POST /api/chat`.

## Linux / macOS
```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env, then:
uvicorn app.main:app --reload
```

## Docker
```bash
docker compose up --build
```
The compose file persists SQLite data in `./data`. Set secrets in `.env` first.

## Tests
```bash
pytest -q
```
Tests use a temporary SQLite database and do not require an OpenAI key.

## API outline
- `POST /api/auth/login`
- `GET /api/auth/me`
- `POST /api/chat` — `{ "message": "...", "conversation_id": "optional-id" }`
- `GET /api/conversations`
- `GET /api/conversations/{conversation_id}`
- `POST /api/knowledge/upload` — multipart file upload
- `GET /api/knowledge`
- `GET /api/approvals`
- `POST /api/approvals/{approval_id}/decision` — approve/reject and execute configured connector action
- `POST /api/actions/request` — queue email, Slack or GitHub PR for approval
- `POST /api/business/query` — admin-only read-only SQL
- `POST /api/engineering/run-tests` — admin-only Docker pytest runner (optional)
- `GET /api/integrations/status` — configured integration status
- `GET /api/audit`
- `GET /health`

## Database
SQLite is the default. For PostgreSQL, set a SQLAlchemy-compatible URL, for example:
`postgresql+psycopg://user:password@localhost:5432/enterprise_ai`.
The app creates tables automatically for local development. Use Alembic migrations before production.

## Suggested next release (Version 4)
Add repository clone/index/patch workflows, durable background jobs, connector idempotency, OIDC/MFA, tenant-aware authorization, document ACLs, managed secrets, Redis rate limiting, formal Alembic migrations, evaluation/observability and an independently deployed sandbox worker.


# Version 3 — controlled execution and integrations

Version 3 adds the following modules:

- **Approval-gated actions:** `POST /api/actions/request` accepts validated email, Slack and GitHub pull-request payloads. It only queues them. An administrator must approve through the approval endpoint; only then does the server call the configured connector.
- **GitHub pull requests:** creates a branch commit from supplied Git tree entries and opens a PR. It never pushes to a protected/default branch directly. Use a fine-grained token scoped to one repository with Contents and Pull requests permissions.
- **Email:** SMTP send connector, invoked only after approval.
- **Slack:** incoming webhook connector, invoked only after approval.
- **Read-only business SQL:** admin-only `POST /api/business/query`, configured separately with `BUSINESS_DATABASE_URL` and a strict comma-separated `BUSINESS_ALLOWED_TABLES` allowlist. Only one SELECT/CTE query is accepted, with blocked write keywords, no comments/semicolons and a row cap. Use a database account that itself has SELECT-only grants; application validation is not a substitute for DB permissions.
- **Disposable test runner:** admin-only `POST /api/engineering/run-tests` accepts a ZIP workspace and runs pytest in Docker with no network, read-only root filesystem, resource limits, dropped Linux capabilities, non-root UID and a read-only workspace mount. It is disabled by default.

## Version 3 configuration

Set only the integrations you intend to use in `.env`:

- `GITHUB_TOKEN`, `GITHUB_API_URL`
- `SLACK_WEBHOOK_URL`
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS`
- `BUSINESS_DATABASE_URL`, `BUSINESS_ALLOWED_TABLES`, `SQL_MAX_ROWS`
- `ENABLE_DOCKER_RUNNER`, `DOCKER_WORKER_IMAGE`, `WORKSPACE_MAX_MB`

Never commit `.env`. Keep connector credentials scoped and rotate them. The GitHub connector should use a fine-grained token limited to the target repository. SMTP and Slack actions should use dedicated service identities/webhooks.

## Build the isolated worker image (optional)

Install Docker Engine/Desktop and build the worker image:

```bash
docker build -f Dockerfile.worker -t enterprise-ai-worker:3.0 .
```

Then set `ENABLE_DOCKER_RUNNER=true` and restart the API. The API host must be able to invoke Docker CLI. Do not expose the Docker socket to an internet-facing app container; Docker daemon access is effectively host-level privilege. Prefer a separate worker service/host for production.

The runner executes a fixed pytest command, never a user-supplied shell command. It does not install dependencies from uploaded requirements files and has no network access. Projects needing third-party packages should be built into a reviewed, pinned worker image first.

## API examples

### Queue an email for approval

```json
{
  "action_type": "email.send",
  "payload": {"to":"team@example.com", "subject":"Weekly update", "body":"Draft message content"}
}
```

### Queue a Slack notification

```json
{
  "action_type": "slack.post",
  "payload": {"text":"A reviewed notification"}
}
```

### Queue a GitHub pull request

```json
{
  "action_type":"github.pull_request",
  "payload": {
    "owner":"your-org", "repo":"your-repo", "branch":"ai/change-123", "base":"main",
    "title":"Add reviewed change", "body":"Please review this proposed change.",
    "files":[{"path":"docs/note.md","mode":"100644","type":"blob","content":"Proposed content"}]
  }
}
```

Queue requests with `POST /api/actions/request`. Then an administrator reviews `GET /api/approvals` and posts `{"decision":"approved","comment":"Reviewed"}` to `/api/approvals/{id}/decision`. Rejected or pending requests do not run. Approved actions run once because decisions are only accepted while status is pending. Connector failure is recorded in `action_result`; the approval is not automatically retried.

### Read-only SQL

```json
{"sql":"SELECT id, total FROM reports WHERE id = :report_id", "params":{"report_id": 10}}
```

Only names in `BUSINESS_ALLOWED_TABLES` can be queried. Use parameterized values, never concatenate untrusted values into SQL.

### Run tests in Docker

Upload a ZIP containing Python test files to `POST /api/engineering/run-tests` as multipart field `file`.

## Important production caveats

This is a runnable reference implementation, not a production security certification. Before production, add Alembic migrations (existing Version 2 databases need a migration for `approvals.action_payload` and `approvals.action_result`), tenant isolation and document ACLs, rate limiting, OIDC/MFA, secrets management, outbound network allowlists, durable job queue, connector idempotency, signed approval intents, stronger SQL parsing and database-side read-only grants, independent sandbox worker isolation, monitoring and incident response. Run the API behind HTTPS and never expose its development server directly to the internet.

## Gemini configuration

This build uses Google's OpenAI-compatible Gemini endpoint through the existing `langchain-openai` client. In `.env`, set:

```env
OPENAI_API_KEY=YOUR_GEMINI_API_KEY
OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
OPENAI_MODEL=gemini-4-hydrogen
OPENAI_EMBEDDING_MODEL=gemini-embedding-2
```

The variable names retain `OPENAI_` because the application uses the OpenAI-compatible SDK. The key itself must be generated in Google AI Studio. Check the model list and availability in your AI Studio project; replace `gemini-4-hydrogen` if that model is not enabled for your key. Test with `python test_gemini.py` before starting Uvicorn.

Google's compatibility layer supports chat completions and embeddings, but not every OpenAI-specific feature is guaranteed to behave identically. Re-index existing knowledge documents if you change embedding models; do not mix vectors from different embedding models.
