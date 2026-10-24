import { useEffect, useState } from 'react'
import { Server, Database, Cpu, CheckCircle2, AlertCircle, Sun, Moon, Info } from 'lucide-react'
import { PageLayout, SectionDivider } from '../components/PageLayout'
import { Badge, Skeleton } from '../components/ui'
import { useTheme } from '../lib/theme'
import { api, type HealthResponse } from '../lib/api'

export default function SettingsPage() {
  const { theme, toggle } = useTheme()
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthStatus, setHealthStatus] = useState<'loading' | 'connected' | 'error'>('loading')

  useEffect(() => {
    api.health()
      .then(res => {
        setHealth(res)
        setHealthStatus('connected')
      })
      .catch(() => {
        setHealthStatus('error')
      })
  }, [])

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
        <div className="card p-5">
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
                  AI Model Architecture
                </p>
                <p className="text-xs mt-0.5" style={{ color: 'var(--color-text-secondary)' }}>
                  Primary candidate: Local Gemma (via Ollama). Optional explicit fallback: Gemini API.
                </p>
                <div className="flex items-center gap-2 mt-3">
                  <Badge variant="official">Gemma 2 / Local</Badge>
                  <Badge variant="technical">Strict Pydantic JSON</Badge>
                </div>
              </div>
            </div>
            <Badge variant="technical">Stage 5 Pipeline</Badge>
          </div>
        </div>
      </section>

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
