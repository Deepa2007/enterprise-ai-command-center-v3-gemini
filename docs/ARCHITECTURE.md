# Version 3 architecture

```text
Browser UI
   |
FastAPI + JWT + admin authorization
   |---- LangGraph supervisor -> Business / Engineering agents
   |---- SQL conversation + knowledge + approval + audit persistence
   |---- RAG ingestion / retrieval with optional embeddings
   |---- Approval queue -> email / Slack / GitHub PR connectors
   |---- Read-only business SQL gateway (separate database URL)
   |---- Disposable Docker pytest worker (disabled by default)
```

Consequential connectors are called only after an administrator approves a persisted action request. SQL access is restricted by query validation and a configured table allowlist; the external database account must independently be read-only. Uploaded test workspaces run in a Docker container with no network and resource constraints.
