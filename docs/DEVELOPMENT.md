# Development guide

A short guide for whoever maintains SiteScribe: how to run it, where things live, how to change them, and how to check your work before committing.

## Run it

You need three things running (see the README for the first-time setup):

```powershell
ollama list                                   # qwen3:4b-instruct should be listed; start Ollama if not

cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload                 # API on http://127.0.0.1:8000, Swagger at /docs in development

cd frontend
npm run dev                                   # app on http://localhost:5173, proxies /api to the backend
```

## Check your work before every commit

```powershell
cd backend
ruff check .                                  # must print "All checks passed!"
pytest -q                                     # about 230 tests; pytest tests\test_tasks.py -q runs one file

cd ..\frontend
npm run build                                 # TypeScript check plus a production build
```

CI runs the same checks on every push. Use one commit per change with a prefix: `feat:`, `fix:`, `docs:`, `refactor:`, `chore:`, `build:`.

## Where things live

Backend (`backend/`)

| Path | What it holds |
| --- | --- |
| `app/main.py`, `app/core/` | App setup, settings (`config.py`), security, rate limits |
| `app/db/models.py` | All database tables |
| `alembic/versions/` | Migrations, one file per schema change |
| `app/api/v1/` | One file per area: auth, projects, documents, tasks, risks, dependencies, health, digest, agent, admin and so on |
| `app/schemas/` | Request and response shapes |
| `app/services/access.py` | Project access checks (`get_accessible_project`) |
| `app/services/ingestion/` | Reading files: PDF, DOCX, text, OCR, audio transcription, chunking |
| `app/services/retrieval/` | Embeddings, FAISS, keyword search, ranking |
| `app/services/extraction/` | Finding tasks, risks and dependencies, and verifying them against the source text |
| `app/services/analysis/` | Delay propagation and the health score |
| `app/services/agent/` | The assistant: `runner.py` (loop and prompt) and `tools.py` (what it can do) |
| `app/llm/` | Talking to Ollama or the optional external model |
| `scripts/` | `create_admin`, `seed_demo` and small probe scripts |
| `evals/` | The evaluation harness and sample data |
| `mcp_server/` | The MCP server (a client of the REST API) |
| `tests/` | The automated tests |

Frontend (`frontend/src/`)

| Path | What it holds |
| --- | --- |
| `styles.css` | Colours, fonts, landing page, app shell. The palette is the variables at the top |
| `project.css`, `project2.css`, `admin.css` | Styles for the project pages, assistant and admin screens |
| `pages/` | One component per screen: Landing, Overview, ProjectPage and its tabs, Invitations, People, AiSettings |
| `components/` | Shared pieces: Shell (sidebar), SectionMenu, AddMenu, SignInPanel, LoginBox, Brand, Intro, TerrainBackground, DocumentDemo, TowerGauge |
| `components/logoShapes.ts` | The logo as vector paths. It was generated from the artwork, so replace it as a whole rather than editing by hand |
| `api.ts`, `auth.tsx`, `portals.ts` | Calling the API, signing in, role names |
| `public/` | Favicon and logo SVG files |

## Common changes

**Change the colours or fonts.** Edit the variables in the `:root` block at the top of `frontend/src/styles.css`. The names `--navy`, `--cream` and `--coral` are old aliases kept so older rules still work; new styles should use `--ink`, `--paper`, `--sheet`, `--teal` and `--gold`.

**Change the landing page.** Texts are in `pages/Landing.tsx`. The example meeting note and its suggestions are in `components/DocumentDemo.tsx`. How long the opening animation runs is set at the top of `components/Intro.tsx`.

**Add a screen inside a project.** Create the page component in `pages/`, add its name to `TABS` in `ProjectPage.tsx`, add an entry to the `sections` list there, and render it in the list of tab components. A creation form in the new tab is hidden until "Add new" asks for it if it uses the `.formbar` class; add the tab to `addOptions` to include it in that menu.

**Add or change a database field.**

1. Edit the model in `app/db/models.py`.
2. Create the migration: `alembic revision --autogenerate -m "short description"` and read the generated file. SQLite needs batch mode, which `alembic/env.py` already enables.
3. Apply it with `alembic upgrade head`.
4. Update the schemas in `app/schemas/` and the code that uses the field, then add tests.

Run `alembic` only against a real database. The demo and evaluation databases are created without a migration history, so alembic will fail on them with "table already exists". Make sure the `DATABASE_URL` variable is not set when you run it.

**Add an API endpoint.** Add a function to the right file in `app/api/v1/`, call `get_accessible_project(db, user, project_id)` first, and decide what each role may do. Write a test for each role, including a team member and someone outside the project.

**Who sees what.** Administrators and managers see everything in their projects. A team member sees only confirmed items, and only the tasks assigned to them. That rule lives in `tasks.py`, `dependencies.py`, `health.py` (the `_load` function), `digest.py` and the assistant's `tools.py`. If you add a new place that lists tasks, apply the same rule there and add a test next to the ones in `tests/test_member_tasks.py`.

**Change the assistant.** The instructions the model receives are in `build_system_prompt` in `app/services/agent/runner.py`; the lookups it can run are in `tools.py`. The limits (steps, history length) are the constants at the top of `runner.py`. Tests are in `tests/test_agent.py`. The model is small, so prefer checks in code over longer instructions.

## Demo data, screenshots and evaluation

- `python -m scripts.seed_demo` builds a demo workspace in `C:\dev\SiteScribe-demo`; the README explains how to point the backend at it. Use it for screenshots and the demo video.
- The evaluation harness is described in the README. Re-run it after changing extraction, retrieval or the agent, and update the README tables if the numbers change.

## Conventions

- Python source stays ASCII-only. Non-English text, such as the Arabic lexicon, lives in UTF-8 data files.
- Secrets go in `.env`, which git ignores. Never paste a key or password into a file, a commit or an issue.
- AI output is never trusted: extraction results are verified against the source text and need review before they count.
- Keep `av<19` pinned in `backend/requirements.txt` until faster-whisper supports PyAV 19.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| "Could not reach the server" on the login form | The backend is not running |
| "The AI model is unavailable ... Is Ollama running?" | Start Ollama and check `ollama list` |
| Login fails for an account you created | You are on the wrong portal for that role, or the backend points at another database (check the `DATABASE_URL` variable) |
| `alembic upgrade head` says a table already exists | The `DATABASE_URL` variable points at a demo or evaluation database |
| The page looks unchanged after an edit | Hard-refresh with `Ctrl+Shift+R`, or restart `npm run dev` |
| First upload or first audio transcription is slow | Models are downloaded once, then cached |
