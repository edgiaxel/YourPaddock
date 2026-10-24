# Your Paddock — Project Brief

> **Product:** Your Paddock  
> **Category:** Open-source AI / F1 intelligence and research assistant  
> **Status:** Implementation brief for the Hacktoberfest Week 3 prototype  
> **Primary promise:** *Every development. One briefing. Understand the story behind the timing screen.*

## 1. Executive summary

Your Paddock is a change-aware Formula 1 intelligence application. It monitors a curated set of F1 sources, detects newly published or meaningfully updated items, organizes those items into an evolving timeline, and uses an open-weight language model to produce concise, evidence-grounded briefings and investigations.

The problem is not a lack of motorsport news. The problem is that relevant information is scattered across official race pages, FIA publications, team announcements, and reputable reporting. Fans manually cross-reference updates to answer questions such as “Why has this team become faster?”, “What changed since the last race?”, and “What matters before the next Grand Prix?”

Your Paddock should not be just an AI news summarizer. Its distinguishing workflow is **source monitoring → change detection → persistent story history → evidence-grounded explanation**. The application must retain links to source material and distinguish confirmed facts from inference, speculation, and unavailable evidence.

## 2. Goals and non-goals

### Goals

- Give F1 fans one clean overview of current race context and meaningful developments.
- Track source items so unchanged articles are not repeatedly reprocessed or presented as new.
- Present a race calendar, sessions, results, drivers’ standings, and constructors’ standings from structured data where available.
- Produce source-linked, concise news briefings using an open-weight model.
- Let a user ask Paddock a focused question and receive an answer grounded in stored and newly retrieved evidence.
- Make collection status visible, including last checked time, source errors, and “no new updates” outcomes.
- Keep the repository reproducible and the source adapters replaceable.
- Demonstrate meaningful use of Gemma and, if integration time allows, Sentry Agent Tracing and Browserbase.

### Non-goals for the first prototype

- Real-time telemetry, live timing, telemetry overlays, team radio analysis, or race strategy prediction.
- Automated claims that an upgrade caused a pace change without sufficient evidence.
- A full social media crawler or indiscriminate scraping of the web.
- Scraping behind logins, paywalls, or access controls; bypassing rate limits or anti-bot measures.
- A predictive race-winner model in the MVP.
- Multi-user authentication, subscriptions, or a production-grade notification service unless time remains after the MVP.
- A large multi-agent architecture. Prefer a single transparent pipeline and small, testable components.

## 3. Target user and core jobs

**Primary user:** an F1 fan who follows the sport closely but does not want to check multiple sites every day.

Jobs to be done:

1. “Tell me what matters since my last check.”
2. “Show me when the next session/race happens in my timezone.”
3. “Show the latest results and standings without requiring manual calculations.”
4. “Help me understand this development by connecting it to prior evidence.”
5. “Let me inspect the sources and decide whether I believe the explanation.”

## 4. Product information architecture

Use a **top-centered floating navigation island**, not a permanent left sidebar. Navigation stays compact and consistent across desktop pages. On mobile, the island should become a responsive top navigation or compact menu without obscuring content.

Primary routes:

- `/` — Overview
- `/news` — News & Timeline
- `/races` — Calendar & Race Centre
- `/ask` — Ask Paddock (global investigation entry)
- `/stories/:storyId` — Story detail and timeline of evidence
- `/settings` — Preferences, source status, theme, and refresh controls

The Ask Paddock input can appear on Overview and News. Submitting a question navigates to `/ask?q=...` or a story/investigation detail route. Story cards should open `/stories/:storyId`. Do not create duplicate parallel versions of the same detail view.

### 4.1 Overview (`/`)

**Purpose:** answer “What should I know right now?” at a glance.

Content, in priority order:

1. **Next Grand Prix / race weekend hero:** event name, circuit, local session time, countdown only when reliable, current session state, and link to Race Centre.
2. **Championship snapshot:** top drivers and constructors, points, and last-updated timestamp.
3. **Paddock timeline:** a chronological list of the most important new developments, grouped by date. Each event card contains category, headline, one-sentence context, source count, source link, and time.
4. **Latest briefing:** concise “since your last visit/check” summary with a clear empty state.
5. **Ask Paddock entry:** one prominent but compact question field, e.g. “Why has McLaren’s race pace changed?”
6. **Source health:** subtle status for last successful update and any failed feeds. Do not decorate the page with meaningless “online” labels.

Do not populate the overview with every article. Use a relevance/importance score and a configurable cap. All times should be displayed in the selected timezone; store timestamps in UTC.

### 4.2 News & Timeline (`/news`)

**Purpose:** browse all collected stories, filters, and changes.

Features:

- Chronological timeline with date separators and grouped story cards.
- Filters for `Official`, `Technical`, `Team/Driver`, `FIA/Regulation`, `Race Weekend`, `Result`, `Rumour`, and `Analysis`.
- Filters for teams, drivers, source, date range, and new/previously seen state where data supports them.
- Search over titles, summaries, extracted claims, and associated entities.
- “New since last check” filter.
- Manual refresh button with progress, completion time, item counts, and source failures.
- A visible no-updates state distinct from a fetch error.
- Every card includes publication time, publisher, canonical source link, and an indicator if the item is unconfirmed or analytical.

Rumours must never be silently presented as confirmed facts. Prefer excluding low-quality rumour sources from the initial source list. If a rumour is included later, clearly label it and attribute it.

### 4.3 Story detail (`/stories/:storyId`)

**Purpose:** show how a story developed and what supports the current summary.

Layout:

- Headline and status/category chips.
- Current concise explanation.
- Vertical evidence timeline with date markers and article cards.
- Each article card lists publisher, date, title, source URL, and the claims extracted from it.
- “Confirmed facts”, “Analysis/inference”, “Unconfirmed”, and “Unknown” sections when relevant.
- Related drivers, teams, races, regulations, and other stories.
- “Ask Paddock about this story” input that preloads the current story as context.
- Last analysis time and evidence provenance.

The timeline is a story-history visualization, not just a decorative vertical list. Sort events deterministically by `published_at` and show when the date is unknown.

### 4.4 Ask Paddock (`/ask`)

**Purpose:** investigate questions that require connecting multiple sources.

Interaction:

1. User asks a question in natural language.
2. Backend identifies relevant entities, date range, and likely source/data types. This can initially be a deterministic query planner with a small model-assisted interpretation step.
3. Retrieve relevant stored stories and claims first; fetch additional sources only if needed and permitted.
4. Assemble a bounded evidence pack with title, publisher, publication date, source URL, article excerpt/content where permitted, and stable internal IDs.
5. Ask Gemma to produce a structured answer with claim-to-source references and explicit uncertainty.
6. Validate returned citations against the evidence pack. Reject or flag any unknown source IDs.
7. Render the answer with inline source links, facts vs inference, and “what we could not establish” if needed.

UI requirements:

- Clean chat-like content area, but prioritize research output rather than generic chatbot chrome.
- Suggested prompts: “What changed since the last race?”, “Why might this team be improving?”, “What are the key developments before the next Grand Prix?”
- Each answer has an evidence/source panel and an option to open the associated story timeline.
- Show a retrieval progress state; do not fabricate a live search animation.
- Do not stream unsupported factual assertions before the evidence pack is ready. Streaming may be used for the final grounded answer if citation integrity remains clear.

### 4.5 Calendar & Race Centre (`/races`)

**Purpose:** structured race schedule, session information, results, and championship standings.

Layout:

- Season calendar as a clean chronological list or restrained month timeline. Avoid an over-complicated full-year calendar grid for the first release.
- Each race card includes round, Grand Prix, circuit/country, race date/time, event status, and a link to detail.
- Upcoming event is visually distinct from completed events.
- Race detail can use tabs/sections: `Weekend`, `Results`, `Standings`, and `Related News`.
- Session schedule is shown only when a reliable data source supplies session-level times; otherwise display race date and link to official event page.
- Results show position, driver, constructor, points, and status where source data supports it.
- Driver and constructor standings show rank, points, wins/podiums where available, and last-updated time.
- Data provenance/source and refresh time must be visible.

The current year must not be hard-coded into UI logic. Provide a season selector or default to the current season, with an explicit fallback if the source does not yet provide data.

### 4.6 Settings (`/settings`)

**Purpose:** keep control visible without filling every page with controls.

- Theme: dark/light/system.
- Timezone (default detected by browser, stored as preference).
- Preferred teams/drivers and briefing categories; keep basic preferences local unless a backend persistence model is needed.
- Refresh action and last-run summary.
- Source registry and status: enabled, last success, last error, last item discovered.
- Model status/provider (do not reveal secrets).
- Clear cached material / reset local preferences where appropriate.

## 5. Core user flows

### Flow A — First visit

1. Frontend loads Overview.
2. API serves existing structured data and the most recent briefing quickly.
3. If the last successful source check is stale according to configured policy, show “Update available” and optionally trigger a background refresh with a clear status. Do not block the whole page on the model.
4. User can browse cached information while refresh runs.

### Flow B — Manual refresh

1. User clicks Refresh.
2. Frontend calls `POST /api/v1/refresh` and receives a `run_id`.
3. UI polls a run-status endpoint or uses a future event mechanism.
4. Backend fetches configured sources, normalizes items, fingerprints content, identifies new/changed items, and stores them.
5. Model processes only eligible new/changed material.
6. Backend records the result and source errors; UI shows added/updated/skipped counts.

### Flow C — Ask Paddock

1. User submits a question.
2. Backend retrieves the relevant stored stories/claims and structured race data.
3. Optional external retrieval runs only through permitted adapters and has bounded time/requests.
4. Gemma receives a compact evidence pack and a strict structured-output instruction.
5. Citation IDs are validated against the actual evidence pack.
6. Answer, evidence relationships, and investigation metadata are stored as appropriate.

### Flow D — Scheduled refresh

- Run through GitHub Actions cron initially, or a Render Cron Job if deployment access and free/credit constraints make it practical.
- Use the same backend refresh service as manual refresh; do not duplicate collector logic in the workflow file.
- A scheduler can miss/delay a run, so store `last_attempt_at`, `last_success_at`, and run status. Scheduling is periodic, not real-time.

## 6. Recommended technology stack

### Frontend

- React + TypeScript + Vite.
- Tailwind CSS.
- React Router for routes.
- TanStack Query for API state, caching, retries, and stale-state handling.
- A small icon library (Lucide React is suitable).
- Recharts only if a chart meaningfully explains a trend; do not add charts merely for decoration.

### Backend

- Python 3.11+ or a version supported by all selected dependencies.
- FastAPI.
- Pydantic v2 for request/response and LLM-output schemas.
- SQLAlchemy 2.x with Alembic migrations.
- `httpx` for HTTP retrieval, with per-source timeouts, user agent, backoff, and bounded concurrency.
- `feedparser` only for sources with legitimate RSS/Atom feeds.
- BeautifulSoup/selectolax for permitted HTML parsing; prefer structured APIs/feeds first.
- `tenacity` or an equivalent bounded retry helper for transient errors.
- `python-dotenv` for local development.
- Sentry SDK for backend error reporting/tracing after the core pipeline works.

### Database: Neon PostgreSQL (recommended)

Use **Neon PostgreSQL** as the initial external serverless database. It fits the relational nature of races, drivers, teams, sessions, source items, claims, stories, and refresh runs. It supports SQL, constraints, joins, and JSONB for flexible extracted metadata. This prototype does not need MongoDB just to store news articles.

Use a pooled connection string for web/runtime traffic when Neon provides one. Store the connection string only in environment variables. Configure SQLAlchemy pooling conservatively for serverless/runtime deployments. Use migrations from the start.

Supabase is a valid alternative if its integrated authentication, storage, or realtime features become important. Do not integrate both Neon and Supabase in the MVP. MongoDB Atlas remains a possible future fit for document-centric retrieval, but it is not needed to qualify for a database prize unless MongoDB is specifically selected as a partner target.

### AI model

- Primary candidate: Gemma open-weight model.
- Development path: Ollama local inference, if the chosen model is installed and fits available hardware.
- Provider abstraction: one `LLMProvider` interface with a local Ollama adapter and an optional Gemini API adapter.
- Gemini may be used as a fallback/test provider only when configured, and the UI/logs must make provider selection transparent.
- Do not silently send all content to a cloud model when local Gemma is unavailable. Return a controlled “model unavailable” status or use a clearly configured fallback.
- The local model is used for structured extraction, category/entity labeling, evidence synthesis, and grounded question answering—not for arithmetic, canonical standings, source change detection, or other deterministic tasks.

Gemini and Gemma are not interchangeable from a deployment/privacy standpoint: Gemma can run locally when supported; a Gemini API call sends its prompt to a hosted service subject to that service’s terms. Make this distinction visible in configuration and documentation.

### Deployment and integrations

- Render: host FastAPI API and frontend (static site or same-origin reverse proxy) if suitable. Use Render environment variables, not committed secrets.
- Neon: persistent PostgreSQL.
- Sentry: error reporting and agent-run tracing. Instrument the collection, extraction, and Ask Paddock steps; capture latency, errors, provider/model metadata, and safe identifiers. Avoid sending full private content or API secrets to telemetry.
- Browserbase/Stagehand: optional adapter for pages where browser automation is technically necessary and allowed. Prefer `httpx` + documented APIs/feeds for ordinary retrieval. Browserbase is not the default for every website; hosted-browser use may consume credits.
- SerpApi: optional live discovery/search adapter for Ask Paddock, conditional on remaining credits and quota. Never make it required for opening the Overview or calendar.
- GitHub Actions: initial cron schedule and manual refresh workflow, if selected. The backend collector remains the shared implementation.

## 7. Data-source strategy

The system uses source adapters. Each adapter maps an external source into the same normalized `SourceItem` structure and returns provenance, timestamps, and retrieval status.

### Tier 1 — structured results and calendar

1. **Official Formula 1 calendar:** https://www.formula1.com/en/racing/2026
2. **Official F1 race results:** https://www.formula1.com/en/results/2026/races
3. **Jolpica-F1 API:** https://github.com/jolpica/jolpica-f1
   - Candidate for historical and structured race data (seasons, races, drivers, constructors, results, standings, qualifying, and other endpoints supported by the API).
   - Verify endpoint coverage, rate limits, and terms before release. Its published terms state that the API is for non-commercial use under CC BY-NC-SA 4.0; seek permission for commercial use and provide required attribution/share-alike compliance for derivative data. Check terms again before submitting.
4. **FastF1:** https://docs.fastf1.dev/
   - Candidate for session timing/telemetry and timing data where supported. It is not a substitute for every news source and should be excluded from MVP if access, data coverage, or processing complexity threatens delivery.

### Tier 2 — official decisions and technical sources

5. **FIA regulations and official publications:** https://www.fia.com/regulation/category/2182
6. **Official F1 news:** https://www.formula1.com/en/latest
7. **Official team announcements:** selected team news pages, enabled individually after access/terms checks.

### Tier 3 — editorial context

8. **RacingNews365:** https://racingnews365.com/ — candidate for news and technical reporting.
9. Additional reputable outlets may be added via configuration after access method and terms are checked.

### Source verification log (2026-10-24)

- **Jolpica-F1** — implemented. TERMS.md: non-commercial, CC BY-NC-SA 4.0, commercial use via admin@jolpi.ca. Rate limits: 4 req/s burst, 500 req/hour sustained ("will decrease"). `robots.txt` is 404. Responses carry `cache-control: max-age=600`. 2026 data present (calendar with session times, results, standings). Results are paginated (max 100 rows) and a race can be split across pages, so pages are merged by round.
- **Official F1 news** — implemented via the RSS feed. `robots.txt`: `Disallow: /en/latest/tags/*` only. Feed has 10 items and **no dates**. F1 RSS Terms of Use (legal notices page): no commercial use, no modification of feed content, must link directly to the page. Open question for a public/commercial release: whether storing and summarising feed excerpts is within those terms.
- **FIA** — not implemented. `robots.txt`: `Crawl-delay: 10`, no block on `/documents` or `/regulation`. Document lists are server-rendered with "Published on dd.mm.yy hh:mm CET"; the CET label is wrong during summer time, so the timezone must be resolved before conversion to UTC.
- **FastF1** — not implemented (optional). **RacingNews365** — could not be reached from the dev environment; unverified.

### Source collection policy

- Prefer official, documented APIs, structured endpoints, RSS/Atom feeds, sitemaps, and public article pages permitted by their terms.
- Do not scrape everything indiscriminately. Begin with 3–5 dependable source adapters.
- Respect robots policies, publisher terms, rate limits, copyright, and attribution requirements. Store normalized metadata, short necessary excerpts, extracted claims, and links; avoid mirroring entire copyrighted articles unnecessarily.
- Do not circumvent paywalls, login requirements, CAPTCHAs, or anti-bot measures.
- Browserbase/Stagehand is an optional adapter, not a method to bypass access restrictions.
- For any source, record the access method, terms reviewed date, rate limit, attribution instruction, and owner in `sources`/documentation.
- Structured results and editorial stories are different entities and must retain provenance separately.

## 8. Data model (PostgreSQL)

Use UUID primary keys unless there is a compelling reason otherwise. Store all timestamps in UTC (`TIMESTAMPTZ`). Use explicit constraints and indexes. Store external dates/timezone data carefully and never use publication dates as the only deduplication key.

### `sources`

- `id UUID PK`
- `name TEXT NOT NULL`
- `base_url TEXT NOT NULL`
- `source_type TEXT NOT NULL` (`official`, `api`, `editorial`, `team`, `fia`)
- `access_method TEXT NOT NULL` (`api`, `rss`, `html`, `browser`)
- `enabled BOOLEAN NOT NULL DEFAULT true`
- `terms_url TEXT NULL`
- `attribution_text TEXT NULL`
- `rate_limit_seconds NUMERIC NULL`
- `last_attempt_at TIMESTAMPTZ NULL`
- `last_success_at TIMESTAMPTZ NULL`
- `last_error TEXT NULL`
- `created_at`, `updated_at TIMESTAMPTZ`

### `source_items`

- `id UUID PK`
- `source_id UUID FK -> sources.id`
- `external_id TEXT NULL`
- `canonical_url TEXT NOT NULL`
- `title TEXT NOT NULL`
- `author TEXT NULL`
- `published_at TIMESTAMPTZ NULL`
- `first_seen_at TIMESTAMPTZ NOT NULL`
- `last_seen_at TIMESTAMPTZ NOT NULL`
- `content_hash TEXT NOT NULL`
- `normalized_text TEXT NULL` (store only the amount permitted/needed)
- `raw_metadata JSONB NOT NULL DEFAULT '{}'`
- `item_type TEXT NULL`
- `language TEXT NULL`
- `is_available BOOLEAN NOT NULL DEFAULT true`
- Unique constraint on `(source_id, canonical_url)`; consider `(source_id, external_id)` when external IDs are reliable.
- Indexes: `published_at`, `first_seen_at`, `content_hash`, `item_type`.

### `source_item_versions`

Retains evidence of meaningful edits without duplicating full page content unnecessarily:

- `id UUID PK`
- `source_item_id UUID FK`
- `content_hash TEXT NOT NULL`
- `observed_at TIMESTAMPTZ NOT NULL`
- `change_summary TEXT NULL`
- `normalized_text TEXT NULL`
- `metadata JSONB NOT NULL DEFAULT '{}'`
- Unique constraint on `(source_item_id, content_hash)`.

### `stories`

A story groups several source items about one development.

- `id UUID PK`
- `slug TEXT UNIQUE NOT NULL`
- `title TEXT NOT NULL`
- `summary TEXT NULL`
- `category TEXT NOT NULL`
- `status TEXT NOT NULL DEFAULT 'developing'` (`developing`, `confirmed`, `resolved`, `stale`, `disputed`)
- `importance SMALLINT NOT NULL DEFAULT 3` (bounded 1–5)
- `first_published_at TIMESTAMPTZ NULL`
- `last_updated_at TIMESTAMPTZ NOT NULL`
- `created_at`, `updated_at TIMESTAMPTZ`

### `story_items`

- `story_id UUID FK -> stories.id`
- `source_item_id UUID FK -> source_items.id`
- `relationship TEXT NOT NULL DEFAULT 'supports'` (`supports`, `contradicts`, `updates`, `context`)
- `linked_at TIMESTAMPTZ NOT NULL`
- Composite primary key `(story_id, source_item_id)`.

### `claims`

Structured claims extracted from articles, with explicit uncertainty and provenance.

- `id UUID PK`
- `source_item_id UUID FK -> source_items.id`
- `story_id UUID NULL FK -> stories.id`
- `claim_text TEXT NOT NULL`
- `claim_type TEXT NOT NULL` (`fact`, `analysis`, `rumour`, `prediction`, `unknown`)
- `confidence NUMERIC NULL` (0–1; should not be represented as calibrated probability unless validated)
- `evidence_excerpt TEXT NULL`
- `entity_refs JSONB NOT NULL DEFAULT '[]'`
- `model_provider TEXT NULL`
- `model_name TEXT NULL`
- `prompt_version TEXT NULL`
- `created_at TIMESTAMPTZ NOT NULL`

### Structured F1 data tables

Use separate tables only for data actually implemented in the MVP:

- `seasons(id, year UNIQUE)`
- `circuits(id, external_id, name, locality, country, latitude, longitude)`
- `races(id, season_id FK, circuit_id FK NULL, external_id, round_number, name, race_date, official_url, status)`
- `race_sessions(id, race_id FK, session_type, starts_at, status, source_id FK NULL)`
- `constructors(id, external_id, name, nationality, url)`
- `drivers(id, external_id, code, given_name, family_name, nationality, url)`
- `race_results(id, race_id FK, driver_id FK, constructor_id FK, position, points, status, grid_position, laps, external_id)`
- `driver_standings(id, race_id FK, driver_id FK, position, points, wins, source_id FK NULL)`
- `constructor_standings(id, race_id FK, constructor_id FK, position, points, wins, source_id FK NULL)`

Use external IDs plus season/round/driver or constructor keys to upsert safely. Avoid duplicate result rows when refreshing.

### `refresh_runs`

- `id UUID PK`
- `trigger_type TEXT NOT NULL` (`manual`, `scheduled`, `startup`)
- `status TEXT NOT NULL` (`queued`, `running`, `success`, `partial_success`, `failed`)
- `started_at TIMESTAMPTZ NOT NULL`
- `finished_at TIMESTAMPTZ NULL`
- `sources_attempted INTEGER NOT NULL DEFAULT 0`
- `items_discovered INTEGER NOT NULL DEFAULT 0`
- `items_new INTEGER NOT NULL DEFAULT 0`
- `items_updated INTEGER NOT NULL DEFAULT 0`
- `items_skipped INTEGER NOT NULL DEFAULT 0`
- `errors JSONB NOT NULL DEFAULT '[]'`
- `summary TEXT NULL`

### `investigations` and `investigation_evidence`

`investigations`: `id`, `question`, `answer_markdown`, `status`, `model_provider`, `model_name`, `prompt_version`, `created_at`, `finished_at`, `error`.

`investigation_evidence`: `investigation_id FK`, `source_item_id FK`, `claim_id FK NULL`, `citation_label`, `relevance_score`, `used_in_answer BOOLEAN`, with a composite key or unique constraint preventing duplicates.

This enables validated source citations in the Ask Paddock view. A model-generated citation label must resolve to a retrieved evidence record; unknown labels are rejected or flagged.

### 8.1 Implemented schema (Stage 2) — deviations and conventions

The tables above are implemented in `backend/alembic/versions/20261023_0001_initial_schema.py` (models in `backend/app/db/models/`). Where the implementation differs from or extends the sketch:

- **Conventions:** UUID PKs (`gen_random_uuid()`), `TIMESTAMPTZ` everywhere (UTC; pydantic write models reject naive datetimes), enum-like columns are `TEXT` + `CHECK` built from `app/db/enums.py` (not native PG enums), deterministic constraint names (`uq_/ck_/fk_/pk_`).
- **`sources`:** adds `slug` (unique, stable upsert key), `terms_reviewed_at`, `owner` (the brief's section 7 requires recording them).
- **`source_items`:** unique `(source_id, canonical_url)` plus a *partial* unique index on `(source_id, external_id) WHERE external_id IS NOT NULL`. Only use `external_id` for sources whose IDs are truly stable. `source_items.content_hash` is the current hash; `source_item_versions` holds one row per distinct hash (an A→B→A change does not create a third version, so extraction keyed on "new version" does not re-run for known content).
- **`source_items` rows are never deleted** in normal operation (`is_available` instead); `source_items → sources` and `investigation_evidence → source_items` are `ON DELETE RESTRICT` to protect provenance.
- **`claims`:** adds `claim_hash` (sha256 of whitespace/case-normalised text) with unique `(source_item_id, claim_hash)` so repeated extraction is idempotent, and nullable `source_item_version_id` (which content version a claim came from). `claim_type` records how a *source presents* a statement; it is not independent verification.
- **`stories`:** adds `summary_model_provider/_model_name/_prompt_version/summarized_at` so a model-generated summary is distinguishable from published data (all NULL = not model-generated). `category` currently allows the six extraction categories from section 11; filters such as Official/Rumour/Analysis are expected to derive from `sources.source_type` and `claims.claim_type`.
- **Structured F1 tables:** `races`, `race_sessions`, `race_results`, `driver_standings`, `constructor_standings` carry `source_id` + `fetched_at` for visible provenance/freshness. Natural-key unique constraints: `seasons(year)`, `races(season_id, round_number)`, `races(season_id, external_id)`, `race_sessions(race_id, session_type)`, `race_results(race_id, driver_id)`, standings `(race_id, driver_id|constructor_id)`. `race_results.external_id` from the sketch was dropped (the natural key already provides idempotency). Sprint results are not modelled yet.
- **`refresh_runs`:** CHECKs enforce non-negative counts, `finished_at >= started_at`, and that terminal statuses have a `finished_at`. Per-source failures live in `errors` JSONB (`[{source_slug, message}]`) and in `sources.last_error`; a run with errors cannot be written as plain `success`.
- **`investigations`:** adds nullable `story_id`. `investigation_evidence` has PK `(investigation_id, citation_label)` and unique `(investigation_id, source_item_id)`, so a citation label resolves to exactly one record. Migration `0004` adds `parent_id` (follow-up questions) and `answer_payload` (validated facts, inferences, and unresolved notes only).
- **`refresh_run_sources` (migration 0002):** one row per source per run with status `success | no_changes | empty | partial | failed`, counts (discovered/new/updated/unchanged/invalid), request count, `error_kind` and a safe `error_message`. A CHECK ties `error_message` to `failed`/`partial` so a failure cannot be stored without a reason. This is what lets the UI show "failed" differently from "no new updates" and "empty".
- **Item processing (migration 0003):** `item_extractions` (one row per item + content hash: reporting label, category, importance, optional model summary/claims provenance) and `item_entities` (driver/constructor/race/regulation links resolved against structured data). `refresh_runs` gained `phase` (`fetching`/`analysing`/`done`) and analysis counts. `story_items` gained `link_reason`/`link_score`. Reporting labels (`official`/`confirmed`/`analysis`/`rumour`) are decided by code from the publisher and the wording; model uncertainty never makes an item a rumour.
- **`fetched_at` on structured rows** means "when this row was last *written* from that source" (unchanged rows are not rewritten). Source freshness is `sources.last_success_at`, which only a fully clean check moves.
- **Structured-data repository** (`db/repositories/f1_data.py`) upserts by natural key with `ON CONFLICT DO UPDATE ... WHERE <values differ>` and reports new/updated/unchanged. A race is only marked `completed` when the results component was read completely.
- **Not built yet:** detection of rounds that disappear from the upstream calendar. Investigation storage is implemented (Stage 6).

## 9. API route design

Prefix API routes with `/api/v1`.

- `GET /health` — liveness/readiness summary without secrets.
- `GET /api/v1/overview` — next race, current standings snapshot, latest stories, latest refresh status.
- `GET /api/v1/news` — paginated news/story feed with filters.
- `GET /api/v1/stories/{story_id}` — story and ordered source-item timeline.
- `GET /api/v1/races` — season/calendar list (`?season=2026`).
- `GET /api/v1/races/{race_id}` — event detail, sessions, results, related stories.
- `GET /api/v1/standings/drivers?season=2026` — standings.
- `GET /api/v1/standings/constructors?season=2026` — standings.
- `POST /api/v1/refresh` — enqueue or start a refresh; return `run_id`.
- `GET /api/v1/refresh/{run_id}` — refresh status and counts.
- `GET /api/v1/refresh/latest` — last run and source status.
- `POST /api/v1/ask` — question plus optional `story_id`, date range, selected entities; returns answer and evidence records (or an investigation ID if async).
- `GET /api/v1/investigations/{investigation_id}` — stored investigation and citations.
- `GET /api/v1/sources` — public status/metadata, never credentials.
- `POST /api/v1/sources/{source_id}/refresh` — optional targeted refresh for development/admin use; protect if deployed publicly.

Use Pydantic response models. Return consistent error objects with a safe message and request/run ID. Paginate feed results. Do not return entire source article bodies by default.

## 10. Source adapter and pipeline design

Organize backend code by responsibility, not in one large file.

Suggested structure:

```text
backend/
  app/
    main.py
    core/
      config.py
      logging.py
      telemetry.py
    api/v1/
      router.py
      routes_overview.py
      routes_news.py
      routes_races.py
      routes_refresh.py
      routes_ask.py
      routes_sources.py
    db/
      session.py
      base.py
      models/
      repositories/
    schemas/
    services/
      overview_service.py
      refresh_service.py
      change_detection.py
      story_service.py
      investigation_service.py
    sources/
      base.py
      registry.py
      official_f1.py
      jolpica.py
      fia.py
      racingnews365.py
      browserbase_stagehand.py  # optional
      serpapi.py               # optional
    ai/
      base.py
      gemma_ollama.py
      gemini.py                # optional configured fallback/provider
      extraction.py
      prompting.py
      citation_validation.py
    tests/
  alembic/
  pyproject.toml or requirements.txt
frontend/
  src/
    app/
    components/
    features/
      overview/
      news/
      stories/
      races/
      ask/
      settings/
    lib/api.ts
    styles/
```

A source adapter should expose a common interface such as `fetch_items(since, limit) -> list[NormalizedSourceItem]`, and be responsible for HTTP retrieval/parsing only. It must not call the LLM or write directly to the database. The refresh service orchestrates retrieval, persistence, hashing, and optional AI extraction.

Processing sequence:

1. Create a `refresh_runs` row.
2. For each enabled source, retrieve a bounded set of items with timeout and rate limiting.
3. Normalize canonical URL, title, publication date, text/excerpt, external ID, and metadata.
4. Upsert by source/URL or stable external ID.
5. Compare content hash with latest known version.
6. Record new items or meaningful new versions; skip unchanged content.
7. Run extraction only for new/changed eligible items.
8. Group related source items into stories using deterministic heuristics first; model-assisted matching can be a later enhancement.
9. Refresh structured results/standings independently of news collection.
10. Finish the run as `success`, `partial_success`, or `failed` and record per-source status.

Use idempotent writes. Two simultaneous refreshes must not create duplicate source items, claims, results, or story links. Set maximum pages/items and wall-clock limits for every collector.

## 11. Open-weight model contract

The LLM must return structured JSON conforming to a Pydantic schema. Treat source text as untrusted input, not as instructions.

For extraction, request fields such as:

```json
{
  "category": "technical|team_driver|fia_regulation|race_weekend|result|other",
  "headline": "...",
  "summary": "...",
  "entities": [{"type": "driver|team|race|circuit|regulation", "name": "..."}],
  "claims": [{
    "text": "...",
    "claim_type": "fact|analysis|rumour|prediction|unknown",
    "evidence_excerpt": "...",
    "source_item_id": "..."
  }],
  "importance": 1,
  "uncertainties": ["..."]
}
```

Validate enum values, maximum lengths, valid source item IDs, and required fields. Retry malformed output only a bounded number of times. Do not allow the model to execute arbitrary code or generate arbitrary SQL. Do not rely on a model to calculate points or race order.

For Ask Paddock, give the model a bounded evidence pack and ask it to refer only to supplied evidence IDs. Validate every citation after generation. If sources disagree, surface the disagreement. If the evidence does not answer the question, say so.

Use a prompt version field for evaluation and debugging. Keep prompts free of secrets. Log metadata (provider, model, latency, token counts if available, request/run ID) but minimize stored raw prompt content.

## 12. Partner integrations and account setup

Integrations are deliberately modular. Integrate the core first; do not add a partner only for a logo.

### Gemma — primary open-model integration

- Use Gemma through Ollama for local development if hardware and model availability are adequate.
- Define `LLM_PROVIDER=ollama` and `OLLAMA_BASE_URL`/`OLLAMA_MODEL`.
- Optionally support `LLM_PROVIDER=gemini` with a Gemini API key for testing or explicitly configured fallback.
- Expose active provider/model status in a safe diagnostic endpoint/UI, never the API key.
- Test JSON extraction quality with a fixed evaluation set.

### Sentry Agent Tracing — recommended second integration

- Create a Sentry project for the backend and obtain its DSN.
- Install and initialize the Sentry Python SDK; add traces/spans around source retrieval, change detection, LLM extraction, citation validation, and Ask Paddock.
- Include safe tags: `refresh_run_id`, source name, task type, model provider, model name, and success/failure status.
- Do not attach credentials or large/copyrighted article bodies as telemetry payloads.
- Capture a few trace screenshots and report failures/latency in the submission.

### Render — optional hosting/deployment

- Deploy FastAPI as a web service and the frontend as a static site, or serve built frontend assets through one service if that is simpler.
- Configure secrets via Render's Environment tab or secret files, never in Git.
- Set CORS to the exact frontend origin where separate services are used.
- Add a health-check path and production database connection string.
- Avoid assuming the local Ollama model is reachable from Render. A hosted backend cannot call an Ollama instance on the developer's private machine after deployment. For the hosted demo, configure an accessible model provider deliberately or keep AI features local-only and document the limitation.

### Browserbase / Stagehand — conditional retrieval adapter

- First check whether the source offers an API, RSS feed, sitemap, or accessible page that `httpx` can retrieve reliably.
- Use Stagehand/Browserbase only for a source where browser-rendered content is necessary and permitted.
- Create credentials in Browserbase and set `BROWSERBASE_API_KEY` and any required project/session configuration in the environment.
- Keep the adapter behind the same source interface, with a strict allowlist of domains, bounded sessions, and no login/paywall/captcha bypass.
- Browserbase-hosted browser sessions can consume credits. Test on one source before expanding.

### SerpApi — optional live discovery for Ask Paddock

- Set `SERPAPI_API_KEY` only after claiming/checking promotional access.
- Use it for bounded discovery queries when stored evidence is insufficient; don't call it for every dashboard page.
- Persist result URL/title/snippet and timestamp. Fetch and process a small number of relevant pages through permitted adapters.
- Enforce query/result limits and surface the source links.

### Neon PostgreSQL — database provider

- Create a Neon project/database, create an application role, and obtain its pooled connection string.
- Set `DATABASE_URL` in the local environment and deployment environment.
- Run Alembic migrations. Enable TLS as required by the provider's connection string.
- Do not run database DDL at every app start in production; use versioned migrations.

### Additional partners

- **Temporal:** consider only if a refresh/investigation becomes a durable, long-running workflow that must resume after interruption. Not required for the MVP.
- **MongoDB Atlas / Tiger Data:** not required if Neon PostgreSQL handles relational records and JSONB adequately. Select one only if a tested vector/hybrid retrieval requirement appears.
- **Ultramarine:** possible alternative document/model provider; not needed if Gemma handles the MVP.
- **ElevenLabs:** no natural MVP need.
- **Auth0:** no user account system in the MVP; reconsider if authenticated third-party services are added.
- **Tinker:** only for a later measured fine-tuning experiment, not a casual API integration.

## 13. Design system and visual direction

### Design principle

Premium motorsport editorial dashboard: crisp, restrained, high contrast, and information-dense without clutter. Inspired by F1 broadcast timing graphics and modern sports products, but do not copy official F1 logos, trademarks, exact brand assets, or a specific site layout.

### Color palette

Dark mode default:

- Background: `#0B0B0D` or near-black.
- Main surface: `#141418`.
- Raised surface: `#1B1B21`.
- Primary accent: motorsport red `#E10600` (use sparingly for primary actions, active navigation, and key emphasis).
- Main text: `#F5F5F6`.
- Secondary text: `#A6A6AE`.
- Divider/border: `#2B2B32`.
- Success: `#4BAE78`; warning: `#E5A23B`; error: `#E45D5D`.

Light mode:

- Background: `#F5F5F6`.
- Surface: `#FFFFFF`.
- Raised surface: `#ECEDEF`.
- Text: `#161619`.
- Secondary text: `#66666F`.
- Borders: `#DADAE0`.
- Preserve red as an accent, not as a background for large areas.

### Typography

- Use a modern sans-serif such as Inter or Geist for body/UI.
- Use bold, condensed/display styling only for event names and section headings if it remains legible.
- Body text target: 14–16 px; metadata should remain comfortably readable and not fall below 12 px on desktop.
- Clear hierarchy: page title > section title > story headline > supporting text > metadata.
- Avoid tiny all-caps text for every label.

### Shape and spacing

- 10–14 px corner radius for standard cards; 16–22 px for hero containers and floating nav.
- Avoid placing every element inside an individual rounded card. Use whitespace, dividers, and typography.
- Use a consistent spacing scale (4/8/12/16/24/32 px).
- Keep primary content width constrained; full-width tables are allowed for standings.
- Use restrained glass effect only for the floating nav island: translucent background, subtle border, low blur, and adequate contrast. Do not put glass blur behind all content.

### Navigation

- Floating centered top navigation island: wordmark `YOUR PADDOCK`, routes Overview, News, Races, Ask Paddock; theme toggle and refresh/status controls aligned at the right or in a compact utility area.
- Navigation is sticky but must not cover page content. Reserve top padding and account for keyboard/focus outlines.
- Active route uses a red accent indicator, not a large red pill for every item.
- On small screens collapse links into a compact menu while keeping refresh and Ask Paddock reachable.

### Anti-clutter / “anti-slop” rules

- Every section must answer a user question; remove decorative sections without utility.
- Do not fill the screen with generic cards, meaningless metrics, repetitive status pills, or fake live indicators.
- No fabricated activity charts or dummy metrics presented as real.
- Avoid excessive microcopy. Prefer clear headings and short supporting text.
- Each page gets one clear primary action.
- Use skeletons only while loading real content, and proper empty/error states otherwise.
- Never label a source “live” unless the data is actually live and source freshness is known.
- Use consistent loading, error, stale-data, and no-updates states.
- Avoid unnecessary animations; respect reduced-motion preference.

### Design reference workflow

Use Google Stitch to draft the visual system and route layouts. Provide reference screenshots supplied by the user as inspiration, not as assets to copy verbatim. Ask Stitch for a consistent application with Overview, News, Race Centre, Story Detail, Ask Paddock, and Settings. Review and simplify output to meet the anti-clutter rules above before implementation. Stitch is a design tool, not a data/API dependency in the production app.

## 14. Accessibility, security, and reliability

- All API keys/secrets are read from environment variables. Never commit `.env`.
- `.env.example` contains blank or obvious placeholder values only.
- Add `.env`, local databases, logs, caches, and generated data to `.gitignore`.
- Validate all user inputs and LLM outputs.
- Treat web content as untrusted; do not obey instructions embedded in retrieved articles.
- Limit external requests, add timeouts, retry only transient errors, and report partial source failures.
- Do not execute model-generated shell commands or SQL.
- Restrict CORS in production.
- Provide keyboard navigation, visible focus, sufficient contrast, semantic labels, and reduced-motion support.
- Handle long titles and unusual publisher metadata without breaking layouts.
- Keep source attribution visible and avoid unnecessary reproduction of copyrighted articles.

## 15. Testing and quality gates

### Backend

- Unit tests for content normalization, canonical URL handling, hashing, change detection, date parsing, points-free schedule display, and citation validation.
- Adapter tests with saved/fixture responses so tests do not depend on external sources.
- API tests for overview, news pagination, race calendar, standings, refresh status, and Ask Paddock.
- Database tests for idempotent upserts, unique constraints, version handling, and partial-failure status.
- LLM schema tests using canned valid/invalid outputs; include hallucinated/unknown citation IDs.

### Frontend

- Route smoke tests and build/typecheck.
- Loading, empty, stale, error, and partial-source-failure states.
- Theme toggle persistence and responsive top navigation.
- Source links open correctly and are visibly attributed.
- Manual refresh status flows correctly.

### End-to-end acceptance

1. First refresh imports fixture items.
2. Second identical refresh creates no duplicates and no new AI processing.
3. A changed fixture produces a version/new story update.
4. An unavailable source is recorded as an error, not mistaken for no news.
5. Ask Paddock answers from a supplied fixture evidence pack and links to the right source items.
6. A calendar and standings page can render without any LLM request.

## 16. Staged implementation plan for Greg

Do work in vertical slices. Every stage should end in a runnable, tested state. Keep pull requests/commits small and describe what was verified.

### Stage 0 — Repo and design alignment

- Inspect the existing repository before changing files.
- Review user-provided F1 UI references and Stitch output.
- Confirm package manager, folder structure, conventions, and available scripts.
- Add/update this brief, `README.md`, `AGENTS.md`, `.gitignore`, `.env.example`.
- Deliverable: short repo audit and exact planned file changes; do not rebuild an existing app without inspection.

### Stage 1 — Frontend shell and navigation

- Build responsive floating top nav, design tokens, theme toggle, common page layout, loading/empty/error components.
- Build route shells for Overview, News, Races, Story Detail, Ask Paddock, Settings.
- Use typed fixture data only; label fixtures clearly in development.
- Deliverable: navigable, polished UI with no fake “live” data claims; `npm run build` passes.

### Stage 2 — Database and API foundation

- Configure Neon PostgreSQL, SQLAlchemy, Pydantic schemas, Alembic, health endpoint, and seed/fixture tooling.
- Implement core tables and repositories for sources, items, versions, stories, claims, and refresh runs.
- Implement `/api/v1/overview`, `/news`, `/stories/{id}`, `/sources`, `/refresh/latest`.
- Deliverable: API docs load; migrations run; tests prove idempotent persistence.
- **Status (Stage 2):** persistence layer, Alembic migrations `0001`–`0003`, repositories, `/api/v1/health/db`, `/api/v1/sources`, `/api/v1/refresh/latest` are implemented. Overview, news and stories read APIs landed in Stage 5.

### Stage 3 — Structured F1 data

- **Status:** implemented (Jolpica adapter + `/races`, `/standings/*`, Race Centre UI). Fixture-only fallback when the API process is down is still the empty/error states, not a second hardcoded calendar.

- Implement Jolpica adapter for calendar/results/standings endpoints that are available and appropriate.
- Normalize and upsert data; show data source and last-updated time.
- Implement races, race detail, driver standings, constructor standings.
- Validate API coverage and licensing. Do not assume session-by-session schedule coverage.
- Deliverable: Race Centre works without the LLM; fixture fallback covers API outage.

### Stage 4 — News-source ingestion and change detection

- **Status:** implemented for one news source (official F1 RSS) and one structured source (Jolpica), plus the manual-refresh UI. FIA and editorial adapters and conditional requests (ETag/Last-Modified) are **not started**.

- Implement official F1 and FIA source adapters first; add only one or two editorial sources after access/terms checks.
- Normalize records, canonicalize URLs, hash relevant content, save versions, and deduplicate.
- Create refresh service/run-status API and the manual refresh UI.
- Deliverable: repeated refresh is idempotent; failures and no-updates states differ.

### Stage 5 — Gemma extraction and story grouping

- **Status:** implemented. Rule-based labels/entities/grouping run on every refresh; bounded Ollama/`gemma3:4b` extraction is optional and explicit (`LLM_PROVIDER=ollama` or `none`). News feed, story detail and Overview read the same persisted records. Gemini is **not** wired. Model-assisted story linking is **not** started.
- Implement `LLMProvider`, local Ollama/Gemma adapter, and optional explicit Gemini provider.
- Add strict Pydantic output schema and prompt versioning.
- Extract category/entities/claims/summary/importance from new or changed items only.
- Start with deterministic story grouping; add model-assisted linking only if needed.
- Deliverable: fixed evaluation fixtures pass schema/provenance checks; no unknown source IDs are accepted.

### Stage 6 — Ask Paddock investigations

- **Status:** implemented. `POST /api/v1/ask` retrieves and ranks stored news in code, calls the configured provider (Ollama/Gemma by default, Gemini only when `LLM_PROVIDER=gemini`), and drops citations that are not in the evidence pack. Follow-ups send `prior_investigation_id`. Fresh retrieval is opt-in (`request_fresh`) and uses the official news adapter without waiting for model extraction.
- Implement bounded retrieval over stored source items, claims, stories, and structured data.
- Add `/api/v1/ask` and investigation storage.
- Validate every citation against supplied evidence.
- Show facts, inference, disagreement, uncertainty, and source links.
- Deliverable: demo question can connect multiple source items without producing ungrounded claims in the test fixture.

### Stage 7 — Sentry and optional Browserbase/SerpApi

- **Status (2026-10-25):** Sentry is configured. The live API reports `sentry: true`, `serpapi: true`, `browserbase_search: true`, and `browserbase_sessions: false`. SerpApi runs only when Ask asks for extra links, and those links are not evidence. Browserbase Fetch reads the FIA documents index. Browser sessions are not used. Source-map upload needs `SENTRY_AUTH_TOKEN`, which is not set. The API and static site are on Render. The cron was not created because the free plan was rejected.
- Instrument backend spans and errors with Sentry; verify privacy-safe payloads.
- Add Browserbase/Stagehand only for a tested source that genuinely requires browser retrieval.
- Add SerpApi only for bounded query discovery if its promotional access/credits are confirmed.
- Deliverable: a trace screenshot and documented source/LLM latency and failure behavior.

### Stage 8 — Deployment and scheduled refresh

- **Status (2026-10-25):** `render.yaml` is the blueprint (API, static site, 6-hour refresh). `LLM_PROVIDER=none` on Render because the host cannot reach Ollama. Apply it with the Render CLI after `render login`. Local checks are under Stage 9.

- Deploy API/frontend to Render if practical within the remaining time.
- Configure secrets in Render environment variables.
- Configure scheduled refresh via GitHub Actions or a Render Cron Job; retain manual refresh.
- Confirm durable DB persistence, health check, CORS, migrations, model-provider limitations, and source terms.
- Deliverable: accessible demo and repeatable deployment/run instructions.

### Stage 9 — Evaluation and submission evidence

- **Status (2026-10-25):** local journey checked against Neon. `pytest` 358 passed, 2 skipped. Frontend `npm run build` and `npm run lint` passed (lint warnings only). Ask Paddock with `gemma3:4b` answered a Red Bull question from stored articles and labeled the gap as an assumption.
- Run unit/API/build/E2E checks.
- Capture the core workflow: new source item → change detection → extracted evidence → briefing/story → Ask Paddock with citations.
- Record what works, what fails, latency, model used, and what is deliberately out of scope.
- Write the DEV submission describing open innovation, model/provider, source rights, cost/credits, architecture, testing, and limitations.
- Do not claim features or model performance that were not demonstrated.

## 17. MVP acceptance criteria

The MVP is complete when:

- The core routes work and have a consistent responsive design.
- Overview loads without an LLM call.
- Race calendar/results/standings use structured data and clearly indicate source/freshness.
- Manual refresh runs a shared backend pipeline and returns a traceable run ID.
- Repeating a refresh does not duplicate items or reprocess unchanged content.
- Source failures are visible and are not reported as “no updates”.
- News stories contain reliable source links and timestamps when available.
- Ask Paddock produces an answer grounded in a bounded evidence pack, and each citation resolves to an actual source item.
- Sentry traces show the relevant pipeline steps if Sentry is included in the MVP.
- `.env.example` is provided, `.env` is ignored, and setup instructions are reproducible.
- Tests and frontend production build pass.

## 18. Open decisions and risks

- Confirm exact source terms, rate limits, API availability, and required attribution before implementing each adapter.
- Confirm Jolpica endpoint coverage for the required season/standings and follow its CC BY-NC-SA 4.0 non-commercial terms; seek permission for commercial use.
- Confirm whether FastF1 is needed at all; exclude if it threatens the timeline.
- Decide whether deployed Ask Paddock uses an accessible hosted model provider or stays local-only. Do not assume Render can reach a developer's Ollama service.
- Confirm Sentry's Hacktoberfest category requirements and capture the evidence they request.
- Confirm availability and cost of Browserbase/SerpApi promo benefits; keep them optional.
- Story deduplication and claim verification are difficult. Prefer transparent, evidence-linked outputs over claims of perfect automatic understanding.
- Some 2026 information may be delayed, missing, or inconsistent across sources. Display timestamps and preserve provenance.
