# Finance AI Agents 🪙🤖

A monorepo application that automates parsing, categorizing, and analyzing personal expenses using intelligent agents. Built with a **FastAPI backend** and a **React (TypeScript) + Vite frontend**, and runs locally with **Docker Compose** and **PostgreSQL**.

---

## ✨ Core Features

* 📊 **Multi-Year Expense Ledger**: Drag & drop `.csv`, `.xlsx`, or `.xls` bank/credit card statements. The system automatically maps column fields, parses transactions, and normalizes categories.
* 📷 **AI Ingestion (Gemini OCR)**: Upload a receipt or utility bill image. The image is saved locally and the Gemini 2.5 Flash Vision API extracts descriptions, categories, amounts, dates, and seasonal tags.
* 💬 **Secured Text-to-SQL Chatbot**: Query your database in natural language (e.g. *"Show my groceries spending last winter"*). The backend translates the text to SQL using Gemini and executes it.
* 🛡️ **Read-Only Query Guardrails**: Chatbot SQL is validated as read-only and scoped to the current user before it runs, blocking destructive operations (`DROP`, `DELETE`, etc.). You can optionally point it at a separate read-only database user with `READONLY_DATABASE_URL`.
* 🎨 **Premium Dark-Theme Dashboard**: Zero-dependency, responsive SVG charts, glassmorphism UI components, and smooth animations.

---

## 🏛️ Architecture

```mermaid
graph TD
    Client[Web Browser / React Client] -- "HTTP (port 8080)" --> App[FastAPI Container]

    subgraph App Container
        Static[FastAPI Static Files]
        API[FastAPI Endpoints /api]
    end

    API -- "Reads & Writes" --> DB[(PostgreSQL container)]
    API -- "Extract Text" --> Gemini[Gemini 2.5 Flash API]
    API -- "Save Bill/Receipt Image" --> Uploads[(uploads volume)]
```

---

## 📁 Repository Structure

```text
FinAI/
├── docker-compose.yml        # Postgres + app containers for local use
├── backend/                  # FastAPI Application
│   ├── app/
│   │   ├── api/endpoints/
│   │   │   ├── agent.py      # AI Agent & Text-to-SQL endpoints
│   │   │   └── expenses.py   # OCR ingestion, ledger parsing & CRUD
│   │   ├── main.py           # API server entrypoint & CORS setup
│   │   ├── db.py             # Database engine & session declarations
│   │   └── models.py         # SQLAlchemy / SQLModel schema tables
│   ├── scripts/              # Local seeding and import scripts
│   ├── pyproject.toml        # uv python dependencies configuration
│   └── Dockerfile            # Multi-stage container (React build + FastAPI)
└── frontend/                 # React + Vite Client
    ├── src/
    │   ├── App.tsx           # React Dashboard interface logic & SVG Charts
    │   └── index.css         # UI Styling system
    └── package.json          # Node dependencies
```

---

## 🚀 Getting Started

### Configuration

Put your settings in `backend/.env`:

```bash
GEMINI_API_KEY="your-gemini-api-key"
DEV_USER_EMAIL="your-email@example.com"
DATABASE_URL="postgresql://finai:finai@localhost:5432/finai"
```

* `GEMINI_API_KEY` enables receipt OCR and the Gemini chat agent. Without it, chat uses a simple rule-based fallback.
* `DEV_USER_EMAIL` is the single local user. Every request runs as this user, so seed data with the same email. If it is not set, the backend returns `401 Unauthorized`.
* `DATABASE_URL` is required when you run the backend outside Docker Compose (Option B). Without it, the backend refuses to start.

### Option A: Run everything with Docker Compose

```bash
docker compose up --build
```

This starts:

* `db`: PostgreSQL 17 on `localhost:5432` (user, password and database are all `finai`). Data persists in the `pgdata` volume.
* `app`: the React frontend and FastAPI backend in one container on `http://localhost:8080`. Receipt images persist in the `uploads` volume.

The app container reads `backend/.env` (including `DEV_USER_EMAIL`) and connects to the `db` container automatically, ignoring any `DATABASE_URL` in that file.

Stop with `docker compose down`. Add `-v` to also delete the database and uploads.

### Option B: Postgres in Docker, backend and frontend with hot reload

Start only the database:

```bash
docker compose up -d db
```

Run the backend (interactive docs at `http://localhost:8000/docs`):

```bash
cd backend
uv run uvicorn app.main:app --port 8000 --reload
```

Run the frontend:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The client automatically connects to `http://localhost:8000/api`.

### Seeding historical data

`backend/scripts/seed_local_data.py` loads `backend/data/cleaned_historical_expenses.csv` for `DEV_USER_EMAIL` into whatever database `DATABASE_URL` points at:

```bash
cd backend
uv run python scripts/seed_local_data.py --reset
```

With the Option B `DATABASE_URL` in `backend/.env`, this seeds the Docker Postgres database, which is also the one Option A uses.

### Running the backend tests

The tests need the `db` container running. They create and use a separate `finai_test` database, so your data is not touched:

```bash
docker compose up -d db
cd backend
uv run pytest
```

### Auth source

The `/api/expenses/profile` response reports where the current user came from:

* `local_dev_env`: the local user from `DEV_USER_EMAIL`
* `demo_mode`: frontend fallback when the backend is unreachable
