import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight, MapPin, MessageSquare, Trophy, Users } from 'lucide-react'
import { PageLayout, SectionDivider } from '../components/PageLayout'
import { RefreshControl } from '../components/RefreshControl'
import { FreshnessNotice, NewsItemCard, StoryCardView } from '../components/news'
import { PulseSection } from '../components/PulseSection'
import { TrendCharts } from '../components/TrendCharts'
import { Skeleton } from '../components/ui'
import { ApiError, api, type OverviewResponse, type TrendsResponse } from '../lib/api'
import { useTimezone } from '../lib/timezone'
import { watchlistQuery } from '../lib/watchlist'

export default function OverviewPage() {
  const { formatDateTime, getRelativeTime } = useTimezone()
  const [overview, setOverview] = useState<OverviewResponse | null>(null)
  const [trends, setTrends] = useState<TrendsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    api
      .getOverview(watchlistQuery())
      .then(data => {
        setOverview(data)
        api.getTrends(data.season, 5).then(setTrends).catch(() => setTrends(null))
      })
      .catch((caught: unknown) => {
        setError(caught instanceof ApiError ? caught.message : 'Could not load overview.')
      })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (overview?.pulse?.state !== 'generating') return
    let ticks = 0
    const timer = window.setInterval(() => {
      ticks += 1
      if (ticks > 40) {
        window.clearInterval(timer)
        return
      }
      load()
    }, 4000)
    return () => window.clearInterval(timer)
  }, [overview?.pulse?.state, load])

  const nextRace = overview?.next_race
  const nextRel = nextRace?.sessions[0]?.starts_at ? getRelativeTime(nextRace.sessions[0].starts_at) : null
  const changes = overview?.changes

  return (
    <PageLayout>
      <section className="mb-8 flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs mb-2" style={{ color: 'var(--color-text-secondary)' }}>
            {overview ? `${overview.season} season` : 'Season'}
          </p>
          <h1
            className="text-3xl sm:text-4xl font-extrabold leading-tight tracking-tight mb-2"
            style={{ color: 'var(--color-text-primary)' }}
          >
            Your Paddock
          </h1>
          <p className="text-base" style={{ color: 'var(--color-text-secondary)' }}>
            Every development. One briefing. Understand the story behind the timing screen.
          </p>
        </div>
        <RefreshControl onSettled={load} />
      </section>

      <PulseSection
        pulse={overview?.pulse ?? null}
        loading={loading && !overview}
        refreshStatus={overview?.latest_refresh?.status ?? null}
        sourceFailures={(overview?.news_sources ?? []).filter(source => source.last_error).map(source => source.name)}
        onChange={load}
      />
      {trends && trends.driver_points_by_round.length > 0 && <TrendCharts trends={trends} variant="overview" />}
      {overview && <FreshnessNotice sources={overview.news_sources} />}
      {error && (
        <p className="text-xs mb-6" style={{ color: 'var(--color-error)' }} role="alert">
          {error}
        </p>
      )}

      {loading && !overview ? (
        <Skeleton className="h-36 w-full rounded-xl mb-10" />
      ) : nextRace ? (
        <section className="mb-10">
          <div
            className="card p-6 sm:p-7"
            style={{ borderLeft: '4px solid var(--color-accent)' }}
          >
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
              <span className="text-[11px] font-semibold" style={{ color: 'var(--color-accent)' }}>
                Next Grand Prix · Round {nextRace.round_number}
              </span>
              {nextRel && (
                <span className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
                  {nextRel.text}
                </span>
              )}
            </div>
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div>
                <h2 className="text-2xl font-extrabold tracking-tight mb-1" style={{ color: 'var(--color-text-primary)' }}>
                  {nextRace.name}
                </h2>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs" style={{ color: 'var(--color-text-secondary)' }}>
                  {nextRace.circuit && (
                    <span className="flex items-center gap-1">
                      <MapPin size={13} aria-hidden />
                      {nextRace.circuit.name}
                      {nextRace.circuit.locality ? ` · ${nextRace.circuit.locality}` : ''}
                    </span>
                  )}
                  <span>{nextRace.race_date}</span>
                  {nextRace.sessions[0] && (
                    <span>Next session {formatDateTime(nextRace.sessions[0].starts_at)}</span>
                  )}
                </div>
              </div>
              <Link
                to={`/races/${nextRace.id}`}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-bold text-white no-underline self-start"
                style={{ background: 'var(--color-accent)' }}
              >
                Race Centre <ChevronRight size={14} aria-hidden />
              </Link>
            </div>
          </div>
        </section>
      ) : (
        <p className="text-sm mb-10" style={{ color: 'var(--color-text-secondary)' }}>
          No upcoming race in the loaded calendar.
        </p>
      )}

      {overview && (overview.top_drivers.length > 0 || overview.top_constructors.length > 0) && (
        <section className="mb-10">
          <SectionDivider label="Championship" />
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="card p-5">
              <div className="flex items-center justify-between mb-4">
                <h3 className="font-bold text-sm flex items-center gap-2" style={{ color: 'var(--color-text-primary)' }}>
                  <Trophy size={16} style={{ color: 'var(--color-accent)' }} aria-hidden />
                  Drivers
                </h3>
                <Link to="/races" className="text-xs no-underline" style={{ color: 'var(--color-accent)' }}>
                  Full table
                </Link>
              </div>
              <ol className="space-y-2">
                {overview.top_drivers.slice(0, 5).map(row => (
                  <li key={row.id} className="flex items-center justify-between text-xs">
                    <span>
                      <span className="font-mono mr-2" style={{ color: 'var(--color-text-secondary)' }}>
                        {row.position}
                      </span>
                      {row.driver.full_name}
                    </span>
                    <span className="font-mono">{Number(row.points)} pts</span>
                  </li>
                ))}
              </ol>
            </div>
            <div className="card p-5">
              <div className="flex items-center justify-between mb-4">
                <h3 className="font-bold text-sm flex items-center gap-2" style={{ color: 'var(--color-text-primary)' }}>
                  <Users size={16} style={{ color: 'var(--color-accent)' }} aria-hidden />
                  Constructors
                </h3>
                <Link to="/races" className="text-xs no-underline" style={{ color: 'var(--color-accent)' }}>
                  Full table
                </Link>
              </div>
              <ol className="space-y-2">
                {overview.top_constructors.slice(0, 5).map(row => (
                  <li key={row.id} className="flex items-center justify-between text-xs">
                    <span>
                      <span className="font-mono mr-2" style={{ color: 'var(--color-text-secondary)' }}>
                        {row.position}
                      </span>
                      {row.constructor.name}
                    </span>
                    <span className="font-mono">{Number(row.points)} pts</span>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>
      )}

      <section className="mb-10">
        <SectionDivider label="Developments" />
        {overview && overview.timeline.length > 0 ? (
          <ul className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {overview.timeline.map(story => (
              <li key={story.id}>
                <StoryCardView story={story} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>
            No grouped developments yet. Refresh to collect news.
          </p>
        )}
        <Link to="/news" className="inline-block mt-3 text-xs no-underline" style={{ color: 'var(--color-accent)' }}>
          All developments
        </Link>
      </section>

      <section className="mb-10">
        <SectionDivider label="Important items" />
        {overview && overview.top_news.length > 0 ? (
          <ul className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {overview.top_news.map(item => (
              <li key={item.id}>
                <NewsItemCard item={item} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>
            No higher-importance items yet.
          </p>
        )}
      </section>

      <section className="mb-10">
        <SectionDivider label="Since last successful refresh" />
        {changes && changes.items.length > 0 ? (
          <ul className="space-y-2 text-sm">
            {changes.items.map(change => (
              <li key={`${change.kind}-${change.item.id}`}>
                <span className="text-[11px] mr-2" style={{ color: 'var(--color-text-secondary)' }}>
                  {change.kind}
                </span>
                <Link
                  to={change.item.story ? `/stories/${change.item.story.id}` : '/news'}
                  className="no-underline"
                  style={{ color: 'var(--color-text-primary)' }}
                >
                  {change.item.title}
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>
            Nothing new since the previous successful refresh.
          </p>
        )}
        {changes?.structured.map(row => (
          <p key={row.source_name} className="text-xs mt-2" style={{ color: 'var(--color-text-secondary)' }}>
            {row.source_name}: {row.items_new} new · {row.items_updated} updated
          </p>
        ))}
      </section>

      <section className="mb-6">
        <Link
          to="/ask"
          className="card flex items-center gap-4 p-5 no-underline"
          style={{ color: 'inherit' }}
        >
          <MessageSquare size={20} style={{ color: 'var(--color-accent)' }} aria-hidden />
          <div>
            <p className="font-semibold text-sm" style={{ color: 'var(--color-text-primary)' }}>
              Ask Paddock
            </p>
            <p className="text-xs mt-0.5" style={{ color: 'var(--color-text-secondary)' }}>
              Investigate a question from retrieved source evidence. Citations stay attached to the original articles.
            </p>
          </div>
        </Link>
      </section>
    </PageLayout>
  )
}
