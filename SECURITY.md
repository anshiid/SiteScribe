# Security policy

## Reporting a vulnerability

Please do not open a public issue for security problems. Use GitHub's private vulnerability reporting (Security tab, "Report a vulnerability") on this repository. Include steps to reproduce and the affected version or commit.

## Status

SiteScribe is a portfolio project that runs locally. It has not had an independent security review. The controls below are implemented and covered by the automated tests, but treat it as a prototype before any production use.

## Threat model

Assets: project documents and meeting notes, extracted tasks and risks, user accounts, chat history, API keys in `.env`.

Actors: an unauthenticated visitor, a team member, a project manager, an administrator, a malicious document author, and a person with access to the server's files.

| Threat | Mitigation |
| --- | --- |
| Account takeover by guessing passwords | Argon2 hashing, 12-character minimum, login rate limit (10 per minute), one generic failure message, dummy hash verification to prevent user enumeration |
| Open sign-up abuse | Invite-only accounts; invitation tokens are stored hashed, single use, and expire after 48 hours |
| Stolen or replayed tokens | 15-minute access tokens held in memory only; refresh tokens in an httpOnly, SameSite=Strict cookie, rotated on every use with reuse detection that revokes the whole token family; deactivating a user revokes their sessions |
| Privilege escalation between roles | Role checks on every endpoint; login portal must match the account role; the user is re-read from the database on each request; managers can only invite team members |
| Access to another project's or workspace's data | Every query is filtered by workspace and project membership; hidden resources return 404 |
| Members seeing unreviewed AI output | Members see confirmed data only; AI output starts as "suggested" |
| Members seeing other people's tasks | A team member sees only the tasks assigned to them. The rule is enforced in the API for the task list and single tasks, task dependencies, the project health score, the timeline, the digest and the assistant's lookups, so hiding things in the page is never relied on. Someone else's task returns 404 |
| Reading or deleting another user's chats | Chat sessions and proposed actions belong to one user and project; opening, continuing or clearing a chat that is not yours returns 404 or deletes nothing |
| Malicious uploads | Type checked by content, 15 MB limit, random stored file names, PDF page cap, DOCX zip-bomb check, upload rate limit |
| Prompt injection through documents | Retrieved text is wrapped in tags the document cannot close; answers need a valid citation; extraction output is verified against the source quote; tool output in the agent is sanitised and treated as untrusted |
| AI agent performing unwanted actions | Agent write tools only propose changes; a person must confirm each one; the agent has the same permissions as the user; at most 6 steps per request and no repeated lookups |
| Data sent to a third party | Local model by default; the external provider is used only if the server has a key and the workspace administrator turned it on; usage logs contain no prompts or answers |
| Secret leakage | Secrets only in the git-ignored `.env`; API keys never reach the browser; the repository history was checked for committed secrets before publishing |
| Browser attacks (XSS, CSRF, clickjacking) | Content security policy and security headers outside development; strict CORS; SameSite=Strict refresh cookie; no tokens in localStorage |
| Information exposure | API docs are disabled outside development; request size guard |

## Known limitations

- Rate limiting is in memory and per process, so it resets on restart and does not work across multiple workers.
- SQLite and local file storage: no encryption at rest, and backups are the operator's responsibility.
- TLS is not handled by the app; run it behind a reverse proxy that terminates HTTPS.
- The optional external AI provider has not been tested end to end.
- The task restriction for team members does not cover the text of project documents: documents, document search and assistant answers drawn from them can still mention other people's tasks.
- No automated security scanning other than lint and unit tests, and no frontend tests.
- Audio uploads are checked by file header and size, but decoding is done by third-party libraries (PyAV), which should be kept up to date. OCR for scanned PDFs is new, not evaluated, and does not read Arabic.
