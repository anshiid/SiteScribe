# SiteScribe

[![CI](https://github.com/anshiid/SiteScribe/actions/workflows/ci.yml/badge.svg)](https://github.com/anshiid/SiteScribe/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

AI project intelligence for construction and engineering teams. SiteScribe reads project documents and meeting notes, extracts tasks, deadlines, owners, risks and dependencies, computes delays and an explainable health score, and answers questions with citations. It runs fully on your own machine with a local model, at zero cost.

## What it does

- **Document ingestion:** PDF (scanned pages are read with OCR), DOCX and text uploads are validated, chunked and indexed. Meeting audio is transcribed locally into timed passages, cited as a time in the recording.
- **Cited Q&A:** hybrid search (multilingual e5 embeddings with FAISS, plus SQLite FTS5 keyword search, fused with reciprocal rank fusion). An answer without a valid citation is shown as "not found".
- **Extraction with human review:** the AI proposes tasks, risks and dependencies with source quotes. A manager confirms or rejects each one. Only confirmed items count toward health scores and are visible to team members.
- **Delay analysis and health score:** deadlines are resolved in code (not by the model), delays propagate through task dependencies, and the score is a transparent deduction table.
- **Assistant with tools:** searches documents, lists tasks and risks, reads project health. Write actions are only proposed and need an explicit confirmation. Each user keeps a chat history per project, with select-and-clear and clear-all, and answers are shown as numbered lists.
- **Three roles, invite-only accounts:** administrator, project manager and team member. One sign-in panel asks who is signing in and shows only that role's login. Administrators and managers see everything in their projects; a team member sees only the tasks assigned to them (task list, timeline, health score, digest and assistant lookups).
- **Responsive web app:** React and TypeScript with a layout that works on phones, a section menu and an "Add new" menu inside each project, and an opening animation built from the logo.
- **Automation:** a `/digest` endpoint feeds n8n workflows (weekly digest, daily overdue alert). An MCP server exposes the same data to MCP clients, read-only by default.

## Screenshots

All screenshots use the throwaway demo workspace described under [Demo data](#demo-data): the sample "Marina Heights Tower" project and demo accounts.

| | |
| --- | --- |
| ![Landing page](docs/screenshots/01-landing.png)<br><sub>Landing page: a meeting note being read, with tasks and risks suggested from it</sub> | ![Sign-in panel](docs/screenshots/02-sign-in.png)<br><sub>Sign-in: first choose who is signing in</sub> |
| ![Overview](docs/screenshots/03-overview.png)<br><sub>Administrator overview of all projects</sub> | ![Project health](docs/screenshots/04-project-health.png)<br><sub>Project page with the explainable health score</sub> |
| ![Review queue](docs/screenshots/05-review-queue.png)<br><sub>Review queue: AI suggestions with their source quotes</sub> | ![Documents](docs/screenshots/06-documents.png)<br><sub>Uploaded documents, ready for search and extraction</sub> |
| ![Assistant](docs/screenshots/07-assistant.png)<br><sub>Assistant with chat history and a numbered answer</sub> | ![Timeline](docs/screenshots/08-timeline.png)<br><sub>Timeline with delays and dependencies</sub> |
| ![Team member view](docs/screenshots/09-member-view.png)<br><sub>A team member sees only the tasks assigned to them</sub> | ![AI settings](docs/screenshots/10-ai-settings.png)<br><sub>AI settings: local model by default, external AI only if enabled</sub> |

## Architecture

```mermaid
flowchart LR
  UI["React + TypeScript (Vite)"] -->|"/api proxy"| API["FastAPI"]
  API --> DB[("SQLite + Alembic")]
  API --> ING["Ingestion: PyMuPDF, python-docx, OCR, Whisper, chunking"]
  API --> RET["Retrieval: e5 embeddings, FAISS, FTS5, RRF"]
  API --> LLM["LLM layer: Ollama default, IFM optional"]
  API --> EXT["Extraction: tasks, risks, dependencies"]
  API --> ANA["Analysis: delays, health score, timeline"]
  API --> AGT["Agent: JSON action loop, confirm-to-write"]
  MCP["MCP server (stdio)"] -->|"REST"| API
  N8N["n8n workflows"] -->|"/auth/login, /digest"| API
```

## Technology choices

| Decision | Reason |
| --- | --- |
| Local Qwen3 4B Instruct via Ollama | Zero cost and privacy. The instruct variant answers directly; the hybrid variant leaked reasoning text. |
| One OpenAI-compatible provider for Ollama and an optional external API | Both speak `/v1/chat/completions`. External AI is used only if a key exists and the workspace admin enabled it. |
| Strict JSON schema output | Reliable parsing from a small model. |
| Code checks instead of prompt rules | Evaluation showed telling a small model what not to report did not work; deterministic checks did. |
| Human review states (suggested, confirmed, rejected) | AI output never affects scores or members until confirmed. |
| Dates resolved with dateparser | Small models are poor at date arithmetic. |
| Dependencies via numbered task ids | Avoids fuzzy name matching; loops are refused. |
| Agent never repeats a lookup and must answer on its last step | A 4B model sometimes wanders; a step limit alone gave empty answers. |
| Task visibility enforced in the API | Hiding tasks only in the page would still expose them through the API. |
| Plain CSS design system | Full control of the look. |

## Evaluation

Measured on small synthetic benchmarks. Each set is 3 to 4 documents for a fictional "Marina Heights Tower" project with a hand-written answer key. The English set has 4 documents (TXT, DOCX, PDF, Markdown), 15 tasks, 5 risks, 3 dependencies and 17 questions (4 unanswerable). The Arabic set mirrors it with 3 documents (TXT, DOCX, Markdown), 13 tasks, 3 risks, 3 dependencies and 15 questions (4 unanswerable). Model: Qwen3 4B Instruct via Ollama on a laptop with 4 GB VRAM; embeddings: multilingual-e5-small on CPU.

| Suite | English | Arabic |
| --- | --- | --- |
| Search (hit@1 / hit@3 / MRR) | 0.846 / 1.0 / 0.923 | 0.909 / 1.0 / 0.955 |
| Q&A answer accuracy | 1.0 | 0.909 (10 of 11) |
| Q&A citation accuracy | 1.0 | 1.0 |
| Q&A correct refusals (unanswerable questions) | 1.0 (4 of 4) | 1.0 (4 of 4) |
| Q&A time per answer | about 7 s | about 4 s |
| Task extraction (precision / recall) | 1.0 / 1.0 | 1.0 / 1.0 |
| Task owner and due-date accuracy | 1.0 / 1.0 | 1.0 / 1.0 |
| Risk extraction (precision / recall) | 1.0 / 1.0 | 1.0 / 1.0 |
| Dependency extraction (precision / recall) | 1.0 / 1.0 | 1.0 / 1.0 |

How to read these numbers:

- The sets are tiny and the sample text is clean. Treat the results as a regression check and a sanity check, not as a claim about real documents.
- Rules were adjusted after looking at these documents: the risk-language word list, the Arabic hedge and dependency-cue word lists, and one prerequisite-matching threshold. Results on unseen text will likely be lower.
- The Arabic set was written to mirror the English one. It has no Arabic PDFs, so page-number accuracy and risk-severity accuracy are not measured for Arabic.
- The one wrong Arabic answer is a model miss: retrieval found the right document and the text states the date, but the model replied that the sources do not mention it.
- Dependency scoring requires both tasks of a predicted link to match the answer key, which is stricter than an earlier version of the harness.

Reproduce from the `backend` folder:

```powershell
python -m evals.make_sample_data
python -m evals.run --suite all --provider local --fresh
python -m evals.make_sample_data_ar
python -m evals.run --lang ar --suite all --provider local --fresh
```

Reports are written to `backend/evals/results/`.

## Security design

Argon2 password hashing, role-matched login portals with a generic failure message, 15-minute JWT access tokens held in memory only, refresh tokens in an httpOnly SameSite=Strict cookie with rotation and reuse detection, rate limits on login, upload, search, ask, agent and extraction, strict CORS, security headers, content-based upload checks (size limit, random file names, PDF page cap, DOCX zip-bomb check), every query scoped to workspace and project membership, team members limited to the tasks assigned to them, and no prompts or answers in usage logs.

## Run it locally (Windows, PowerShell)

Requirements: Python 3.12, Node 22 or newer, Git and [Ollama](https://ollama.com).

```powershell
git clone https://github.com/anshiid/SiteScribe.git
cd SiteScribe
Copy-Item .env.example .env        # then set SECRET_KEY (64+ random characters)
ollama pull qwen3:4b-instruct

cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
alembic upgrade head
python -m scripts.create_admin     # creates the first administrator
uvicorn app.main:app --reload      # API on http://127.0.0.1:8000
```

In a second terminal:

```powershell
cd SiteScribe\frontend
npm install
npm run dev                        # app on http://localhost:5173
```

Run the tests with `pytest -q` in `backend` (about 230 tests) and `npm run build` in `frontend`. For how the code is organised and how to change things, see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

See [SECURITY.md](SECURITY.md) for the threat model and how to report a vulnerability.

## Demo data

To try the app without your own documents, build a throwaway workspace from the four sample documents. Ollama must be running, and it takes a few minutes. Everything goes to a separate folder, so your real `data/` is never touched:

```powershell
cd backend
python -m scripts.seed_demo        # writes to C:\dev\SiteScribe-demo (change DEMO_DIR in the script to move it)
$env:DATABASE_URL="sqlite:///C:/dev/SiteScribe-demo/eval.db"
$env:UPLOAD_DIR="C:\dev\SiteScribe-demo\uploads"
$env:INDEX_DIR="C:\dev\SiteScribe-demo\indexes"
uvicorn app.main:app --reload
```

Demo accounts (throwaway, password `Demo-Passw0rd-2026`): `demo-admin@example.com`, `demo-manager@example.com` and `demo-member@example.com`. The member account is the person "Sara Ali", so it shows only her tasks. The variables last only for that terminal; open a new one to go back to your real data.

## Run with Docker

Status: the images are built in CI on every push, but the running stack has not been tested end to end.

Requirements: Docker Desktop, and Ollama running on the host with the model pulled (`ollama pull qwen3:4b-instruct`). Ollama stays on the host so it can use the GPU.

Create a `.env` file in the repository root:

```
SECRET_KEY=<a long random string>
```

Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Other settings are listed in `.env.example`. Then:

```powershell
docker compose up --build
docker compose exec backend python -m scripts.create_admin   # first start only, creates the first administrator
```

- App: http://localhost:8080 (nginx serves the built frontend and proxies `/api` to the backend).
- n8n: http://localhost:5678. Import the files from `n8n/workflows/` with "Import from file" and set the bot account password in each Login node.
- Data (database, uploads, search indexes) lives in the `sitescribe-data` volume; downloaded embedding and Whisper models live in `model-cache`. The first document upload or audio transcription downloads models, so it is slow once.
- If the backend cannot reach Ollama, make Ollama listen on all interfaces (`OLLAMA_HOST=0.0.0.0`) and restart it.

## Known limitations

- Meeting audio is transcribed locally with faster-whisper (small model, CPU); transcription accuracy has not been evaluated and long recordings take minutes. Arabic works for text-based documents (extraction, search and Q&A are evaluated on a small synthetic set), but scanned Arabic is not read because the bundled OCR models cover English and Chinese, and Arabic PDFs and Arabic audio have not been tested. OCR for scanned English PDFs (RapidOCR on CPU) works but its accuracy has not been evaluated.
- The optional external AI provider (IFM) is implemented but has not been tested end to end.
- The small local model sometimes misreads tool results or picks an odd tool in the agent. The agent never repeats a lookup and must answer on its last step, but for exact numbers use the health and digest views.
- A team member sees only the tasks assigned to them, but the project documents, and the search and assistant answers drawn from them, still mention everyone's tasks. A task whose owner name matches no project member has no owner account, so only managers see it until it is assigned.
- Old assistant chats reopen as text only; the tools-used line and confirmation cards are shown only for replies received in the current visit.
- Rate limiting is in memory and per process.
- The Docker Compose setup is built in CI on every push, but the running stack has not been tested end to end (no Docker on the development machine). Container-to-Ollama access, runtime model downloads and the n8n import are unverified.
- The frontend has a TypeScript build check but no automated tests yet.

## Repository layout

`backend/` FastAPI app, services, Alembic migrations, MCP server, evaluation harness and tests. `frontend/` React + TypeScript app. `docs/` developer documentation. `n8n/workflows/` exported workflows (passwords replaced by `CHANGE_ME`; their URLs point at the Compose service name `backend`, so change them to `127.0.0.1:8000` if you run n8n with npx). `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile` and `frontend/nginx.conf` hold the container setup.

## License

MIT. See [LICENSE](LICENSE).
