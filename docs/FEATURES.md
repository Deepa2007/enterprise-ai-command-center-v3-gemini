# Feature guide

## AI assistant
The LangGraph supervisor selects Business or Engineering. With `OPENAI_API_KEY`, classification and responses use the configured chat model. Without a key, deterministic routing and transparent local fallback responses are used.

## Knowledge retrieval
Upload TXT, Markdown, CSV, JSON, Python, SQL, LOG, PDF or DOCX. Text is chunked and stored in the database. With an OpenAI key, chunk embeddings are generated and cosine similarity is used. Without a key, lexical overlap is used. Retrieved chunks are provided to the agent and returned as citation metadata.

## Persistent memory
Conversation records and messages are persisted in SQL. Recent messages are passed into the next agent request. This is conversation history, not a long-term user profile or semantic memory system.

## Approvals
Potentially consequential phrases create a pending approval. Admins can approve or reject. This release does not perform the requested action after approval.

## Engineering agent
Provides implementation planning, code design, testing and review recommendations. It does not connect to Git, edit files, run tests, or open pull requests.


## Version 3 execution modules
- Email, Slack and GitHub PR actions are submitted as pending approvals. The administrator decision endpoint executes only approved configured actions.
- Business SQL is a separate admin-only read-only endpoint with a configured table allowlist and row limit.
- Engineering test archives run fixed pytest in an optional Docker worker with no network, non-root UID, read-only source and resource constraints.
- See `docs/V3_IMPLEMENTATION.md` and the README for credentials, setup and endpoint examples.
