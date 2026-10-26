# Your Paddock 2.0 --- Upgrade Specification & Cursor Prompts

**Repository:** https://github.com/edgiaxel/YourPaddock\
**Goal:** evolve Your Paddock from a useful F1 briefing app into a
change-aware intelligence system with automatic briefings, bounded live
research, and evidence-backed trend analysis.

## 1. Product decision

The next version should answer three questions:

1.  **What happened?** Collect and preserve trustworthy F1 reporting and
    structured race data.
2.  **What changed, and why might it matter?** Compare new evidence with
    previous evidence, identify trends and conflicts, and create an
    automatic briefing.
3.  **What do we still need to know?** Search for missing evidence,
    fetch permitted pages, extract claims, and revise the answer with
    citations.

Product promise: **Every development. One briefing. Understand the story
behind the timing screen.**

Principles: - The Overview should do useful work before the user asks a
question. - Local inference must not block the dashboard render. - Use
Gemma for language tasks, not arithmetic, data sorting, standings, or
chart generation. - Search results are leads, not evidence. A link
becomes evidence only after a permitted fetch, parse, validation, and
persistence step. - Build a bounded, auditable research workflow, not an
unconstrained agent loop. - Correlation is not causation. Never claim an
upgrade caused a pace gain unless evidence establishes it. - No fake
certainty, fake freshness, or fake chart data. - No silent
Ollama-to-cloud fallback. Render currently sets `LLM_PROVIDER=none`;
preserve that reality. - Reuse the existing code. Do not rewrite the
application wholesale.

## 2. Current repository baseline

The current repository already includes React/TypeScript/Vite/Tailwind,
FastAPI/Pydantic/SQLAlchemy/Alembic, Neon PostgreSQL, Jolpica race data,
multiple editorial feeds, content hashes/version history, rule-based
classification and entity matching, optional grounded claim extraction,
story grouping, persistent investigations/evidence, citation validation,
and optional SerpApi/Browserbase discovery.

Relevant files include: - `PROJECT_BRIEF.md`, `AGENTS.md`, `README.md` -
`backend/app/services/ask_service.py` - `backend/app/ai/answering.py` -
`backend/app/ai/extraction.py` -
`backend/app/services/item_processing.py` -
`backend/app/services/refresh_service.py` -
`backend/app/services/news_service.py` - `backend/app/ai/factory.py` -
current source adapters and frontend page/components (inspect exact
paths).

Important limitation: Ask Paddock currently retrieves stored evidence
and asks the configured model to synthesize it. Discovery can return
extra links, but a discovered link is not automatically a fetched,
validated evidence item. Article bodies may be fetched when a story is
opened; do not assume every stored item already has a full article body.

**Cursor must inspect the current branch and exact schemas before making
changes.** This document is a product direction, not permission to
invent existing tables or endpoints.

## 3. Roadmap

### P0 --- Audit and regression fixtures

Map the current routes, API schemas, tables, refresh pipeline,
article-body fetch behavior, discovery integrations, and tests. Write
`docs/architecture-current.md`. Identify what can be reused and whether
a database migration is necessary. Add or identify fixture tests for
relevant source records, claims, and Ask Paddock. Do not change product
behavior yet.

### P1 --- Paddock Pulse: automatically generated briefing

**Purpose:** make Overview useful without the user first typing a
question.

After a successful or partial refresh, if relevant news or race data
changed, enqueue a bounded briefing job. The Overview reads the latest
saved briefing immediately; it must never synchronously wait for local
inference.

The briefing contains: 1. A short headline about the most important
change. 2. Three to five important developments. 3. What sources
explicitly report. 4. Why each development might matter, with inference
clearly labeled. 5. Team/driver watch items when supported by stored
evidence. 6. Open questions, conflicting reporting, or missing evidence.
7. Generation time, latest successful refresh, source failures,
provider/model, and freshness state.

#### Generation rules

-   Trigger only when relevant data changes or the user explicitly
    requests regeneration.
-   Build an input fingerprint from selected story IDs/item-version IDs,
    structured-data update marker, prompt version, model, and relevant
    preferences.
-   Reuse the previous result if the fingerprint has not changed.
-   Deterministically rank stories before inference; initially send at
    most 5--8 story summaries/grounded claim sets to Gemma.
-   Prefer stored summaries and validated claims over sending whole
    articles again.
-   Run generation in a background job after refresh; do not block
    refresh or page rendering.
-   Preserve the last successful briefing if the model is disabled,
    times out, or returns invalid JSON.
-   Do not replace a good briefing with an empty failure result.
-   Validate every source/story ID returned by the model against the
    input pack.
-   Persist the structured briefing, evidence references, input
    fingerprint, generation status, prompt version, provider/model,
    timestamps, and safe error metadata.
-   Do not automatically call SerpApi on every dashboard load.

#### Suggested structured output

``` json
{
  "headline": "Short evidence-backed briefing headline",
  "developments": [
    {
      "title": "Development title",
      "reported": "What the source explicitly reports",
      "why_it_matters": "Cautious context; label inference",
      "evidence_item_ids": ["existing-source-item-id"],
      "confidence": "low",
      "status": "reported"
    }
  ],
  "open_questions": ["What the available evidence cannot establish"]
}
```

This is a schema example only, not hardcoded live content. Validate IDs
and enums. Prefer explicit uncertainty to invented details.

#### Overview UX

Add a restrained **Paddock Pulse** section with a headline, 3--5
developments, a "why it matters" line, links to story details,
evidence/source counts, open questions, generation time, and freshness.
Provide a manual regenerate action only if the backend supports it. Show
distinct states for no briefing, generating, ready, stale, partial
source failure, disabled model, and generation failure. Keep the
previous briefing visible while a new one is running.

### P2 --- Turn Ask Paddock into a bounded research agent

**Purpose:** when stored evidence is insufficient, seek additional
evidence rather than stopping at "I don't know" or presenting unverified
search links.

The 4B model may be unreliable at tool selection and long agent loops.
The application should own a deterministic, auditable workflow; the LLM
helps interpret language and synthesize evidence.

#### Research stages

1.  Classify the question: news, technical development, race/result,
    regulation, trend, comparison, or forecast. Extract likely entities,
    season, and time range using deterministic rules first.
2.  Retrieve stored articles, stories, claims, story history, and
    structured race data.
3.  Assess sufficiency and freshness. If stored evidence is enough,
    answer from it. If not, or if the question explicitly asks for
    "latest/current", consider live research.
4.  Create 2--3 distinct search queries, mostly with deterministic query
    construction and optional model assistance.
5.  Use SerpApi if configured; use Browserbase Search only as the
    existing supported fallback. Enforce a request/time budget.
6.  Validate discovered URLs: HTTP(S) only; reject
    localhost/private-network addresses and unsupported schemes; enforce
    allowed source/domain policy; deduplicate.
7.  Fetch at most five permitted pages using existing adapters or a
    shared article-fetch adapter. Respect terms, robots/access
    restrictions, rate limits, and paywalls. Never bypass logins,
    CAPTCHAs, or anti-bot controls.
8.  Treat search snippets as unverified leads. If a page cannot be
    fetched and parsed, it is not answer evidence.
9.  Persist permitted metadata/excerpts and provenance. Reuse existing
    claim extraction and evidence grounding.
10. Synthesize from a bounded evidence pack and validate citations
    against actual source IDs.
11. Persist an investigation trace: queries, discovery provider,
    discovered/fetched/failed URLs, evidence IDs, timings, and status.
    Do not log keys or sensitive payloads.
12. Return useful partial results when research fails, distinguishing no
    results from search failure and page-fetch failure.

#### Hard limits

-   At most 3 search queries per investigation.
-   At most 5 external pages fetched per investigation.
-   One bounded discovery pass and one synthesis pass; no recursive
    unbounded tool loop.
-   Configurable total time budget.
-   Maximum evidence pack size; reuse current cap unless evaluation
    justifies changing it.
-   No arbitrary code execution or model-generated SQL/shell commands.
-   No paid API calls from dashboard rendering.
-   No silent provider fallback.
-   If live discovery is not configured, answer from stored evidence and
    disclose that no live search was performed.

#### Answer contract

Each research answer should include: - **Short answer** (2--4
sentences). - **What sources confirm** (cited facts). - **What the
evidence suggests** (clearly labeled inferences/assumptions). - **What
cannot be established** (gaps/conflicts). - **Sources checked**
(publisher, time, link). - **Research status**: stored-only, live-search
completed, partial failure, unavailable, or failed.

For "Why did Team X get faster?", separate measured results trends,
team/driver statements, reported technical changes, plausible
explanations, and unknown causal links. Say "the timing trend coincides
with the reported update; available evidence does not establish
causation" rather than asserting the update caused the gain.

### P3A --- Deterministic historical trends and charts

Do this before forecasting. Use structured Jolpica data already stored.

Candidate charts: 1. Driver/constructor championship points by round. 2.
Points earned over the last 3 or 5 completed rounds. 3.
Finishing-position trend, with DNFs/retirements explicitly represented.
4. Qualifying vs finish position only if both fields are reliably
available. 5. Optional technical-story markers on a performance
timeline, labeled as temporal context---not proof of causation.

Rules: - Chart data/statistics are calculated by deterministic code,
never generated by Gemma. - Include season, round/window, source,
last-updated time, and missing-data indicators. - Do not call finishing
position "pace." - Use existing chart library if present; otherwise add
one only with justification. - Keep Overview restrained: no more than
two charts initially. - Add tests for round order, calculations, missing
races, DNFs, and season selection.

### P3B --- Forecasting feasibility (later)

Do not immediately add a race-winner predictor. First inspect historical
coverage and define a target such as "finish in points" or
"finishing-position band."

Before implementation: - Verify the historical rows and data terms. -
Define only pre-race features; prevent post-race data leakage. - Use
chronological train/validation/test splits. - Establish a simple
baseline. - Implement backtesting and metrics. - Report the
training/evaluation period and data coverage.

Start with simple statistical baselines, not a complex model. Do not
train on a handful of 2026 races and present confident predictions.
Display uncertainty, target/horizon, baseline comparison, evaluation
date, and source data. The LLM can explain calculated forecast results;
it must not invent the numeric predictions.

### P4 --- Team/driver watchlists

After Paddock Pulse is stable, allow users to follow selected
teams/drivers and prioritize categories. Keep preferences in browser
storage initially if this is a single-user prototype. Apply preferences
to deterministic ranking before generation. Changing preferences must
invalidate the briefing fingerprint. Do not add accounts/authentication
just for this.

### P5 --- Evaluation and reliability

Create 20--30 representative questions, including: answer present in one
article, answer requiring multiple sources, contradictory sources, stale
"latest" query, misspelled team name, insufficient evidence, unavailable
discovery, failed page fetch, prompt injection, and a result/points
question that should use structured data.

Track relevant source IDs, fact-vs-inference expectation, citation
validity, retrieval/model latency, external request count, and
overclaiming. Test invalid citations, failed fetches, duplicate
discoveries, URL validation, request caps, stale briefing reuse,
malformed model output, provider unavailable, and preserving the
previous good briefing on failure.

A fluent unsupported answer is a failure even if it sounds convincing.

## 4. Recommended Overview layout

1.  Next Grand Prix and session time.
2.  Championship snapshot.
3.  **Paddock Pulse:** what changed / why it might matter / what remains
    unknown.
4.  One or two deterministic form/momentum charts.
5.  Important development timeline.
6.  Ask Paddock entry with an explicit option to request live research.
7.  Source freshness and failures.

Keep the interface editorial and scannable. No walls of nested cards.
The dashboard reads persisted data and must not call SerpApi on every
page load.

## 5. Target architecture

``` text
Manual/scheduled refresh
    -> source adapters
    -> normalize / validate / hash / persist versions
    -> classify / match entities / group stories
    -> bounded claim extraction
    -> Paddock Pulse background job
    -> persisted briefing + evidence
    -> fast Overview read

Ask Paddock
    -> stored retrieval + structured race data
    -> evidence sufficiency check
    -> bounded discovery if needed
    -> URL/domain validation
    -> permitted page fetch + parse
    -> persist + extract grounded claims
    -> synthesize + validate citations
    -> persist investigation trail
```

Do not introduce a vector database, Kafka, Temporal, a multi-agent
framework, or another database unless tests show the current PostgreSQL
architecture cannot meet a real requirement. Make the workflow good and
measurable first.

------------------------------------------------------------------------

## 6. Cursor prompts --- use one at a time

### Prompt 0 --- Audit first

``` text
Read AGENTS.md, PROJECT_BRIEF.md, and README.md. Inspect the current repository and git diff. Do not edit files yet.

I want to evolve Your Paddock into a change-aware F1 intelligence and bounded research system while preserving existing functionality.

Report:
1. Current frontend routes/components and API endpoints.
2. DB models/migrations for source items, content versions, stories, claims, investigations, evidence, refresh runs, and race data.
3. Exact refresh -> extraction -> story grouping -> Ask Paddock flow.
4. How article body text is fetched/stored and its limitations.
5. Whether SerpApi/Browserbase only return links or also fetch and persist pages.
6. Current background-job patterns and refresh completion status.
7. Existing chart dependencies and test coverage.
8. Current branch changes and incomplete work.

Then propose a minimal file-by-file plan for Paddock Pulse and bounded research. Identify reusable tables/services and whether a migration is actually needed. Do not implement until the audit report is complete.
```

### Prompt 1 --- Paddock Pulse backend

``` text
Implement P1 from the Your Paddock upgrade specification. Read AGENTS.md and inspect the current branch before editing.

Goal: generate and persist a concise Paddock Pulse after meaningful source/race-data changes; serve the latest saved briefing quickly to Overview. Never run LLM inference synchronously during page load.

- Reuse existing stories, summaries, grounded claims, source item versions, refresh runs, and provider interface.
- Inspect existing models before adding tables. If migration is necessary, use Alembic and preserve data.
- Rank stories deterministically and cap input to 5–8 items.
- Fingerprint selected evidence IDs/versions, prompt version, model, and relevant preferences.
- Skip generation if fingerprint is unchanged.
- Trigger after successful/partial refresh only when relevant data changed, or on explicit manual regeneration.
- Use existing background-job patterns. Do not add a large job framework.
- Validate every returned evidence/story ID against the actual input pack.
- Preserve the previous successful briefing if the model is disabled, times out, or returns invalid output.
- Overview API returns saved briefing immediately with generated_at, freshness, generation status, and source health.
- No hardcoded F1 claims, no model-generated chart values, no external search during page render.
- Add tests for idempotency, stale briefing, provider disabled, malformed output, unknown evidence IDs, and failure preserving the previous good result.
- Update README/PROJECT_BRIEF only for implemented behavior.

Before editing, list exact files and intended changes. After editing, run backend tests and relevant frontend checks. Report actual commands/results and blockers.
```

### Prompt 2 --- Paddock Pulse UI

``` text
Implement the frontend for persisted Paddock Pulse using the actual backend contract. Inspect Overview, shared API client, types, and design tokens first.

Create a compact editorial section with one headline and 3–5 developments. Each has reported facts, why it might matter, evidence/source count, and story link. Separate inference from fact and show open questions. Show generation time and freshness. Keep the previous briefing visible while regeneration runs.

Handle no briefing, loading, stale, partial source failure, disabled model, and generation failure. Add a manual regenerate control only if the backend supports it. No fake claims, live indicators, or decorative charts. Preserve floating top navigation and avoid nested card clutter. Ensure keyboard accessibility and responsive desktop/mobile layout.

Do not invent API fields. Run npm run lint and npm run build and report actual output.
```

### Prompt 3 --- Bounded research agent

``` text
Implement P2 from the Your Paddock specification. Inspect AskService, discovery integration, article-body fetcher, source adapters, evidence persistence, schemas, and tests. Do not replace AskService wholesale.

Add an explicit orchestration layer:
1. Retrieve stored articles/stories/claims and structured race data.
2. Assess evidence sufficiency and freshness.
3. If needed and enabled, create at most 3 distinct queries.
4. Use configured SerpApi; use Browserbase Search only as existing supported fallback.
5. Validate URLs (HTTP/S only, no localhost/private IPs, no unsupported schemes), apply source/domain policy, deduplicate.
6. Fetch at most 5 permitted pages within a total time budget.
7. Search snippets remain unverified leads; only fetched, parsed, validated pages become evidence.
8. Persist permitted content/provenance and reuse grounded claim extraction.
9. Synthesize a bounded evidence pack and validate citations against actual source IDs.
10. Persist queries, provider, URLs discovered/fetched/failed, evidence IDs, timings, and status without secrets or sensitive payloads.
11. Return explicit research status: stored_only, live_search_completed, partial_failure, unavailable, or failed.

Respect publisher terms, robots, rate limits, paywalls, logins, CAPTCHAs, and anti-bot restrictions. Never execute model-generated code or arbitrary URLs. No unbounded tool loop, no paid search on dashboard load, and no silent provider fallback. If discovery is disabled, answer from stored evidence and say so.

Add tests for URL validation, duplicates, failed fetches, missing credentials, provider errors, request caps, prompt injection, and citations. Before editing, list exact files; afterwards run tests and report results.
```

### Prompt 4 --- Trend charts

``` text
Implement deterministic historical trend charts only; do not add forecasting yet.

Inspect Jolpica schema, stored historical coverage, frontend chart dependencies, API patterns, and missing-data handling.

Add:
1. Driver/constructor points by round.
2. Points over the last 3 or 5 completed rounds.
3. Finishing-position trend with DNFs/retirements explicit.
4. Qualifying-vs-finish only if both data fields are reliable.

All numeric data comes from structured records and deterministic calculations, never LLM-generated chart points. Include season/window, provenance, last updated, and gaps. Do not label finishing-position trends as pace. Any technical-story timeline overlay must be labeled temporal context, not causation. Reuse existing chart dependencies if possible; keep Overview to at most two charts initially. Add tests for calculation, ordering, missing rounds, DNFs, and season selection.

First report available data coverage and files to change. Run tests, lint, and build. No predictor in this task.
```

### Prompt 5 --- Forecast feasibility audit

``` text
Audit whether a future F1 forecast is justified. Do not implement a predictor.

Inspect real historical coverage and report seasons, races, missing results/qualifying fields, source terms, and data limitations. Propose one target (e.g. points finish or finishing-position band), pre-race features only, leakage-safe chronological splits, baseline, and metrics. Write docs/forecasting-feasibility.md with evidence and a go/no-go recommendation. Do not fabricate coverage, add dependencies, or build UI.
```

### Prompt 6 --- Watchlists

``` text
Implement lightweight local preferences for followed drivers/constructors and briefing categories. Inspect Settings and existing client-side storage. Use preferences for deterministic ranking and Paddock Pulse inputs; changing them invalidates the briefing fingerprint. Do not add authentication/user tables for a single-user prototype unless required. Add tests and document behavior.
```

## 7. Definition of done

A complete demo should show this end-to-end:

1.  Refresh sources; UI distinguishes success, partial failure, no
    changes, and new/updated items.
2.  Unchanged content is not re-extracted.
3.  New evidence triggers a background Paddock Pulse generation.
4.  Overview loads immediately using the latest saved briefing.
5.  Clicking a development opens the story and source links.
6.  Ask Paddock asks "How has Red Bull's form changed this season?"
7.  It retrieves results and reporting, and performs bounded live
    research only if needed/configured.
8.  Every citation points to evidence actually fetched and stored;
    unverified leads are not citations.
9.  The answer separates facts, plausible explanations, and unresolved
    causality.
10. Failed fetch/model calls are shown honestly and do not destroy the
    last good briefing.
11. Charts use real data and state the time window and source.
12. Forecasting is not shown until historical evaluation supports it.
13. Tests, lint, and build are run and their real results documented.

## 8. Do not build yet

Avoid multiple autonomous agents, unbounded tool loops, a vector
database before SQL retrieval is evaluated, a graph database, live
telemetry/team radio, a race-winner predictor trained on a few
current-season races, arbitrary-domain crawling, paid API calls on every
page load, hidden cloud fallback, or LLM-generated chart values.

**Recommended next action: run Prompt 0, then implement Paddock Pulse
(Prompt 1 and 2).** This gives Gemma a useful automatic role and makes
the dashboard proactive. Then add bounded live research (Prompt 3).
Build charts from structured data after that, and evaluate forecasting
separately.
