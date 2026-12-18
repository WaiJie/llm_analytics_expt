# AI Analytics Experimental

A minimal, dataset-driven analytics app with three views: a **Dashboard**, an **Ask AI** chat and a **Data viewer**. The assistant uses **native LLM function calling** — it inspects the schema, writes read-only SQL, computes statistics and asks for charts/tables/KPI cards. There is no RAG, embedding or keyword routing.

## Screenshots

![Dashboard](docs/screenshots/dashboard.jpeg)
*Dashboard - KPIs, filters and the state choropleth.*

![Guided demo](docs/screenshots/guided-demo.jpeg)
*Guided demo - a precomputed walkthrough with SQL, results, a chart and the interpretation.*

![Data viewer](docs/screenshots/data-viewer.jpeg)
*Data viewer - browse the bundled SQLite tables.*

## Stack

- Frontend: React + TypeScript, Vite, Tailwind CSS, shadcn-style UI primitives, Plotly
- Backend: Python + FastAPI, SQLite, Pandas, Plotly
- LLM: any OpenAI-compatible endpoint. Locally: LiquidAI LFM3-1.7B Q4_K_M served by llama.cpp on port 9931 with `--jinja`

## Project layout

```
.
├── api/
│   └── index.py              # Vercel serverless entry point (exports the FastAPI app)
├── backend/                  # FastAPI app, agent loop, SQL tools, tests, seeder
│   ├── main.py
│   ├── seed.py               # Builds the SQLite database from the bundled CSV
│   └── tools/
├── data/
│   ├── database.db           # Bundled read-only SQLite database (Superstore)
│   └── Sample - Superstore.csv.zip
├── src/                      # React + TypeScript + Tailwind + Plotly frontend
├── index.html
├── package.json
├── vite.config.ts
├── requirements.txt          # Runtime Python dependencies
├── requirements-dev.txt      # + pytest / httpx
└── vercel.json               # Vite build, /api/* → FastAPI, SPA fallback
```

## Requirements

- Python 3.12+ and Node 18+
- For local chat, a running llama.cpp server with **LFM3-1.7B Q4_K_M** and **`--jinja`** enabled (required for native tool-call parsing), e.g.:

```powershell
llama-server -hf LiquidAI/LFM3-1.7B-GGUF:Q4_K_M -c 8192 --port 9931 --jinja
```

Verify it with `curl http://127.0.0.1:9931/v1/models` — the model id in the response must match `LLM_MODEL`.

## Local setup

Run these commands from the project root.

```powershell
python -m pip install -r requirements-dev.txt
npm install
Copy-Item .env.example .env    # optional: edit values, then load them into your shell
```

The database at `data/database.db` is bundled with the repo. If it is missing, `backend/seed.py` rebuilds it from `data/Sample - Superstore.csv.zip` on first start (delete `data/database.db` and restart to regenerate).

## Run locally

Two terminals, from the project root:

```powershell
python -m uvicorn backend.main:app --reload --port 8000
```

```powershell
npm run dev
```

Open <http://localhost:5173>. The Vite dev server proxies `/api` to port 8000. You can also run the Vercel entry point directly with `python -m uvicorn api.index:app --reload --port 8000`.

## Deploy to Vercel (one repository, one project)

1. Import this repository into Vercel as a single project. Keep the **Root Directory** at the repository root; the preset is **Vite** (also pinned in `vercel.json`).
2. Vercel runs `npm run build` → `dist/` for the frontend, and deploys `api/index.py` as a Python Function. `vercel.json` rewrites `/api/*` to the function and other paths to the SPA (`index.html`).
3. Add environment variables in **Project Settings → Environment Variables**:
   - `LLM_BASE_URL` — a **public HTTPS** OpenAI-compatible endpoint (the local `http://127.0.0.1:9931/v1` address is not reachable from Vercel),
   - `LLM_MODEL`, `LLM_API_KEY`,
   - optional: `LLM_TEMPERATURE`, `LLM_TOP_K`, `LLM_REPEAT_PENALTY`, `LLM_MAX_TOKENS`, `MAX_TOOL_STEPS`.
   Do **not** set `DB_PATH` or the `*_STORE_DIR` variables on Vercel unless they point to a writable location.
4. Deploy with `vercel` / `vercel --prod` or via Git integration.

What works on Vercel and how:

- The Dashboard and the Data viewer are stateless: the bundled `data/database.db` is read-only and chart specs are returned inline with `/api/dataset/summary`.
- Chat chart specs are attached inline to the chart artifacts (and the tool loop runs inside one function request), so charts render even if a later request lands on another function instance.
- Vercel's project directory is read-only. When the `VERCEL` environment variable is set, runtime stores default to `/tmp/ai-analytics/` (`results`, `conversations`, `charts`). That filesystem is writable per function instance but **ephemeral and not shared** across instances: chat history saved there is best-effort (the chat still answers statelessly). For durable, multi-instance chat history in production, point `CONVERSATION_STORE_DIR` / chart & result stores at shared external storage (e.g. a database or Vercel Blob).
- `vercel.json` sets `maxDuration: 300` on `api/index.py` (adjust to your plan's limit) and excludes frontend/node/test files from the Python function bundle to keep it small.

## How it works

### Tool ecosystem (all invoked by the LLM, never hardcoded intent routing)

| Tool | Purpose |
| --- | --- |
| `get_tables` | List tables and row counts |
| `get_schema` | Columns, types, foreign keys and sample rows; called before SQL |
| `execute_sql` | One read-only SELECT/WITH statement |
| `execute_sql_script` | Several read-only statements in sequence, one call |
| `calculate_statistics` | Descriptive statistics on a stored result |
| `create_plotly_chart` | Custom Plotly JSON spec; pass `result_id` and column names and the backend fills in the data |
| `create_table` | Real HTML table rendered in chat (accepts `result_id` **or** a SQL query) |
| `create_kpi` | Single metric card |

`execute_sql` keeps the full result in a per-conversation **result store** and returns only a `result_id`, columns and a five-row preview. There is **no row cap**: full rows are available to statistics and presentation tools, while the LLM sees only the preview. The system prompt instructs the model to prefer aggregated queries and avoid raw `SELECT *` dumps unless sample rows are explicitly requested. `execute_sql_script` runs several read-only statements in sequence under one time budget and returns a compact result per statement; the last result is the one used for presentation. `create_table` can also take a SQL query directly. Tool results are appended as `role: "tool"` messages and the loop continues until the model answers in plain text (capped at `MAX_TOOL_STEPS`). Unknown tools, malformed arguments and SQL errors are returned **as tool results** so the model can recover.

### Where conversations, results and charts are saved

Locally these live under `data/` (all configurable via environment variables and git-ignored):

- Conversations: `data/conversations/<conversation_id>.json` (`CONVERSATION_STORE_DIR`). They include the LLM message history plus the display messages (tool steps, reasoning, artifacts), so chat history survives a restart.
- Chart specs: `data/charts/<conversation_id>/<chart_id>.json` (`CHART_STORE_DIR`). Chart tools return a `chart_id` and embed the spec in the artifact; the browser can also fetch `GET /api/conversations/{conversation_id}/charts/{chart_id}`. Dashboard charts use stable ids under the `dashboard` conversation. `create_plotly_chart` accepts a `result_id`: any string in a trace data key (`x`, `y`, `labels`, `values`, etc.) that matches a column name is replaced with the stored rows, and traces can also use `x_column`, `y_column` and `aggregation`.
- Query rows: `data/results/<conversation_id>/<result_id>.json` (`RESULT_STORE_DIR`). The in-memory cache is bounded by `RESULT_STORE_SIZE`, but the files remain, so a result id still works after a backend restart. Inspect one with:

```
GET /api/conversations/{conversation_id}/results/{result_id}
```

If the model writes a markdown table in its prose anyway, the chat renderer converts `| ... |` / `|---|` blocks into a real HTML table as a fallback.

### Chat streaming

`POST /api/chat` streams newline-delimited SSE frames: `conversation`, `token`, `reasoning`, `step`, `message`, `done` and `error`. The frontend updates the live turn as frames arrive. Tool invocations appear as expandable step cards, and the model's `reasoning_content` is kept under a collapsible **Thinking** disclosure on each assistant message.

### Safety

- SQLite is opened read-only and an authorizer denies writes, DDL, `ATTACH`, transactions and other non-read actions (read-only pragma table functions used for schema discovery are the sole exception).
- `execute_sql` accepts one statement; `execute_sql_script` splits and executes several read-only statements in order. Both allow `SELECT`/`WITH` only, with a progress-handler query timeout (`SQL_TIMEOUT_MS=1000` by default). No row cap is applied.

### Configuration

Copy `.env.example` and export the variables in your shell (or use your usual env loader). Key ones: `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TEMPERATURE`, `LLM_TOP_K`, `LLM_REPEAT_PENALTY`, `MAX_TOOL_STEPS`, `DB_PATH`, `SQL_TIMEOUT_MS`, `RESULT_STORE_SIZE`. The LLM layer (`backend/llm.py`) is isolated so another OpenAI-compatible provider can be swapped in.

## Tests

```powershell
python -m pytest -q backend/tests
```

Optional live check against the running local model:

```powershell
$env:RUN_LLM_TESTS = '1'
python -m pytest -q backend/tests/test_llm_smoke.py
```

## Swapping the dataset

Replace `data/database.db` with another SQLite file (or point `DB_PATH` at one). Discovery, SQL, statistics and presentation tools are schema-agnostic; only the dashboard's predefined queries in `backend/main.py` are dataset-specific.
