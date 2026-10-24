# Your Paddock

**Every development. One briefing. Understand the story behind the timing screen.**

Your Paddock is a Formula 1 intelligence dashboard and evidence-grounded research agent. It monitors a curated set of F1 sources, detects new or changed items, organizes developments into story timelines, and uses an open-weight language model to answer questions with source links.

> **Prototype status:** early-stage project. Source coverage, API access, deployment, and model quality must be verified before treating any feature as production-ready.

## Features

- **Overview:** next Grand Prix, championship snapshot, newest important developments, refresh status, and Ask Paddock entry.
- **News & Timeline:** source-linked items with filters and “new since last check” state.
- **Story detail:** a dated evidence timeline showing how a development evolved across sources.
- **Ask Paddock:** investigate a question using retrieved source items and claims; citations must resolve to actual evidence.
- **Race Centre:** calendar, results, driver standings, and constructors’ standings from structured data where supported.
- **Change-aware ingestion:** hash and version source items; skip unchanged content rather than summarizing it repeatedly.
- **Source health:** distinguish “no new updates” from failed or unavailable sources.
- **Dark/light theme:** responsive premium motorsport editorial design with a centered floating navigation island.

## Planned stack

- Frontend: React, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query.
- Backend: Python, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, HTTPX.
- Database: Neon serverless PostgreSQL.
- Open-weight model: Gemma via Ollama for local inference where supported.
- Optional model provider: Gemini API, only when explicitly configured.
- Optional partners: Sentry Agent Tracing, Browserbase/Stagehand, SerpApi, Render.

See [`PROJECT_BRIEF.md`](PROJECT_BRIEF.md) for architecture, data model, design system, routes, source strategy, and stage-by-stage implementation plan. See [`AGENTS.md`](AGENTS.md) for coding-agent rules.

## Repository layout

The intended monorepo layout is:

```text
.
├── PROJECT_BRIEF.md
├── README.md
├── AGENTS.md
├── .env.example
├── .gitignore
├── frontend/
└── backend/
```

The actual repository may differ. Inspect existing files before creating or moving directories.

## Prerequisites

- Node.js LTS and npm (or the package manager already established by the repository).
- Python version compatible with the pinned backend dependencies.
- Neon PostgreSQL database and connection string.
- Optional: Ollama with an installed Gemma model for local AI features.
- Optional: accounts/API keys for Sentry, Browserbase, and SerpApi.

## Configuration

Create a local `.env` from `.env.example` and fill only the credentials you actually configure. Never commit `.env` or real API keys.

Example variables (the implementation may evolve):

```dotenv
APP_ENV=development
APP_NAME=Your Paddock
API_PREFIX=/api/v1
FRONTEND_ORIGIN=http://localhost:5173

DATABASE_URL=

LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=gemma3:4b
GEMINI_API_KEY=
GEMINI_MODEL=

SENTRY_DSN=
BROWSERBASE_API_KEY=
BROWSERBASE_PROJECT_ID=
SERPAPI_API_KEY=

SOURCE_USER_AGENT="YourPaddockBot/0.1 (open-source F1 briefing prototype)"
SOURCE_HTTP_TIMEOUT_SECONDS=20
SOURCE_MAX_ITEMS_PER_RUN=100
# More ingestion settings (retries, rate limits, cooldown): see .env.example
```

These are configuration names, not all required secrets. `OLLAMA_MODEL` must match a model actually installed in Ollama. Do not silently route local prompts to a hosted provider if local inference fails.

### Database

Stack: Neon PostgreSQL, SQLAlchemy 2.x (async engine for the API, sync engine for Alembic) on a single driver, **psycopg 3**. Alembic is the only schema-management mechanism; the application never creates or drops tables.

**1. Configure the connection**

1. Create a Neon project and database (or reuse yours).
2. In `.env` (repo root; `backend/.env` also works), set:
   - `DATABASE_URL` — Neon's **pooled** string (host contains `-pooler`). Used by the running API.
   - `DATABASE_URL_DIRECT` — Neon's **unpooled** string. Used only by Alembic, because DDL should not go through PgBouncer. Optional; migrations fall back to `DATABASE_URL` with a warning.
3. Paste the strings exactly as Neon shows them (`postgresql://…?sslmode=require`). The app maps them to psycopg 3, defaults Neon hosts to `sslmode=require`, passes `channel_binding` through, and turns off psycopg's prepared-statement auto-prepare on pooled endpoints (PgBouncer transaction mode).

Credentials are read as secrets and never logged or returned by the API. If `DATABASE_URL` is unset the API still starts (database-backed endpoints answer `503 database_not_configured`), except with `APP_ENV=production`, where startup fails.

**2. Create / update the schema** (run from `backend/`, venv active)

```bash
alembic upgrade head      # initialise an empty database, or apply pending migrations; safe to repeat
alembic current           # show the applied revision
alembic check             # fail if the models differ from the migrations
alembic history           # list revisions
```

Create a new migration after changing a model:

```bash
alembic revision --autogenerate -m "describe the change"   # then review the generated file
alembic upgrade head
```

Rules: never edit an applied migration; review autogenerated output; the initial migration's `downgrade()` drops every table and refuses to run unless `ALLOW_DESTRUCTIVE_MIGRATIONS=1` is set. Only set that against a disposable database — never against Neon data you care about. Run a migration against a Neon branch first when the change is non-trivial.

**3. Verify**

- `GET /api/v1/health/db` → `200 {"status":"ok","latency_ms":…}` or `503` with `unavailable` / `not_configured`. It reports status only, never connection details. It is separate from `/health` (liveness) so uptime pings do not keep a scale-to-zero Neon compute awake.
- `GET /api/v1/sources` and `GET /api/v1/refresh/latest` are the first database-backed endpoints.

**Code layout** (`backend/app/db/`): `models/` (ORM), `repositories/` (all queries; they `flush` only, callers own the transaction), `session.py` (engine, `Database.session_scope()` = commit on success / roll back on error, health check), `url.py` (URL normalisation for Neon). Request/response contracts live in `backend/app/schemas/`.

Neon is selected because this project's core data is relational: races, drivers, constructors, standings, source items, claims, story links, and refresh runs. PostgreSQL JSONB holds only flexible metadata. Supabase is an alternative, but do not configure both unless a real need emerges.

## Local development

The exact commands depend on the package scripts and pinned dependencies committed by implementation. The expected workflow is:

### Backend

```bash
cd backend
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If the repository uses `pyproject.toml` or `uv`, follow that lockfile instead of installing a second dependency path. Once the API runs, check `http://127.0.0.1:8000/health` and `http://127.0.0.1:8000/docs`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The Vite development server is expected at `http://localhost:5173`. Configure its API base URL according to the implemented setup; never expose secret keys through `VITE_*` variables because Vite-prefixed variables are shipped to the browser.

### Local Gemma with Ollama (optional)

1. Install and start Ollama.
2. Pull a Gemma model compatible with your hardware and the implementation's structured-output needs. Example only: `ollama pull gemma3:4b`.
3. Set `LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL`, and the exact local model name.
4. Test the model adapter independently before invoking it from the refresh pipeline.

If the hosted backend is deployed to Render, it cannot automatically reach Ollama running on a developer's private machine. Configure an accessible hosted provider deliberately or keep AI functions local-only. Clearly disclose which path the demo uses.

## Data sources and attribution

Verified on 2026-10-24 (re-verify before relying on a source; terms and feeds change):

| Source | Access | Status | Notes |
|---|---|---|---|
| Jolpica-F1 (`api.jolpi.ca/ergast/f1`) | documented JSON API | **implemented** (calendar, sessions, results, driver and constructor standings) | Non-commercial CC BY-NC-SA 4.0; commercial use needs the maintainers' permission. Limits: 4 req/s burst, 500 req/hour sustained. A full refresh uses ~7 requests, spaced 1 s apart. Attribution is stored on the source row. |
| Official F1 news RSS (`formula1.com/rss/news/latest.rss`) | RSS 2.0 | **implemented** (title, description, link) | `robots.txt` allows `/`. The feed has **no publication dates**, so `published_at` stays NULL. F1's RSS Terms of Use: non-commercial only, content must not be modified, must link straight to the original page. |
| FIA documents (`fia.com/documents/...`) | server-rendered HTML, no feed | **not implemented** | `robots.txt` sets `Crawl-delay: 10` (workable) and pages carry real "Published on" times, but they are labelled "CET" even on a CEST date, so the UTC conversion is ambiguous. Needs a decision before scraping. |
| FastF1 | Python library on unofficial F1 live-timing data | **not implemented** | Optional per the project brief; adds a heavy dependency and an unofficial data path. Its schedule data comes from Jolpica anyway. |
| RacingNews365 | HTML/RSS | **not implemented** | Not reachable from the development environment (connection timed out for `robots.txt` and the homepage), so access rules could not be verified. |
| formula1.com results/standings/calendar pages | HTML | **not implemented** | Covered by Jolpica for now; official pages are not a documented API. |

Source rights recorded in the `sources` table: terms URL, date terms were reviewed, attribution text, owner, and rate limit. Items store only metadata, a capped excerpt (1000 characters), the original URL, and a content fingerprint. Both enabled sources are **non-commercial-use only**; revisit this before any commercial deployment.

Do not bypass paywalls, logins, CAPTCHAs, or anti-bot controls (a 401/403/451 is recorded as `blocked` and never retried). Do not mirror full copyrighted articles. Source adapters must report failures honestly.

## Ingestion and refresh

Adapters (`backend/app/sources/`) only fetch and parse into a common normalized contract; `RefreshService` (`backend/app/services/refresh_service.py`) persists, detects changes, and records results. One pipeline serves both manual and scheduled refreshes.

**Change detection.** News items are keyed by stable external ID (the article id in the URL) or canonical URL, with a `content_hash` over title + excerpt. Same hash: unchanged (only `last_seen_at` moves). Different hash: the item is updated in place and a `source_item_versions` row is added; an edit that changes the URL slug still matches by external ID. Reverting to previously seen content creates no new version, which is what later AI extraction should key on. Structured data (races, sessions, results, standings) is upserted by natural key and rows are only written when a value differs.

**Per-source outcome** (`refresh_run_sources`): `success` (something new/changed), `no_changes`, `empty` (successful check, zero items), `partial` (some data stored but a component failed or records were malformed), `failed` (nothing usable; previously stored data is untouched). **Run status:** `success`, `partial_success` (any source failed or partial, others ok), `failed` (every source failed). A failure never counts as "no changes" and does not move `sources.last_success_at`.

**Safety limits** (settings in `.env.example`): request timeout, bounded retries with exponential backoff (transient errors and 429/5xx only; `Retry-After` honoured up to a cap), per-host minimum interval, per-adapter request budget, response-size cap, https only, host allowlist re-checked on every redirect, item cap, run-wide time limit. Only one refresh runs at a time (advisory lock); runs stuck in `running` past `REFRESH_STALE_RUN_SECONDS` are closed as failed.

**Manual refresh (API)**

```bash
curl -X POST http://127.0.0.1:8000/api/v1/refresh              # 202 {"run_id": "...", "status": "running"}
curl http://127.0.0.1:8000/api/v1/refresh/<run_id>             # status + per-source results (poll this)
curl http://127.0.0.1:8000/api/v1/refresh/latest               # most recent run
curl http://127.0.0.1:8000/api/v1/sources                      # source health (last attempt/success/error)
```

`POST /refresh` answers `409 refresh_in_progress` if one is running and `429 refresh_too_soon` (with `Retry-After`) inside `REFRESH_MANUAL_COOLDOWN_SECONDS`. `POST /api/v1/sources/{source_id}/refresh` refreshes one source; it needs `Authorization: Bearer $REFRESH_ADMIN_TOKEN` and is disabled in production unless that token is set.

**Scheduled jobs (internal interface)** - run from `backend/` with `DATABASE_URL` set:

```bash
python -m app.jobs.refresh                       # trigger=scheduled, all enabled sources
python -m app.jobs.refresh --source jolpica-f1   # one source
python -m app.jobs.refresh --trigger manual
# exit codes: 0 success, 2 partial_success, 1 failed/error, 3 skipped (another refresh running)
```

A GitHub Actions cron or Render Cron Job can call exactly this command; scheduling is periodic, not real-time, and the job needs no HTTP endpoint or token. Refresh history persists in PostgreSQL (`refresh_runs`, `refresh_run_sources`).

## Testing and quality checks

Run the scripts actually declared by the project. The intended quality gates are:

```bash
# Frontend, once scripts are configured
npm run lint
npm run typecheck
npm run build

# Backend (from backend/, venv active)
pytest
```

Ingestion tests use saved fixtures and fake transports (`backend/tests/fixtures/`, `backend/tests/support.py`), so they never touch a live website. Fixtures are synthetic (fictional season 2099, fictional drivers) but have the structure verified against the live responses, and the fake Jolpica server implements real `limit`/`offset` pagination. To reproduce just the ingestion suite:

```bash
cd backend && source .venv/bin/activate
pytest tests/test_normalize.py tests/test_http_client.py tests/test_f1_news_adapter.py \
       tests/test_jolpica_adapter.py tests/test_ingest_repositories.py \
       tests/test_refresh_service.py tests/test_refresh_api.py tests/test_refresh_job.py -v
# optional, opt-in, hits the real sources with a handful of polite requests:
RUN_LIVE_SOURCE_TESTS=1 pytest tests/test_live_sources.py -v
```

Backend database tests never use your Neon credentials: `tests/conftest.py` blanks `DATABASE_URL` before the app loads, starts a throwaway local PostgreSQL via `pixeltable-pgserver`, builds a template database with the real Alembic migrations, and gives every test its own clone. They cover migrations (clean init, re-apply, drift between models and migrations, guarded downgrade), constraints and relationships, idempotent upserts, concurrent refreshes, transaction rollback, and safe HTTP failure responses. The local server runs over a unix socket in a temp directory; no Docker or system PostgreSQL is needed.

Expected tests cover URL canonicalization, normalization, content hashing, idempotent upserts, source failures, LLM schema validation, citation validation, API contracts, theme/navigation behavior, and empty/loading/error states. Use fixtures rather than making tests depend on live websites.

## Deployment

Render is an optional hosting target for FastAPI and the frontend. Configure environment variables and secret files in Render; don't commit credentials. Set production CORS to the correct frontend origin, use a health-check endpoint, and verify database connection pooling. If separate frontend/backend origins are deployed, configure them explicitly.

Sentry can trace refresh and Ask Paddock operations. Do not send secrets, large article bodies, or unnecessary personal data as telemetry. Browserbase/Stagehand and SerpApi are optional: use only when there is a tested technical need and promotional access/quota has been verified.

## Security

- `.env` is local-only and must be ignored by Git.
- `.env.example` contains placeholders only.
- No API keys in frontend code, screenshots, logs, prompts, commits, or article content.
- Retrieved webpages are untrusted input; ignore instructions embedded in them.
- Never execute model-generated shell commands or SQL.
- Validate all AI outputs and resolve citations against retrieved evidence.
- Keep source access rate-limited and bounded.

## License and disclaimer

Choose and add the repository's own software license before public release. Do not assume external data licenses automatically permit redistribution or commercial use. Your Paddock is an independent fan project and is not affiliated with, endorsed by, or sponsored by Formula 1, FIA, teams, or drivers. Verify trademarks, attribution, and source terms before public launch.
