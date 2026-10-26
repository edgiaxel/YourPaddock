import { useEffect, useState, useCallback } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
  Calendar,
  Compass,
  Globe,
  MapPin,
  RefreshCw,
  Trophy,
  Users,
  ChevronRight,
  ShieldAlert,
} from 'lucide-react'
import { PageLayout } from '../components/PageLayout'
import { RaceDetailView } from '../components/RaceDetailView'
import { TrendCharts } from '../components/TrendCharts'
import { Badge, EmptyState, ErrorState, Skeleton } from '../components/ui'
import {
  api,
  type CalendarResponse,
  type DriverStandingsResponse,
  type ConstructorStandingsResponse,
  type RaceSummaryOut,
  type TrendsResponse,
} from '../lib/api'
import { POPULAR_TIMEZONES, useTimezone } from '../lib/timezone'

type ActiveTab = 'calendar' | 'drivers' | 'constructors'

export default function RacesPage() {
  const { raceId } = useParams<{ raceId?: string }>()
  const navigate = useNavigate()
  const { timezone, setTimezone, effectiveTimezone, formatDateTime, getRelativeTime } =
    useTimezone()

  const [activeTab, setActiveTab] = useState<ActiveTab>('calendar')
  const [selectedSeason, setSelectedSeason] = useState<number | undefined>(undefined)

  // Data states
  const [calendar, setCalendar] = useState<CalendarResponse | null>(null)
  const [driverStandings, setDriverStandings] = useState<DriverStandingsResponse | null>(null)
  const [constructorStandings, setConstructorStandings] =
    useState<ConstructorStandingsResponse | null>(null)
  const [trends, setTrends] = useState<TrendsResponse | null>(null)

  // Loading & error states
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)

  // Refresh status
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [refreshMessage, setRefreshMessage] = useState<string | null>(null)

  const loadAllData = useCallback(async (season?: number) => {
    try {
      const cal = await api.getRaces(season)
      const [dStandings, cStandings] = await Promise.all([
        api.getDriverStandings(season).catch(() => null),
        api.getConstructorStandings(season).catch(() => null),
      ])
      setCalendar(cal)
      setDriverStandings(dStandings)
      setConstructorStandings(cStandings)
      api.getTrends(cal.season ?? season, 5).then(setTrends).catch(() => setTrends(null))
      setError(null)
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to load race data.'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    loadAllData(selectedSeason)
  }, [loadAllData, selectedSeason])

  const handleManualRefresh = async () => {
    if (isRefreshing) return
    setIsRefreshing(true)
    setRefreshMessage('Initiating source refresh…')

    try {
      const accepted = await api.triggerRefresh()
      setRefreshMessage('Fetching latest Jolpica & F1 data…')

      // Poll until completed
      const pollInterval = window.setInterval(async () => {
        try {
          const run = await api.getRefreshStatus(accepted.run_id)
          if (run.status === 'success' || run.status === 'partial_success') {
            clearInterval(pollInterval)
            setIsRefreshing(false)
            setRefreshMessage(
              `Refresh complete: ${run.items_new} new, ${run.items_updated} updated.`
            )
            setTimeout(() => setRefreshMessage(null), 4000)
            loadAllData(selectedSeason)
          } else if (run.status === 'failed') {
            clearInterval(pollInterval)
            setIsRefreshing(false)
            setRefreshMessage('Refresh encountered errors.')
            setTimeout(() => setRefreshMessage(null), 4000)
          }
        } catch {
          clearInterval(pollInterval)
          setIsRefreshing(false)
          setRefreshMessage(null)
        }
      }, 1500)
    } catch (err: unknown) {
      setIsRefreshing(false)
      const msg = err instanceof Error ? err.message : 'Could not trigger refresh.'
      setRefreshMessage(msg)
      setTimeout(() => setRefreshMessage(null), 5000)
    }
  }

  // If a specific raceId is in the URL, render the detailed race view
  if (raceId) {
    return (
      <PageLayout>
        <RaceDetailView raceId={raceId} onBack={() => navigate('/races')} />
      </PageLayout>
    )
  }

  // Find next upcoming race
  const nextRace: RaceSummaryOut | null =
    calendar?.races.find(r => r.id === calendar.next_race_id) ||
    calendar?.races.find(r => r.status === 'scheduled') ||
    null

  return (
    <PageLayout
      title="Race Centre"
      description="Official Grand Prix calendar, weekend session times, results, and championship standings."
      action={
        <div className="flex items-center gap-2">
          <Badge variant="official">Jolpica-F1 Live Verified</Badge>
        </div>
      }
    >
      {/* Control Bar: Seasons, Tabs, Timezones, Refresh */}
      <div className="space-y-4 mb-8">
        <div className="flex flex-wrap items-center justify-between gap-4 p-3 rounded-xl card">
          {/* Season Selector */}
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-[var(--color-text-secondary)] uppercase tracking-wider">
              Season:
            </span>
            {calendar?.available_seasons && calendar.available_seasons.length > 0 ? (
              <select
                value={selectedSeason || calendar?.season || 2026}
                onChange={e => {
                  setSelectedSeason(Number(e.target.value))
                  setLoading(true)
                }}
                className="bg-[var(--color-surface-raised)] border border-[var(--color-border)] text-[var(--color-text-primary)] text-xs rounded-lg px-2.5 py-1.5 font-bold cursor-pointer outline-none focus:border-[var(--color-accent)]"
              >
                {calendar.available_seasons.map(yr => (
                  <option key={yr} value={yr}>
                    {yr} Season
                  </option>
                ))}
              </select>
            ) : (
              <span className="text-xs font-bold text-[var(--color-text-primary)] px-2 py-1 bg-[var(--color-surface-raised)] rounded">
                2026
              </span>
            )}
          </div>

          {/* Timezone Selector */}
          <div className="flex items-center gap-2">
            <Globe size={14} className="text-[var(--color-text-secondary)]" />
            <span className="text-xs font-semibold text-[var(--color-text-secondary)] uppercase tracking-wider">
              Timezone:
            </span>
            <select
              value={timezone}
              onChange={e => setTimezone(e.target.value)}
              className="bg-[var(--color-surface-raised)] border border-[var(--color-border)] text-[var(--color-text-primary)] text-xs rounded-lg px-2.5 py-1.5 cursor-pointer outline-none focus:border-[var(--color-accent)]"
              aria-label="Select display timezone"
            >
              {POPULAR_TIMEZONES.map(tz => (
                <option key={tz.value} value={tz.value}>
                  {tz.label}
                </option>
              ))}
            </select>
          </div>

          {/* Manual Refresh Button */}
          <div className="flex items-center gap-2">
            <button
              onClick={handleManualRefresh}
              disabled={isRefreshing}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer transition-all disabled:opacity-50"
              style={{
                background: isRefreshing
                  ? 'var(--color-surface-raised)'
                  : 'rgba(225, 6, 0, 0.12)',
                color: 'var(--color-accent)',
                border: '1px solid rgba(225, 6, 0, 0.25)',
              }}
              title="Refresh calendar & standings from Jolpica-F1"
            >
              <RefreshCw size={13} className={isRefreshing ? 'animate-spin' : ''} />
              <span>{isRefreshing ? 'Refreshing…' : 'Refresh Data'}</span>
            </button>
          </div>
        </div>

        {/* Refresh progress notification */}
        {refreshMessage && (
          <div className="px-4 py-2 rounded-lg text-xs flex items-center justify-between card border-[var(--color-accent)] animate-fade-in">
            <span className="text-[var(--color-text-primary)]">{refreshMessage}</span>
            <span className="text-[var(--color-text-secondary)] font-mono text-[11px]">
              Jolpica Rate-Budgeted
            </span>
          </div>
        )}

        {/* Segmented View Tabs */}
        <div className="flex items-center border-b border-[var(--color-border)] gap-2">
          {[
            { id: 'calendar', label: 'Calendar & Schedule', icon: Calendar },
            { id: 'drivers', label: 'Driver Standings', icon: Trophy },
            { id: 'constructors', label: 'Constructor Standings', icon: Users },
          ].map(({ id, label, icon: Icon }) => {
            const active = activeTab === id
            return (
              <button
                key={id}
                onClick={() => setActiveTab(id as ActiveTab)}
                className="flex items-center gap-2 py-3 px-4 text-xs sm:text-sm font-semibold transition-colors border-b-2 cursor-pointer"
                style={{
                  borderColor: active ? 'var(--color-accent)' : 'transparent',
                  color: active ? 'var(--color-text-primary)' : 'var(--color-text-secondary)',
                  marginBottom: '-1px',
                }}
              >
                <Icon size={16} style={{ color: active ? 'var(--color-accent)' : 'inherit' }} />
                <span>{label}</span>
              </button>
            )
          })}
        </div>
      </div>

      {/* Main Content Area */}
      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-32 w-full rounded-xl" />
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <Skeleton className="h-44 rounded-xl" />
            <Skeleton className="h-44 rounded-xl" />
            <Skeleton className="h-44 rounded-xl" />
          </div>
        </div>
      ) : error ? (
        <ErrorState
          title="Could not load race data"
          message={error}
          onRetry={() => loadAllData(selectedSeason)}
        />
      ) : (
        <>
          {/* TAB 1: CALENDAR VIEW */}
          {activeTab === 'calendar' && (
            <div className="space-y-8 animate-fade-in">
              {trends && trends.driver_points_by_round.length > 0 && (
                <TrendCharts trends={trends} variant="race" />
              )}
              {/* Next Race Spotlight Card */}
              {nextRace && (
                <div
                  className="card p-6 relative overflow-hidden"
                  style={{
                    borderLeft: '4px solid var(--color-accent)',
                    background:
                      'linear-gradient(135deg, var(--color-surface) 0%, rgba(225, 6, 0, 0.04) 100%)',
                  }}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                    <span
                      className="px-2.5 py-0.5 rounded text-[11px] font-mono font-bold uppercase tracking-wider"
                      style={{
                        background: 'rgba(225, 6, 0, 0.15)',
                        color: 'var(--color-accent)',
                      }}
                    >
                      Next Grand Prix · Round {nextRace.round_number}
                    </span>
                    <span className="text-xs font-mono text-[var(--color-text-secondary)]">
                      {formatDateTime(nextRace.sessions[0]?.starts_at || nextRace.race_date)}
                    </span>
                  </div>

                  <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                    <div>
                      <h2
                        className="text-2xl sm:text-3xl font-extrabold tracking-tight mb-1"
                        style={{ color: 'var(--color-text-primary)' }}
                      >
                        {nextRace.name}
                      </h2>
                      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[var(--color-text-secondary)]">
                        {nextRace.circuit && (
                          <span className="flex items-center gap-1">
                            <MapPin size={13} style={{ color: 'var(--color-accent)' }} />
                            {nextRace.circuit.name} ({nextRace.circuit.locality},{' '}
                            {nextRace.circuit.country})
                          </span>
                        )}
                        <span>Race Date: {nextRace.race_date}</span>
                      </div>
                    </div>

                    <button
                      onClick={() => navigate(`/races/${nextRace.id}`)}
                      className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-bold text-white transition-all cursor-pointer self-start md:self-auto hover:opacity-90"
                      style={{ background: 'var(--color-accent)' }}
                    >
                      <span>View Weekend Schedule</span>
                      <ChevronRight size={14} />
                    </button>
                  </div>

                  {/* Quick session timeline preview */}
                  {nextRace.sessions.length > 0 && (
                    <div className="mt-4 pt-4 border-t border-[var(--color-border)] grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-2">
                      {nextRace.sessions.map(s => {
                        const rel = getRelativeTime(s.starts_at)
                        return (
                          <div
                            key={s.id}
                            className="p-2 rounded bg-[var(--color-surface-raised)] border border-[var(--color-border)] text-xs"
                          >
                            <span className="text-[10px] uppercase font-mono block text-[var(--color-text-secondary)]">
                              {s.session_type.toUpperCase()}
                            </span>
                            <span className="font-semibold block truncate text-[var(--color-text-primary)]">
                              {formatDateTime(s.starts_at)}
                            </span>
                            <span
                              className="text-[10px] font-mono"
                              style={{
                                color: rel.isLive
                                  ? 'var(--color-accent)'
                                  : rel.isPast
                                  ? 'var(--color-success)'
                                  : 'var(--color-text-secondary)',
                              }}
                            >
                              {rel.text}
                            </span>
                          </div>
                        )
                      })}
                    </div>
                  )}
                </div>
              )}

              {/* Races Grid / List */}
              {(!calendar?.races || calendar.races.length === 0) ? (
                <EmptyState
                  icon={<Compass size={36} />}
                  title="No race data found"
                  description="The database currently contains no calendar records for this season. You can trigger an initial sync to ingest 2026 data."
                  action={
                    <button
                      onClick={handleManualRefresh}
                      className="flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold cursor-pointer"
                      style={{
                        background: 'var(--color-accent)',
                        color: 'white',
                      }}
                    >
                      <RefreshCw size={14} />
                      <span>Sync Calendar from Jolpica</span>
                    </button>
                  }
                />
              ) : (
                <div className="space-y-4">
                  <div className="flex items-center justify-between text-xs text-[var(--color-text-secondary)]">
                    <span>
                      {calendar.races.length} Grand Prix Events · Chronological Order
                    </span>
                    <span>All times formatted for {effectiveTimezone}</span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                    {calendar.races.map(race => {
                      const isNext = race.id === calendar.next_race_id
                      const hasResults = race.has_results

                      return (
                        <div
                          key={race.id}
                          onClick={() => navigate(`/races/${race.id}`)}
                          className="card p-5 flex flex-col justify-between gap-4 cursor-pointer hover:border-[var(--color-border-hover)] transition-all group"
                          style={{
                            borderTop: isNext
                              ? '3px solid var(--color-accent)'
                              : hasResults
                              ? '3px solid var(--color-success)'
                              : undefined,
                          }}
                        >
                          <div>
                            {/* Round & Status */}
                            <div className="flex items-center justify-between gap-2 mb-2">
                              <span className="text-xs font-mono font-bold text-[var(--color-text-secondary)]">
                                Round {race.round_number}
                              </span>
                              <Badge
                                variant={
                                  race.status === 'completed'
                                    ? 'official'
                                    : race.status === 'in_progress'
                                    ? 'rumour'
                                    : 'technical'
                                }
                              >
                                {race.status.toUpperCase()}
                              </Badge>
                            </div>

                            {/* Name */}
                            <h3 className="font-bold text-base text-[var(--color-text-primary)] group-hover:text-[var(--color-accent)] transition-colors">
                              {race.name}
                            </h3>

                            {/* Circuit & Location */}
                            <div className="flex items-center gap-1.5 text-xs text-[var(--color-text-secondary)] mt-1">
                              <MapPin size={13} className="shrink-0" />
                              <span className="truncate">
                                {race.circuit
                                  ? `${race.circuit.name}, ${race.circuit.country}`
                                  : 'Circuit TBD'}
                              </span>
                            </div>

                            {/* Date */}
                            <div className="flex items-center gap-1.5 text-xs text-[var(--color-text-secondary)] mt-1">
                              <Calendar size={13} className="shrink-0" />
                              <span>Race Date: {race.race_date}</span>
                            </div>
                          </div>

                          {/* Footer: sessions & results indicator */}
                          <div className="pt-3 border-t border-[var(--color-border)] flex items-center justify-between text-xs">
                            <span className="text-[var(--color-text-secondary)] font-mono text-[11px]">
                              {race.sessions.length > 0
                                ? `${race.sessions.length} Sessions scheduled`
                                : 'Times provisional'}
                            </span>

                            <div className="flex items-center gap-1 text-[var(--color-accent)] font-semibold text-xs group-hover:translate-x-0.5 transition-transform">
                              <span>{hasResults ? 'Results' : 'Details'}</span>
                              <ChevronRight size={13} />
                            </div>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TAB 2: DRIVER STANDINGS */}
          {activeTab === 'drivers' && (
            <div className="space-y-6 animate-fade-in">
              <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-[var(--color-text-secondary)]">
                <div>
                  <h3 className="font-bold text-sm text-[var(--color-text-primary)]">
                    Drivers' World Championship
                  </h3>
                  <span>
                    {driverStandings?.round_name
                      ? `After ${driverStandings.round_name} (Round ${driverStandings.round_number})`
                      : 'Season standings'}
                  </span>
                </div>
                {driverStandings?.last_updated_at && (
                  <span>
                    Updated:{' '}
                    {new Date(driverStandings.last_updated_at).toLocaleDateString()}
                  </span>
                )}
              </div>

              {!driverStandings || driverStandings.items.length === 0 ? (
                <EmptyState
                  icon={<Trophy size={36} />}
                  title="No driver standings recorded"
                  description="Standings will appear once Jolpica publishes points data for this season."
                />
              ) : (
                <div className="card overflow-hidden">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs sm:text-sm">
                      <thead>
                        <tr
                          className="border-b border-[var(--color-border)] text-xs uppercase tracking-wider font-mono text-[var(--color-text-secondary)]"
                          style={{ background: 'var(--color-surface-raised)' }}
                        >
                          <th className="py-3 px-4 w-12 text-center">Pos</th>
                          <th className="py-3 px-4">Driver</th>
                          <th className="py-3 px-4">Constructor</th>
                          <th className="py-3 px-4 text-center">Wins</th>
                          <th className="py-3 px-4 text-right">Points</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--color-border)]">
                        {driverStandings.items.map(item => {
                          const maxPts = Number(driverStandings.items[0]?.points || 1)
                          const pct = Math.max(
                            4,
                            Math.round((Number(item.points) / maxPts) * 100)
                          )

                          return (
                            <tr
                              key={item.id}
                              className="hover:bg-[var(--color-surface-raised)] transition-colors"
                            >
                              <td className="py-3 px-4 text-center font-mono font-bold">
                                <span
                                  className={`inline-flex items-center justify-center w-6 h-6 rounded-full text-xs ${
                                    item.position === 1
                                      ? 'bg-[var(--color-accent)] text-white'
                                      : item.position <= 3
                                      ? 'bg-[var(--color-surface-raised)] text-[var(--color-text-primary)] font-bold border border-[var(--color-border)]'
                                      : 'text-[var(--color-text-secondary)]'
                                  }`}
                                >
                                  {item.position}
                                </span>
                              </td>
                              <td className="py-3 px-4 font-semibold text-[var(--color-text-primary)]">
                                <div className="flex items-center gap-2">
                                  {item.driver.code && (
                                    <span className="px-1.5 py-0.5 rounded font-mono text-xs font-bold bg-[var(--color-surface-raised)] border border-[var(--color-border)]">
                                      {item.driver.code}
                                    </span>
                                  )}
                                  <span>{item.driver.full_name}</span>
                                  {item.driver.nationality && (
                                    <span className="text-[11px] text-[var(--color-text-secondary)] font-normal">
                                      ({item.driver.nationality})
                                    </span>
                                  )}
                                </div>
                              </td>
                              <td className="py-3 px-4 text-[var(--color-text-secondary)]">
                                {item.constructor?.name || '—'}
                              </td>
                              <td className="py-3 px-4 text-center font-mono text-xs text-[var(--color-text-secondary)]">
                                {item.wins}
                              </td>
                              <td className="py-3 px-4 text-right">
                                <div className="flex flex-col items-end gap-1">
                                  <span className="font-mono font-bold text-[var(--color-text-primary)]">
                                    {Number(item.points)} pts
                                  </span>
                                  <div
                                    className="w-20 bg-[var(--color-surface-raised)] h-1.5 rounded-full overflow-hidden"
                                    title={`${pct}% of leader`}
                                  >
                                    <div
                                      className="bg-[var(--color-accent)] h-full rounded-full"
                                      style={{ width: `${pct}%` }}
                                    />
                                  </div>
                                </div>
                              </td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  </div>
                  <div className="p-3 bg-[var(--color-surface-raised)] border-t border-[var(--color-border)] text-xs text-[var(--color-text-secondary)] flex items-center justify-between">
                    <span>
                      Data via {driverStandings.source_attribution || 'Jolpica-F1 (CC BY-NC-SA 4.0)'}
                    </span>
                    <span>Deterministic official points</span>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TAB 3: CONSTRUCTOR STANDINGS */}
          {activeTab === 'constructors' && (
            <div className="space-y-6 animate-fade-in">
              <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-[var(--color-text-secondary)]">
                <div>
                  <h3 className="font-bold text-sm text-[var(--color-text-primary)]">
                    Constructors' World Championship
                  </h3>
                  <span>
                    {constructorStandings?.round_name
                      ? `After ${constructorStandings.round_name} (Round ${constructorStandings.round_number})`
                      : 'Season standings'}
                  </span>
                </div>
                {constructorStandings?.last_updated_at && (
                  <span>
                    Updated:{' '}
                    {new Date(constructorStandings.last_updated_at).toLocaleDateString()}
                  </span>
                )}
              </div>

              {!constructorStandings || constructorStandings.items.length === 0 ? (
                <EmptyState
                  icon={<Users size={36} />}
                  title="No constructor standings recorded"
                  description="Constructors championship points will appear once published by Jolpica-F1."
                />
              ) : (
                <div className="card overflow-hidden">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs sm:text-sm">
                      <thead>
                        <tr
                          className="border-b border-[var(--color-border)] text-xs uppercase tracking-wider font-mono text-[var(--color-text-secondary)]"
                          style={{ background: 'var(--color-surface-raised)' }}
                        >
                          <th className="py-3 px-4 w-12 text-center">Pos</th>
                          <th className="py-3 px-4">Constructor</th>
                          <th className="py-3 px-4">Nationality</th>
                          <th className="py-3 px-4 text-center">Wins</th>
                          <th className="py-3 px-4 text-right">Points</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--color-border)]">
                        {constructorStandings.items.map(item => {
                          const maxPts = Number(
                            constructorStandings.items[0]?.points || 1
                          )
                          const pct = Math.max(
                            4,
                            Math.round((Number(item.points) / maxPts) * 100)
                          )

                          return (
                            <tr
                              key={item.id}
                              className="hover:bg-[var(--color-surface-raised)] transition-colors"
                            >
                              <td className="py-3 px-4 text-center font-mono font-bold">
                                <span
                                  className={`inline-flex items-center justify-center w-6 h-6 rounded-full text-xs ${
                                    item.position === 1
                                      ? 'bg-[var(--color-accent)] text-white'
                                      : item.position <= 3
                                      ? 'bg-[var(--color-surface-raised)] text-[var(--color-text-primary)] font-bold border border-[var(--color-border)]'
                                      : 'text-[var(--color-text-secondary)]'
                                  }`}
                                >
                                  {item.position}
                                </span>
                              </td>
                              <td className="py-3 px-4 font-bold text-[var(--color-text-primary)]">
                                {item.constructor.name}
                              </td>
                              <td className="py-3 px-4 text-[var(--color-text-secondary)]">
                                {item.constructor.nationality || '—'}
                              </td>
                              <td className="py-3 px-4 text-center font-mono text-xs text-[var(--color-text-secondary)]">
                                {item.wins}
                              </td>
                              <td className="py-3 px-4 text-right">
                                <div className="flex flex-col items-end gap-1">
                                  <span className="font-mono font-bold text-[var(--color-text-primary)]">
                                    {Number(item.points)} pts
                                  </span>
                                  <div
                                    className="w-20 bg-[var(--color-surface-raised)] h-1.5 rounded-full overflow-hidden"
                                    title={`${pct}% of leader`}
                                  >
                                    <div
                                      className="bg-[var(--color-accent)] h-full rounded-full"
                                      style={{ width: `${pct}%` }}
                                    />
                                  </div>
                                </div>
                              </td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  </div>
                  <div className="p-3 bg-[var(--color-surface-raised)] border-t border-[var(--color-border)] text-xs text-[var(--color-text-secondary)] flex items-center justify-between">
                    <span>
                      Data via{' '}
                      {constructorStandings.source_attribution ||
                        'Jolpica-F1 (CC BY-NC-SA 4.0)'}
                    </span>
                    <span>Deterministic official points</span>
                  </div>
                </div>
              )}
            </div>
          )}
        </>
      )}

      {/* Attribution & Honest Limitation Notice */}
      <footer className="mt-12 p-4 rounded-xl bg-[var(--color-surface)] border border-[var(--color-border)] text-xs text-[var(--color-text-secondary)] space-y-1">
        <div className="flex items-center gap-1.5 font-semibold text-[var(--color-text-primary)]">
          <ShieldAlert size={14} style={{ color: 'var(--color-accent)' }} />
          <span>Race Centre Provenance & Attribution</span>
        </div>
        <p>
          Structured calendar, race schedule, and standings data are provided by{' '}
          <a
            href="https://api.jolpi.ca/ergast/f1"
            target="_blank"
            rel="noreferrer"
            className="underline hover:text-[var(--color-text-primary)]"
          >
            Jolpica-F1
          </a>{' '}
          under Creative Commons Attribution-NonCommercial-ShareAlike 4.0 (CC BY-NC-SA 4.0).
          Championship points and positions are deterministic facts from official records, never
          generated by AI.
        </p>
      </footer>
    </PageLayout>
  )
}
