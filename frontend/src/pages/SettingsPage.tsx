import { useEffect, useState } from 'react'
import { Server, Database, Cpu, CheckCircle2, AlertCircle, Sun, Moon, Info } from 'lucide-react'
import { PageLayout, SectionDivider } from '../components/PageLayout'
import { Badge, Skeleton } from '../components/ui'
import { useTheme } from '../lib/theme'
import { POPULAR_TIMEZONES, useTimezone } from '../lib/timezone'
import { api, type AIStatusResponse, type ConstructorStandingsResponse, type DriverStandingsResponse, type HealthResponse, type IntegrationStatus } from '../lib/api'
import { STORY_CATEGORIES, readWatchlist, writeWatchlist, type Watchlist } from '../lib/watchlist'
import { captureFrontendTestError } from '../lib/sentry'

export default function SettingsPage() {
  const { theme, toggle } = useTheme()
  const { timezone, setTimezone, effectiveTimezone } = useTimezone()
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthStatus, setHealthStatus] = useState<'loading' | 'connected' | 'error'>('loading')
  const [ai, setAi] = useState<AIStatusResponse | null>(null)
  const [integrations, setIntegrations] = useState<IntegrationStatus | null>(null)
  const [sentryNote, setSentryNote] = useState<string | null>(null)
  const [watch, setWatch] = useState<Watchlist>(() => readWatchlist())
  const [drivers, setDrivers] = useState<DriverStandingsResponse | null>(null)
  const [constructors, setConstructors] = useState<ConstructorStandingsResponse | null>(null)

  useEffect(() => {
    api.health()
      .then(res => {
        setHealth(res)
        setHealthStatus('connected')
      })
      .catch(() => {
        setHealthStatus('error')
      })
    api.getAIStatus()
      .then(setAi)
      .catch(() => setAi(null))
    api.getIntegrations()
      .then(setIntegrations)
      .catch(() => setIntegrations(null))
    api.getDriverStandings().then(setDrivers).catch(() => setDrivers(null))
    api.getConstructorStandings().then(setConstructors).catch(() => setConstructors(null))
  }, [])

  function toggleWatch(list: keyof Watchlist, value: string) {
    setWatch(current => {
      const next = {
        ...current,
        [list]: current[list].includes(value)
          ? current[list].filter(item => item !== value)
          : [...current[list], value],
      }
      writeWatchlist(next)
      return next
    })
  }

  return (
    <PageLayout
      title="Settings & System Diagnostics"
      description="System status, active providers, and client configuration."
    >
      {/* Preferences Section */}
      <section className="mb-8">
        <h2 className="text-sm font-semibold uppercase tracking-wider mb-3" style={{ color: 'var(--color-text-secondary)', letterSpacing: '0.08em' }}>
          Interface Preferences
        </h2>
        <div className="card p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium" style={{ color: 'var(--color-text-primary)' }}>
                Color Theme
              </p>
              <p className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
                Motorsport dark mode is the recommended default.
              </p>
            </div>
            <button
              type="button"
              onClick={toggle}
              className="flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold cursor-pointer transition-colors"
              style={{
                background: 'var(--color-surface-raised)',
                color: 'var(--color-text-primary)',
                border: '1px solid var(--color-border)',
              }}
            >
              {theme === 'dark' ? (
                <>
                  <Sun size={14} aria-hidden />
                  <span>Switch to Light</span>
                </>
              ) : (
                <>
                  <Moon size={14} aria-hidden />
                  <span>Switch to Dark</span>
                </>
              )}
            </button>
          </div>

          <div className="pt-4 border-t border-[var(--color-border)] flex items-center justify-between">
            <div>
              <p className="text-sm font-medium" style={{ color: 'var(--color-text-primary)' }}>
                Grand Prix Display Timezone
              </p>
              <p className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
                Selected zone: {effectiveTimezone}
              </p>
            </div>
            <select
              value={timezone}
              onChange={e => setTimezone(e.target.value)}
              className="bg-[var(--color-surface-raised)] border border-[var(--color-border)] text-[var(--color-text-primary)] text-xs rounded-lg px-3 py-2 cursor-pointer outline-none focus:border-[var(--color-accent)]"
            >
              {POPULAR_TIMEZONES.map(tz => (
                <option key={tz.value} value={tz.value}>
                  {tz.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      </section>

      <section className="mb-8">
        <h2 className="text-sm font-semibold mb-3" style={{ color: 'var(--color-text-secondary)' }}>
          Followed names
        </h2>
        <div className="card p-5 space-y-4">
          <p className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
            Saved in this browser. Paddock Pulse ranks matching stories first. Changing this list changes the briefing fingerprint, so the saved briefing is marked stale until you write it again. There is no account.
          </p>
          <fieldset>
            <legend className="text-sm font-medium mb-2" style={{ color: 'var(--color-text-primary)' }}>Drivers</legend>
            <div className="flex flex-wrap gap-2">
              {(drivers?.items ?? []).map(row => (
                <label key={row.driver.id} className="text-xs flex items-center gap-1">
                  <input
                    type="checkbox"
                    checked={watch.drivers.includes(row.driver.family_name)}
                    onChange={() => toggleWatch('drivers', row.driver.family_name)}
                  />
                  {row.driver.family_name}
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset>
            <legend className="text-sm font-medium mb-2" style={{ color: 'var(--color-text-primary)' }}>Constructors</legend>
            <div className="flex flex-wrap gap-2">
              {(constructors?.items ?? []).map(row => (
                <label key={row.constructor.id} className="text-xs flex items-center gap-1">
                  <input
                    type="checkbox"
                    checked={watch.constructors.includes(row.constructor.name)}
                    onChange={() => toggleWatch('constructors', row.constructor.name)}
                  />
                  {row.constructor.name}
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset>
            <legend className="text-sm font-medium mb-2" style={{ color: 'var(--color-text-primary)' }}>Briefing categories</legend>
            <div className="flex flex-wrap gap-2">
              {STORY_CATEGORIES.map(category => (
                <label key={category} className="text-xs flex items-center gap-1">
                  <input
                    type="checkbox"
                    checked={watch.categories.includes(category)}
                    onChange={() => toggleWatch('categories', category)}
                  />
                  {category.replace('_', ' ')}
                </label>
              ))}
            </div>
          </fieldset>
        </div>
      </section>

      <SectionDivider label="Backend & Infrastructure" />

      {/* Backend Diagnostics */}
      <section className="space-y-4 mb-8">
        {/* FastAPI Status */}
        <div className="card p-5">
          <div className="flex items-start justify-between">
            <div className="flex items-start gap-3">
              <Server size={18} className="mt-0.5" style={{ color: 'var(--color-text-secondary)' }} aria-hidden />
              <div>
                <p className="text-sm font-semibold" style={{ color: 'var(--color-text-primary)' }}>
                  FastAPI Backend Service
                </p>
                <p className="text-xs mt-0.5" style={{ color: 'var(--color-text-secondary)' }}>
                  Endpoints mounted under <code>/api/v1</code>
                </p>
                {health && (
                  <p className="text-xs font-mono mt-2" style={{ color: 'var(--color-text-secondary)' }}>
                    Version: {health.version} · Server UTC: {new Date(health.timestamp).toLocaleTimeString()}
                  </p>
                )}
              </div>
            </div>
            <div>
              {healthStatus === 'loading' && (
                <div className="flex items-center gap-1.5 text-xs" style={{ color: 'var(--color-text-secondary)' }}>
                  <Skeleton className="w-3.5 h-3.5 rounded-full" />
                  <span>Checking…</span>
                </div>
              )}
              {healthStatus === 'connected' && (
                <span className="inline-flex items-center gap-1 text-xs font-semibold" style={{ color: 'var(--color-success)' }}>
                  <CheckCircle2 size={14} aria-hidden />
                  <span>Operational</span>
                </span>
              )}
              {healthStatus === 'error' && (
                <span className="inline-flex items-center gap-1 text-xs font-semibold" style={{ color: 'var(--color-error)' }}>
                  <AlertCircle size={14} aria-hidden />
                  <span>Offline</span>
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Database Status */}
        <div className="card p-5">
          <div className="flex items-start justify-between">
            <div className="flex items-start gap-3">
              <Database size={18} className="mt-0.5" style={{ color: 'var(--color-text-secondary)' }} aria-hidden />
              <div>
                <p className="text-sm font-semibold" style={{ color: 'var(--color-text-primary)' }}>
                  Neon PostgreSQL
                </p>
                <p className="text-xs mt-0.5" style={{ color: 'var(--color-text-secondary)' }}>
                  Serverless relational storage for sources, stories, claims, and race data.
                </p>
              </div>
            </div>
            <Badge variant="technical">Stage 2 Pipeline</Badge>
          </div>
        </div>

        {/* Model Provider Diagnostics */}
        <div className="card p-5">
          <div className="flex items-start justify-between">
            <div className="flex items-start gap-3">
              <Cpu size={18} className="mt-0.5" style={{ color: 'var(--color-text-secondary)' }} aria-hidden />
              <div>
                <p className="text-sm font-semibold" style={{ color: 'var(--color-text-primary)' }}>
                  Model provider
                </p>
                <p className="text-xs mt-0.5" style={{ color: 'var(--color-text-secondary)' }}>
                  {ai
                    ? `${ai.provider}${ai.model ? ` · ${ai.model}` : ''}${ai.runs_locally ? ' · local' : ''}`
                    : 'Checking configured provider…'}
                </p>
                {ai?.detail && (
                  <p className="text-xs mt-2" style={{ color: 'var(--color-text-secondary)' }}>
                    {ai.detail}
                  </p>
                )}
                <div className="flex items-center gap-2 mt-3">
                  {ai?.enabled && ai.reachable && ai.model_available ? (
                    <Badge variant="official">Reachable</Badge>
                  ) : (
                    <Badge variant="warning">{ai?.enabled ? 'Unreachable' : 'Disabled'}</Badge>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {integrations && (
        <section className="card p-5 mb-8">
          <p className="text-sm font-semibold mb-2" style={{ color: 'var(--color-text-primary)' }}>
            Optional integrations
          </p>
          <ul className="text-xs space-y-1" style={{ color: 'var(--color-text-secondary)' }}>
            <li>Sentry: {integrations.integrations.sentry ? 'configured' : 'not configured'}</li>
            <li>SerpApi: {integrations.integrations.serpapi ? 'configured' : 'not configured'}</li>
            <li>Browserbase search: {integrations.integrations.browserbase_search ? 'configured' : 'not configured'}</li>
            <li>Browser sessions: {integrations.integrations.browserbase_sessions ? 'configured' : 'not configured'}</li>
          </ul>
          {import.meta.env.DEV && (
            <button
              type="button"
              className="mt-3 text-xs px-2.5 py-1.5 rounded-lg cursor-pointer"
              style={{ border: '1px solid var(--color-border)', background: 'var(--color-surface-raised)', color: 'var(--color-text-primary)' }}
              onClick={() => {
                const id = captureFrontendTestError()
                setSentryNote(id ? `Frontend test event ${id}` : 'Sentry is not configured in this frontend build.')
              }}
            >
              Send a frontend Sentry test
            </button>
          )}
          {sentryNote && (
            <p className="text-xs mt-2" style={{ color: 'var(--color-text-secondary)' }}>{sentryNote}</p>
          )}
        </section>
      )}

      <SectionDivider label="Privacy & Attribution Notice" />

      {/* Compliance / Privacy Policy Box */}
      <div
        className="card p-4 flex items-start gap-3 text-xs"
        style={{
          background: 'rgba(20, 20, 24, 0.4)',
          borderColor: 'var(--color-border)',
          color: 'var(--color-text-secondary)',
        }}
      >
        <Info size={16} className="shrink-0 mt-0.5" style={{ color: 'var(--color-text-secondary)' }} aria-hidden />
        <p className="leading-relaxed">
          Your Paddock respects source rights and copyright. Web retrieved material is treated as untrusted evidence.
          Full copyrighted articles are not mirrored; only normalized facts, short excerpts, and canonical citations
          are preserved. Local Gemma processing ensures source prompts and telemetry stay within configured infrastructure.
        </p>
      </div>
    </PageLayout>
  )
}
