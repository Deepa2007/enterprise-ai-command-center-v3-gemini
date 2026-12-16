# Security notes

- Replace `JWT_SECRET` and bootstrap credentials before use.
- Keep `.env` out of source control. Use a managed secret store outside development.
- This build has one bootstrap administrator and basic role checks; it is not a multi-tenant identity system.
- Uploaded documents are available to authenticated users in this single-tenant prototype. Do not upload sensitive records until document-level ACLs are implemented.
- Retrieved content is untrusted. The agent prompt explicitly treats it as reference data, but prompt injection defenses require further testing.
- Approval decisions are recorded only. No connector or external side effect is executed.
- The engineering agent does not run code or edit repositories.
- Use HTTPS, a reverse proxy, rate limiting, database backups, migrations, monitoring, and a security review before production.
