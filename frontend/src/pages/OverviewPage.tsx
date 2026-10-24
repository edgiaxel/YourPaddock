import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Calendar, Zap, Newspaper, MessageSquare, AlertCircle, CheckCircle2 } from 'lucide-react'
import { PageLayout, SectionDivider } from '../components/PageLayout'
import { Badge, Skeleton } from '../components/ui'
import { api, ApiError } from '../lib/api'

type ApiStatus = 'checking' | 'ok' | 'error'

export default function OverviewPage() {
  const [apiStatus, setApiStatus] = useState<ApiStatus>('checking')

  useEffect(() => {
    api.health()
      .then(() => setApiStatus('ok'))
      .catch((e: unknown) => {
        if (e instanceof ApiError) console.warn('Health check failed:', e.message)
        setApiStatus('error')
      })
  }, [])

  return (
    <PageLayout>
      {/* Hero */}
      <section className="mb-10">
        <div className="flex items-center gap-2 mb-2">
          <Badge variant="official">2026 Season</Badge>
          {/* [FIXTURE] Remove once real data is connected */}
          <Badge variant="technical">Fixture data</Badge>
        </div>
        <h1
          className="text-3xl sm:text-4xl font-extrabold leading-tight tracking-tight mb-2"
          style={{ color: 'var(--color-text-primary)' }}
        >
          Your Paddock
        </h1>
        <p className="text-base" style={{ color: 'var(--color-text-secondary)' }}>
          Every development. One briefing. Understand the story behind the timing screen.
        </p>
      </section>

      {/* Backend status */}
      <div
        className="flex items-center gap-2 mb-8 px-3 py-2 rounded-lg text-sm"
        style={{
          background: 'var(--color-surface)',
          border: '1px solid var(--color-border)',
        }}
      >
        {apiStatus === 'checking' && (
          <>
            <Skeleton className="w-4 h-4 rounded-full" />
            <span style={{ color: 'var(--color-text-secondary)' }}>Connecting to backend…</span>
          </>
        )}
        {apiStatus === 'ok' && (
          <>
            <CheckCircle2 size={15} style={{ color: 'var(--color-success)' }} aria-hidden />
            <span style={{ color: 'var(--color-success)' }}>Backend connected</span>
          </>
        )}
        {apiStatus === 'error' && (
          <>
            <AlertCircle size={15} style={{ color: 'var(--color-error)' }} aria-hidden />
            <span style={{ color: 'var(--color-error)' }}>
              Backend unreachable — start the FastAPI server on :8000
            </span>
          </>
        )}
      </div>

      <SectionDivider label="Quick access" />

      {/* Quick access cards */}
      <nav
        aria-label="Quick access"
        className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-10"
      >
        {[
          {
            to: '/news',
            icon: Newspaper,
            title: 'News & Timeline',
            description: "Browse collected stories, filter by category, and see what's new.",
          },
          {
            to: '/races',
            icon: Calendar,
            title: 'Race Centre',
            description: '2026 calendar, results, driver standings, and constructors.',
          },
          {
            to: '/ask',
            icon: MessageSquare,
            title: 'Ask Paddock',
            description: 'Investigate a question grounded in retrieved source evidence.',
          },
          {
            to: '/settings',
            icon: Zap,
            title: 'Settings & Sources',
            description: 'Configure theme, timezone, source status, and refresh options.',
          },
        ].map(({ to, icon: Icon, title, description }) => (
          <Link
            key={to}
            to={to}
            className="card flex items-start gap-4 p-5 no-underline transition-all duration-150"
            style={{ color: 'inherit' }}
            onMouseEnter={e => {
              ;(e.currentTarget as HTMLAnchorElement).style.borderColor =
                'var(--color-accent)'
              ;(e.currentTarget as HTMLAnchorElement).style.background =
                'var(--color-surface-raised)'
            }}
            onMouseLeave={e => {
              ;(e.currentTarget as HTMLAnchorElement).style.borderColor =
                'var(--color-border)'
              ;(e.currentTarget as HTMLAnchorElement).style.background =
                'var(--color-surface)'
            }}
          >
            <div
              className="flex items-center justify-center w-10 h-10 rounded-lg shrink-0"
              style={{ background: 'rgba(225, 6, 0, 0.10)' }}
            >
              <Icon size={18} style={{ color: 'var(--color-accent)' }} aria-hidden />
            </div>
            <div>
              <p className="font-semibold text-sm" style={{ color: 'var(--color-text-primary)' }}>
                {title}
              </p>
              <p className="text-xs mt-0.5" style={{ color: 'var(--color-text-secondary)' }}>
                {description}
              </p>
            </div>
          </Link>
        ))}
      </nav>

      <SectionDivider label="Paddock timeline" />

      {/* Placeholder timeline */}
      <div
        className="rounded-xl p-6 text-center"
        style={{
          background: 'var(--color-surface)',
          border: '1px solid var(--color-border)',
        }}
      >
        <Newspaper size={28} style={{ color: 'var(--color-text-secondary)', margin: '0 auto 0.75rem' }} aria-hidden />
        <p className="font-semibold text-sm" style={{ color: 'var(--color-text-primary)' }}>
          No stories yet
        </p>
        <p className="text-xs mt-1" style={{ color: 'var(--color-text-secondary)' }}>
          Stories will appear here after the first refresh. Source ingestion is implemented in Stage 4.
        </p>
      </div>
    </PageLayout>
  )
}
