# FinAI

A local expense tracker that imports my spreadsheets and receipt photos, and answers questions about my spending in chat.

## Problem
I kept six years of expenses in spreadsheets with inconsistent categories and one sheet per month, so a question like "how much did I spend on groceries last winter?" had no quick answer. FinAI cleans those files into one PostgreSQL table, reads new receipts from photos, and lets me query everything from a dashboard or a chat agent.

## Architecture
```mermaid
flowchart LR
    UI[React dashboard] -->|upload, add, list| EXP[Expenses API]
    UI -->|question| CHAT[Chat API]
    EXP -->|receipt photo| GEM[Gemini 2.5 Flash]
    EXP -->|cleaned rows| DB[(PostgreSQL)]
    EXP -->|receipt image| FILES[(Uploads folder)]
    CHAT -->|key set| AGENT[LangGraph agent]
    CHAT -->|no key or agent error| RULES[Rule-based fallback]
    AGENT <--> GEM
    AGENT --> TOOLS[Query tools]
    TOOLS -->|read-only SQL| DB
    RULES --> DB
```

- **React dashboard:** shows monthly, yearly and seasonal spending. The charts are plain SVG, so there is no chart library to maintain. If the backend is unreachable, it switches to demo data.
- **Expenses API:** FastAPI endpoints that import CSV and Excel files, including workbooks with one tab per month such as `JAN_2025`. It maps misspelled categories to one name and skips the monthly total rows.
- **Receipt reading:** Gemini returns the merchant, category, amount and date as structured JSON. The dashboard shows the result for me to confirm before it is saved.
- **LangGraph agent:** picks a tool for each question. Its prompt tells it to ask first when a question could mean either one purchase or a category total, such as "what's the most expensive thing I bought?"
- **Query tools:** two tools run fixed, parameterized queries for transactions and totals. A third lets Gemini write SQL for anything else, and rejects a query that isn't a `SELECT`, contains a write keyword, or doesn't include my user ID.
- **Rule-based fallback:** answers simple questions about totals, categories and the largest expense when there is no Gemini key or the agent fails.
- **PostgreSQL:** the only database, used by both the app and the tests, so a query that passes in tests runs on the same engine in the app.

## Evaluation
Not evaluated yet. I haven't measured how accurately the agent answers questions or how well Gemini reads receipts.

## What broke and what I changed
Not written up yet.

<details>
<summary><b>Setup and environment variables</b></summary>

### Setup
Requires [uv](https://docs.astral.sh/uv/), Node.js (20.19+ or 22.12+), and Docker. A Gemini API key is optional.

```bash
git clone https://github.com/Magesh-Sundaravel/FinAI.git
cd FinAI

cat > backend/.env <<'EOF'
DEV_USER_EMAIL=you@example.com
DATABASE_URL=postgresql://finai:finai@localhost:5432/finai
GEMINI_API_KEY=
EOF

docker compose up -d db
(cd frontend && npm install)
(cd backend && uv sync && uv run pytest)
```

The tests create and use a separate `finai_test` database, so they don't touch saved expenses.

Run the project in two terminals, both starting from the repo root:

```bash
cd backend && uv run uvicorn app.main:app --port 8000 --reload
```

```bash
cd frontend && npm run dev
```

The dashboard is on `http://localhost:5173` and the API docs are on `http://localhost:8000/docs`.

Or with Docker, which serves the dashboard and the API on `http://localhost:8080`:

```bash
docker compose up --build
```

`docker compose down` stops it. Adding `-v` also deletes the saved expenses and receipt images.

### Environment variables
Set these in `backend/.env`. Values in that file override the shell. `TEST_DATABASE_URL` is the exception.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `DEV_USER_EMAIL` | Yes | None | The single local user. Without it the API returns 401. |
| `DATABASE_URL` | Outside Docker Compose | Set by Compose for the app container | Main PostgreSQL connection. |
| `READONLY_DATABASE_URL` | No | `DATABASE_URL` | Connection for chat queries, for example with a read-only database user. |
| `GEMINI_API_KEY` | No | None | Turns on receipt reading and the LangGraph agent. |
| `TEST_DATABASE_URL` | No | `finai_test` on `localhost:5432` | Test database. Its name must end in `_test`, because the tests drop all tables. Set it in the shell, not in `backend/.env`. |

</details>
