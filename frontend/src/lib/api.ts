/**
 * API client — typed fetch wrapper over the configured backend API prefix (/api/v1).
 */
const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? ''

export class ApiError extends Error {
  readonly status: number
  readonly code?: string
  readonly details?: Record<string, string>

  constructor(status: number, message: string, code?: string, details?: Record<string, string>) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    headers: { 'Content-Type': 'application/json', ...init?.headers },
    ...init,
  })

  if (!response.ok) {
    let message = response.statusText
    let code: string | undefined
    let details: Record<string, string> | undefined
    try {
      const errorJson = await response.json()
      if (errorJson.error) {
        message = errorJson.error.message || message
        code = errorJson.error.code
        details = errorJson.error.details
      }
    } catch {
      // Non-json error response
    }
    throw new ApiError(response.status, message, code, details)
  }

  return response.json() as Promise<T>
}

// ── Models & Types ────────────────────────────────────────────────────────────

export interface HealthResponse {
  status: string
  app: string
  version: string
  timestamp: string
}

export interface CircuitOut {
  id: string
  external_id: string
  name: string
  locality: string | null
  country: string | null
  latitude: number | string | null
  longitude: number | string | null
}

export interface SessionOut {
  id: string
  session_type: string
  starts_at: string
  status: string
}

export interface DriverOut {
  id: string
  external_id: string
  code: string | null
  given_name: string
  family_name: string
  full_name: string
  nationality: string | null
  url: string | null
}

export interface ConstructorOut {
  id: string
  external_id: string
  name: string
  nationality: string | null
  url: string | null
}

export interface RaceResultOut {
  id: string
  position: number | null
  points: number | string
  status: string | null
  grid_position: number | null
  laps: number | null
  driver: DriverOut
  constructor: ConstructorOut
  source_id: string | null
  fetched_at: string | null
}

export interface RaceSummaryOut {
  id: string
  season: number
  round_number: number
  name: string
  race_date: string
  official_url: string | null
  status: string
  circuit: CircuitOut | null
  sessions: SessionOut[]
  has_results: boolean
  source_id: string | null
  fetched_at: string | null
}

export interface RaceDetailOut extends RaceSummaryOut {
  results: RaceResultOut[]
  source_name: string | null
  source_url: string | null
}

export interface CalendarResponse {
  season: number
  available_seasons: number[]
  races: RaceSummaryOut[]
  next_race_id: string | null
  last_updated_at: string | null
  source_attribution: string
}

export interface DriverStandingOut {
  id: string
  position: number
  points: number | string
  wins: number
  driver: DriverOut
  constructor: ConstructorOut | null
  race_id: string
  round_number: number
  season: number
  source_name: string | null
  fetched_at: string | null
}

export interface DriverStandingsResponse {
  season: number
  available_seasons: number[]
  round_number: number | null
  round_name: string | null
  items: DriverStandingOut[]
  last_updated_at: string | null
  source_attribution: string
}

export interface ConstructorStandingOut {
  id: string
  position: number
  points: number | string
  wins: number
  constructor: ConstructorOut
  race_id: string
  round_number: number
  season: number
  source_name: string | null
  fetched_at: string | null
}

export interface ConstructorStandingsResponse {
  season: number
  available_seasons: number[]
  round_number: number | null
  round_name: string | null
  items: ConstructorStandingOut[]
  last_updated_at: string | null
  source_attribution: string
}

export type ReportLabel = 'official' | 'confirmed' | 'analysis' | 'rumour'
export type StoryCategory = 'technical' | 'team_driver' | 'fia_regulation' | 'race_weekend' | 'result' | 'other'
export type StoryStatus = 'developing' | 'confirmed' | 'resolved' | 'stale' | 'disputed'
export type FreshnessState = 'fresh' | 'stale' | 'failed' | 'never'
export type RefreshPhase = 'fetching' | 'analysing' | 'done'
export type RefreshStatus = 'queued' | 'running' | 'success' | 'partial_success' | 'failed'
export type EntityType = 'driver' | 'constructor' | 'race' | 'regulation'
export type ClaimType = 'fact' | 'analysis' | 'rumour' | 'prediction' | 'unknown'

export interface SourceRef {
  id: string
  slug: string
  name: string
  source_type: string
  attribution_text: string | null
}

export interface EntityOut {
  type: EntityType
  key: string
  name: string
}

export interface ModelProvenance {
  provider: string
  model: string
  prompt_version: string | null
  generated_at: string | null
}

export interface StoryRef {
  id: string
  title: string
  item_count: number
}

export interface NewsItemOut {
  id: string
  title: string
  url: string
  image_url: string | null
  excerpt: string | null
  author: string | null
  published_at: string | null
  first_seen_at: string
  event_at: string
  last_changed_at: string | null
  version_count: number
  source: SourceRef
  label: ReportLabel | null
  label_basis: string | null
  category: StoryCategory | null
  importance: number | null
  analysis_status: string | null
  summary: string | null
  summary_provenance: ModelProvenance | null
  entities: EntityOut[]
  story: StoryRef | null
}

export interface SourceFreshness {
  id: string
  slug: string
  name: string
  source_type: string
  enabled: boolean
  state: FreshnessState
  last_attempt_at: string | null
  last_success_at: string | null
  last_error: string | null
}

export interface RefreshError {
  source_slug: string | null
  message: string
}

export interface RefreshBrief {
  id: string
  status: RefreshStatus
  trigger_type: string
  phase: RefreshPhase | null
  started_at: string
  finished_at: string | null
  items_new: number
  items_updated: number
  summary: string | null
  errors: RefreshError[]
  analysis_error: string | null
}

export interface NewsListResponse {
  items: NewsItemOut[]
  total: number
  page: number
  page_size: number
  sources: SourceFreshness[]
  latest_refresh: RefreshBrief | null
}

export interface FacetValue {
  key: string
  name: string
  count: number
}

export interface NewsFacets {
  labels: FacetValue[]
  categories: FacetValue[]
  sources: FacetValue[]
  drivers: FacetValue[]
  constructors: FacetValue[]
  races: FacetValue[]
  regulations: FacetValue[]
}

export interface LeadItem {
  id: string
  title: string
  url: string
  source_name: string
}

export interface StoryCard {
  id: string
  slug: string
  title: string
  summary: string | null
  summary_provenance: ModelProvenance | null
  category: StoryCategory
  status: StoryStatus
  importance: number
  first_published_at: string | null
  last_updated_at: string
  item_count: number
  source_count: number
  labels: ReportLabel[]
  lead_item: LeadItem | null
  image_url: string | null
  entities: EntityOut[]
}

export interface StoryListResponse {
  items: StoryCard[]
  total: number
  page: number
  page_size: number
}

export interface ClaimOut {
  id: string
  source_item_id: string
  text: string
  claim_type: ClaimType
  evidence_excerpt: string | null
  provenance: ModelProvenance | null
}

export interface StoryItemOut extends NewsItemOut {
  article_text: string | null
  link_reason: string | null
  link_score: number | string | null
  linked_at: string
  uncertainties: string[]
  claims: ClaimOut[]
}

export interface ClaimsByType {
  reported_as_fact: ClaimOut[]
  analysis: ClaimOut[]
  unconfirmed: ClaimOut[]
  unknown: ClaimOut[]
}

export interface StoryDetail extends StoryCard {
  items: StoryItemOut[]
  claims: ClaimsByType
  related_stories: StoryCard[]
  last_analysed_at: string | null
}

export interface ChangeItem {
  kind: 'new' | 'updated'
  observed_at: string
  item: NewsItemOut
}

export interface StructuredChange {
  source_name: string
  items_new: number
  items_updated: number
}

export interface ChangesResponse {
  since: string | null
  latest_success: RefreshBrief | null
  total: number
  items: ChangeItem[]
  structured: StructuredChange[]
}

export interface PulseDevelopment {
  title: string
  reported: string
  why_it_matters: string
  story_id: string
  source_item_ids: string[]
  confidence: string
  status: string
  source_count: number
}

export interface PulseOut {
  state: 'fresh' | 'stale' | 'generating' | 'failed' | 'unavailable' | 'disabled' | string
  model_enabled: boolean
  headline: string | null
  developments: PulseDevelopment[]
  open_questions: string[]
  watch_items: string[]
  generated_at: string | null
  model_provider: string | null
  model_name: string | null
  prompt_version: string | null
  error: string | null
}

export interface OverviewResponse {
  season: number
  next_race: RaceSummaryOut | null
  top_drivers: DriverStandingOut[]
  top_constructors: ConstructorStandingOut[]
  last_refresh_at: string | null
  active_sources_count: number
  timeline: StoryCard[]
  top_news: NewsItemOut[]
  changes: ChangesResponse | null
  latest_refresh: RefreshBrief | null
  news_sources: SourceFreshness[]
  pulse: PulseOut | null
}

export interface RefreshAccepted {
  run_id: string
  status: RefreshStatus
}

export interface RefreshRunSourceRead {
  source_id: string
  source_slug: string
  source_name: string
  status: string
  started_at: string
  finished_at: string
  requests_made: number
  items_discovered: number
  items_new: number
  items_updated: number
  items_unchanged: number
  items_invalid: number
  error_kind: string | null
  error_message: string | null
  warnings: string[]
}

export interface RefreshRunRead {
  id: string
  trigger_type: string
  status: RefreshStatus
  started_at: string
  finished_at: string | null
  sources_attempted: number
  items_discovered: number
  items_new: number
  items_updated: number
  items_skipped: number
  errors: RefreshError[]
  summary: string | null
  phase: RefreshPhase | null
  items_processed: number
  items_extracted: number
  extraction_failures: number
  extraction_pending: number
  analysis_error: string | null
  sources: RefreshRunSourceRead[]
}

export interface AskRequest {
  question: string
  story_id?: string
  prior_investigation_id?: string
  request_fresh?: boolean
  discover?: boolean
}

export interface AskStatement {
  text: string
  citations: string[]
  kind: 'fact' | 'inference'
}

export interface AskEvidence {
  label: string
  source_item_id: string
  title: string
  url: string
  publisher: string
  published_at: string | null
  event_at: string
  excerpt: string | null
  supporting_excerpts: string[]
  story_id: string | null
  used_in_answer: boolean
}

export interface DiscoveryHit {
  title: string
  url: string
  snippet: string | null
  provider: string
  verified: boolean
}

export interface TrendsResponse {
  season: number
  available_seasons: number[]
  window: number
  attribution: string
  last_updated_at: string | null
  note: string
  qualifying_vs_finish: null
  qualifying_reason: string
  gaps: { round_number: number; race_name: string; reason: string }[]
  driver_points_by_round: {
    key: string
    name: string
    total: number
    points: { round_number: number; race_name: string; earned: number; cumulative: number }[]
  }[]
  constructor_points_by_round: {
    key: string
    name: string
    total: number
    points: { round_number: number; race_name: string; earned: number; cumulative: number }[]
  }[]
  recent_points: {
    last: number
    rounds: { round_number: number; race_name: string }[]
    drivers: { key: string; name: string; points: number }[]
  }
  finish_trend: {
    key: string
    name: string
    rounds: { round_number: number; race_name: string; position: number | null; outcome: string; status: string | null }[]
  }[]
}

export interface IntegrationStatus {
  integrations: {
    sentry: boolean
    serpapi: boolean
    browserbase_search: boolean
    browserbase_sessions: boolean
  }
}

export interface InvestigationRead {
  id: string
  question: string
  status: 'running' | 'completed' | 'failed'
  answer: string | null
  facts: AskStatement[]
  inferences: AskStatement[]
  unresolved: string[]
  evidence: AskEvidence[]
  discovery: DiscoveryHit[]
  discovery_error: string | null
  research_status: string | null
  story_id: string | null
  parent_id: string | null
  model_provider: string | null
  model_name: string | null
  prompt_version: string | null
  latency_ms: number | null
  error: string | null
  created_at: string
  finished_at: string | null
}

export interface AIStatusResponse {
  provider: string
  model: string | null
  enabled: boolean
  reachable: boolean
  model_available: boolean
  detail: string | null
  runs_locally: boolean
}

export interface NewsQuery {
  q?: string
  label?: ReportLabel
  category?: StoryCategory
  source?: string
  driver?: string
  constructorKey?: string
  race?: string
  regulation?: string
  date_from?: string
  date_to?: string
  since?: string
  min_importance?: number
  one_per_story?: boolean
  story_id?: string
  page?: number
  page_size?: number
}

export interface StoryQuery {
  q?: string
  category?: StoryCategory
  status?: StoryStatus
  driver?: string
  constructorKey?: string
  race?: string
  page?: number
  page_size?: number
}

function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

function newsQs(query: NewsQuery): string {
  return qs({
    q: query.q,
    label: query.label,
    category: query.category,
    source: query.source,
    driver: query.driver,
    constructor: query.constructorKey,
    race: query.race,
    regulation: query.regulation,
    date_from: query.date_from,
    date_to: query.date_to,
    since: query.since,
    min_importance: query.min_importance,
    one_per_story: query.one_per_story,
    story_id: query.story_id,
    page: query.page,
    page_size: query.page_size,
  })
}

function storyQs(query: StoryQuery): string {
  return qs({
    q: query.q,
    category: query.category,
    status: query.status,
    driver: query.driver,
    constructor: query.constructorKey,
    race: query.race,
    page: query.page,
    page_size: query.page_size,
  })
}

// ── API Methods ──────────────────────────────────────────────────────────────

export const api = {
  health: (): Promise<HealthResponse> => request<HealthResponse>('/api/v1/health'),
  healthDb: (): Promise<Record<string, unknown>> => request<Record<string, unknown>>('/api/v1/health/db'),

  getRaces: (season?: number): Promise<CalendarResponse> =>
    request<CalendarResponse>(`/api/v1/races${qs({ season })}`),
  getRace: (raceId: string): Promise<RaceDetailOut> =>
    request<RaceDetailOut>(`/api/v1/races/${raceId}`),
  getRaceResults: (raceId: string): Promise<RaceResultOut[]> =>
    request<RaceResultOut[]>(`/api/v1/races/${raceId}/results`),

  getDriverStandings: (season?: number, round?: number): Promise<DriverStandingsResponse> =>
    request<DriverStandingsResponse>(`/api/v1/standings/drivers${qs({ season, round })}`),
  getConstructorStandings: (season?: number, round?: number): Promise<ConstructorStandingsResponse> =>
    request<ConstructorStandingsResponse>(`/api/v1/standings/constructors${qs({ season, round })}`),

  getOverview: (query = ''): Promise<OverviewResponse> => request<OverviewResponse>(`/api/v1/overview${query}`),
  regeneratePulse: (body: { drivers: string[]; constructors: string[]; categories: string[] }): Promise<{ state: string }> =>
    request<{ state: string }>('/api/v1/overview/pulse', { method: 'POST', body: JSON.stringify(body) }),
  getTrends: (season?: number, window = 5): Promise<TrendsResponse> =>
    request<TrendsResponse>(`/api/v1/trends?window=${window}${season ? `&season=${season}` : ''}`),

  getNews: (query: NewsQuery = {}): Promise<NewsListResponse> =>
    request<NewsListResponse>(`/api/v1/news${newsQs(query)}`),
  getNewsFacets: (query: NewsQuery = {}): Promise<NewsFacets> =>
    request<NewsFacets>(`/api/v1/news/facets${newsQs(query)}`),
  getNewsChanges: (): Promise<ChangesResponse> => request<ChangesResponse>('/api/v1/news/changes'),

  getStories: (query: StoryQuery = {}): Promise<StoryListResponse> =>
    request<StoryListResponse>(`/api/v1/stories${storyQs(query)}`),
  getStory: (storyId: string): Promise<StoryDetail> =>
    request<StoryDetail>(`/api/v1/stories/${storyId}`),

  getAIStatus: (): Promise<AIStatusResponse> => request<AIStatusResponse>('/api/v1/ai/status'),
  getIntegrations: (): Promise<IntegrationStatus> => request<IntegrationStatus>('/api/v1/integrations/status'),

  ask: (body: AskRequest): Promise<InvestigationRead> =>
    request<InvestigationRead>('/api/v1/ask', { method: 'POST', body: JSON.stringify(body) }),
  getInvestigation: (id: string): Promise<InvestigationRead> =>
    request<InvestigationRead>(`/api/v1/investigations/${id}`),

  triggerRefresh: (): Promise<RefreshAccepted> =>
    request<RefreshAccepted>('/api/v1/refresh', { method: 'POST' }),
  getRefreshStatus: (runId: string): Promise<RefreshRunRead> =>
    request<RefreshRunRead>(`/api/v1/refresh/${runId}`),
  getLatestRefresh: async (): Promise<RefreshRunRead | null> => {
    try {
      return await request<RefreshRunRead>('/api/v1/refresh/latest')
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null
      throw error
    }
  },
}
