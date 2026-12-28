# FinAI

Personal finance tracker: FastAPI + SQLModel backend (`backend/`), React 19 + Vite frontend (`frontend/`), and a Gemini/LangGraph chat agent. It runs locally only; there is no cloud deployment.

## Commands

Backend, from `backend/`:

```bash
uv run uvicorn app.main:app --port 8000 --reload
uv run pytest
uv run pytest tests/agent/test_tools.py   # agent tools and SQL safety only
uv run ruff check .
uv run mypy app
```

Frontend, from `frontend/`:

```bash
npm run dev
npm run build   # includes the TypeScript check
npm run lint
```

From the repo root: `docker compose up -d db` starts only PostgreSQL (port 5432); `docker compose up --build` runs the full stack (app on 8080).

## Where things live

- `backend/app/api/endpoints/expenses.py`: expense CRUD, spreadsheet and receipt upload, summary, profile.
- `backend/app/api/endpoints/agent.py`: chat endpoint and the rule-based fallback.
- `backend/app/agent/tools.py`: the agent's data access and SQL validation. Keep LangChain/LangGraph imports out of it.
- `backend/app/agent/graph.py`: system prompt, tool wrappers and the LangGraph loop.
- `backend/app/db.py`: engines, sessions, and hand-written startup migrations (there is no Alembic).
- `frontend/src/App.tsx`: nearly all of the UI, in one large component.
- `Spec.md` and `jev-plan.md` describe goals and plans. Trust the code for current behavior.

## Rules

- **User isolation:** every expense query must filter by the current user's ID, including deletes, aggregates and agent SQL.
- **Agent SQL is read-only:** model-generated SQL must pass `_validate_read_only_sql` and run on the read-only session. Never bypass or loosen either. Add cases to `tests/agent/test_tools.py` when changing this code.
- **PostgreSQL only:** PostgreSQL 17 from Docker Compose is the one supported database. Write new queries for it and don't add SQLite support. Some SQLite code remains: the fallback in `db.py`, dialect branches in `tools.py`, and the in-memory test database. Passing tests therefore don't prove a query works on PostgreSQL; say so when that is unverified.
- **API contract:** the frontend has its own hand-written types. When a request or response shape changes, update `App.tsx` in the same change.
- **Frontend fallbacks:** keep the empty state and demo mode (shown when the backend is unreachable) working.
- **Import heuristics:** category cleanup, amount parsing and date detection in `expenses.py` handle real, messy spreadsheets, including multi-sheet files with tabs like `JAN_2025`. Change them narrowly.

## Environment

Set in `backend/.env`, which is gitignored:

- `DEV_USER_EMAIL`: required; the single local user. Without it the API returns 401.
- `DATABASE_URL`: always set it when running outside Compose: `postgresql://finai:finai@localhost:5432/finai`. If it is missing, the backend silently uses a leftover SQLite file. Compose sets it for the app container.
- `READONLY_DATABASE_URL`: used for chat queries; defaults to `DATABASE_URL`.
- `GEMINI_API_KEY`: enables receipt OCR and the LangGraph agent. Without it, chat uses the rule-based fallback.

## Gotchas

- `backend/.env` overrides variables already set in the shell, so `DATABASE_URL=... uv run ...` has no effect if the file sets it too.
- `backend/scripts/run_local.sh` deletes and reseeds the dev user's expenses on every run. Don't use it just to start the server.
- `backend/data/` holds real personal financial data. Don't commit it, print it in bulk, or delete it.

## CI/CD

`.github/workflows/ci.yml` and `cd.yml` are drafts that run only when started by hand. CD builds the Docker image but does not push or deploy it. Don't add automatic triggers or a deployment unless asked.

## Before finishing

- Backend changes: run `pytest`, plus `ruff` and `mypy`. Both linters have some existing errors, so add no new ones and don't fix unrelated ones.
- Frontend changes: run `npm run build` and `npm run lint`. There are no frontend tests.
- Commits follow Conventional Commits, e.g. `fix(agent): handle empty results`. Hooks in `.claude/hooks/` enforce this, block plaintext keys, and format and check edited Python files.
