import { useEffect, useState } from 'react'
import {
  ArrowLeft,
  Calendar,
  CheckCircle2,
  Clock,
  ExternalLink,
  Flag,
  Globe,
  MapPin,
  Trophy,
} from 'lucide-react'
import { api, type RaceDetailOut } from '../lib/api'
import { useTimezone } from '../lib/timezone'
import { Badge, ErrorState, Skeleton } from './ui'

interface RaceDetailViewProps {
  raceId: string
  onBack?: () => void
}

export function RaceDetailView({ raceId, onBack }: RaceDetailViewProps) {
  const { formatDateTime, formatSessionName, getRelativeTime, effectiveTimezone } = useTimezone()
  const [race, setRace] = useState<RaceDetailOut | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true

    api.getRace(raceId)
      .then(res => {
        if (active) {
          setRace(res)
          setLoading(false)
        }
      })
      .catch((err: Error) => {
        if (active) {
          setError(err.message || 'Failed to load Grand Prix details')
          setLoading(false)
        }
      })

    return () => {
      active = false
    }
  }, [raceId])

  if (loading) {
    return (
      <div className="space-y-6">
        {onBack && (
          <button
            onClick={onBack}
            className="inline-flex items-center gap-2 text-sm text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] cursor-pointer"
          >
            <ArrowLeft size={16} /> Back to calendar
          </button>
        )}
        <div className="card p-6 space-y-4">
          <Skeleton className="h-6 w-1/4" />
          <Skeleton className="h-8 w-2/3" />
          <Skeleton className="h-4 w-1/3" />
        </div>
        <div className="card p-6 space-y-3">
          <Skeleton className="h-5 w-1/4" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </div>
      </div>
    )
  }

  if (error || !race) {
    return (
      <div className="space-y-4">
        {onBack && (
          <button
            onClick={onBack}
            className="inline-flex items-center gap-2 text-sm text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] cursor-pointer"
          >
            <ArrowLeft size={16} /> Back to calendar
          </button>
        )}
        <ErrorState
          title="Could not load Grand Prix"
          message={error || 'Race record was not found.'}
          onRetry={() => {
            setLoading(true)
            api.getRace(raceId).then(setRace).catch(() => setError('Failed again.')).finally(() => setLoading(false))
          }}
        />
      </div>
    )
  }

  return (
    <div className="space-y-8 animate-fade-in">
      {/* Back button */}
      {onBack && (
        <button
          onClick={onBack}
          className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm font-medium text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-surface-raised)] transition-colors cursor-pointer"
        >
          <ArrowLeft size={16} /> Back to Calendar
        </button>
      )}

      {/* Header Banner */}
      <div
        className="card p-6 sm:p-8 relative overflow-hidden"
        style={{
          borderLeft: '4px solid var(--color-accent)',
        }}
      >
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div className="flex items-center gap-2">
            <span
              className="px-2.5 py-0.5 rounded text-xs font-mono font-bold uppercase tracking-wider"
              style={{
                background: 'rgba(225, 6, 0, 0.12)',
                color: 'var(--color-accent)',
                border: '1px solid rgba(225, 6, 0, 0.25)',
              }}
            >
              Round {race.round_number} · Season {race.season}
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

          {race.official_url && (
            <a
              href={race.official_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 text-xs text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] transition-colors"
            >
              <span>Official Event Page</span>
              <ExternalLink size={12} />
            </a>
          )}
        </div>

        <h1
          className="text-2xl sm:text-4xl font-extrabold tracking-tight mb-3"
          style={{ color: 'var(--color-text-primary)' }}
        >
          {race.name}
        </h1>

        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs sm:text-sm text-[var(--color-text-secondary)]">
          {race.circuit && (
            <div className="flex items-center gap-1.5">
              <MapPin size={15} style={{ color: 'var(--color-accent)' }} />
              <span className="font-medium text-[var(--color-text-primary)]">
                {race.circuit.name}
              </span>
              {race.circuit.locality && (
                <span>
                  · {race.circuit.locality}, {race.circuit.country}
                </span>
              )}
            </div>
          )}

          <div className="flex items-center gap-1.5">
            <Calendar size={15} />
            <span>Race Date: {race.race_date}</span>
          </div>

          <div className="flex items-center gap-1.5 font-mono text-xs">
            <Globe size={14} />
            <span>Times in {effectiveTimezone}</span>
          </div>
        </div>

        {/* Provenance note */}
        <div className="mt-4 pt-3 border-t border-[var(--color-border)] flex flex-wrap items-center justify-between text-xs text-[var(--color-text-secondary)]">
          <span>
            Data Source:{' '}
            <strong className="text-[var(--color-text-primary)]">
              {race.source_name || 'Jolpica-F1 (CC BY-NC-SA 4.0)'}
            </strong>
          </span>
          {race.fetched_at && (
            <span>Last fetched: {new Date(race.fetched_at).toUTCString()}</span>
          )}
        </div>
      </div>

      {/* Weekend Schedule */}
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h2
            className="text-lg font-bold tracking-tight flex items-center gap-2"
            style={{ color: 'var(--color-text-primary)' }}
          >
            <Clock size={18} style={{ color: 'var(--color-accent)' }} />
            Weekend Session Schedule
          </h2>
          <span className="text-xs text-[var(--color-text-secondary)]">
            Zone: {effectiveTimezone}
          </span>
        </div>

        {race.sessions.length === 0 ? (
          <div className="card p-6 text-center text-sm text-[var(--color-text-secondary)]">
            <p className="font-semibold text-[var(--color-text-primary)]">
              Schedule times not yet published
            </p>
            <p className="text-xs mt-1">
              Official weekend session hours are pending publication from the FIA/Formula 1.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {race.sessions.map(session => {
              const rel = getRelativeTime(session.starts_at)
              return (
                <div
                  key={session.id}
                  className="card p-4 flex flex-col justify-between gap-3 hover:border-[var(--color-border-hover)] transition-all"
                  style={{
                    borderLeft:
                      session.session_type === 'race'
                        ? '3px solid var(--color-accent)'
                        : '1px solid var(--color-border)',
                  }}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="text-xs font-mono uppercase text-[var(--color-text-secondary)] block">
                        {session.session_type.toUpperCase()}
                      </span>
                      <p className="font-bold text-sm text-[var(--color-text-primary)]">
                        {formatSessionName(session.session_type)}
                      </p>
                    </div>
                    <span
                      className="text-[11px] font-mono px-2 py-0.5 rounded font-medium"
                      style={{
                        background: rel.isLive
                          ? 'rgba(225, 6, 0, 0.15)'
                          : rel.isPast
                          ? 'rgba(75, 174, 120, 0.12)'
                          : 'var(--color-surface-raised)',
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

                  <div className="text-xs pt-2 border-t border-[var(--color-border)] flex items-center justify-between">
                    <span className="text-[var(--color-text-secondary)]">Start Time</span>
                    <span className="font-mono font-semibold text-[var(--color-text-primary)]">
                      {formatDateTime(session.starts_at)}
                    </span>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </section>

      {/* Race Classification Results */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2
            className="text-lg font-bold tracking-tight flex items-center gap-2"
            style={{ color: 'var(--color-text-primary)' }}
          >
            <Trophy size={18} style={{ color: 'var(--color-accent)' }} />
            Race Classification
          </h2>
          {race.has_results && (
            <div className="flex items-center gap-1.5 text-xs text-[var(--color-success)]">
              <CheckCircle2 size={14} />
              <span>Confirmed Official Result</span>
            </div>
          )}
        </div>

        {!race.has_results || race.results.length === 0 ? (
          <div className="card p-8 text-center space-y-2">
            <Flag size={28} className="mx-auto text-[var(--color-text-secondary)] opacity-60" />
            <p className="font-semibold text-sm text-[var(--color-text-primary)]">
              Classification not yet available
            </p>
            <p className="text-xs text-[var(--color-text-secondary)] max-w-md mx-auto">
              This event is either upcoming or results have not yet been published by Jolpica-F1.
              Telemetry and unverified live intervals are not displayed to prevent inaccurate data.
            </p>
          </div>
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
                    <th className="py-3 px-4 text-center">Grid</th>
                    <th className="py-3 px-4 text-center">Laps</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-4 text-right">Points</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--color-border)]">
                  {race.results.map(res => {
                    const isPodium = res.position && res.position <= 3
                    const gridDiff =
                      res.position && res.grid_position
                        ? res.grid_position - res.position
                        : null

                    return (
                      <tr
                        key={res.id}
                        className="hover:bg-[var(--color-surface-raised)] transition-colors"
                        style={{
                          background:
                            res.position === 1
                              ? 'rgba(225, 6, 0, 0.05)'
                              : undefined,
                        }}
                      >
                        {/* Position */}
                        <td className="py-3 px-4 text-center font-mono font-bold">
                          {res.position ? (
                            <span
                              className={`inline-flex items-center justify-center w-6 h-6 rounded-full text-xs ${
                                res.position === 1
                                  ? 'bg-[var(--color-accent)] text-white'
                                  : isPodium
                                  ? 'bg-[var(--color-surface-raised)] text-[var(--color-text-primary)] font-bold border border-[var(--color-border)]'
                                  : 'text-[var(--color-text-secondary)]'
                              }`}
                            >
                              {res.position}
                            </span>
                          ) : (
                            <span className="text-[var(--color-text-secondary)]">NC</span>
                          )}
                        </td>

                        {/* Driver */}
                        <td className="py-3 px-4 font-medium">
                          <div className="flex items-center gap-2">
                            {res.driver.code && (
                              <span
                                className="px-1.5 py-0.5 rounded font-mono text-xs font-bold"
                                style={{
                                  background: 'var(--color-surface-raised)',
                                  border: '1px solid var(--color-border)',
                                  color: 'var(--color-text-primary)',
                                }}
                              >
                                {res.driver.code}
                              </span>
                            )}
                            <span className="text-[var(--color-text-primary)] font-semibold">
                              {res.driver.full_name}
                            </span>
                            {res.driver.nationality && (
                              <span className="text-[11px] text-[var(--color-text-secondary)]">
                                ({res.driver.nationality})
                              </span>
                            )}
                          </div>
                        </td>

                        {/* Constructor */}
                        <td className="py-3 px-4 text-[var(--color-text-secondary)]">
                          {res.constructor.name}
                        </td>

                        {/* Grid & +/- Position */}
                        <td className="py-3 px-4 text-center font-mono text-xs">
                          <span>{res.grid_position ?? '—'}</span>
                          {gridDiff !== null && gridDiff !== 0 && (
                            <span
                              className={`ml-1.5 text-[11px] font-bold ${
                                gridDiff > 0
                                  ? 'text-[var(--color-success)]'
                                  : 'text-[var(--color-error)]'
                              }`}
                            >
                              {gridDiff > 0 ? `+${gridDiff}` : gridDiff}
                            </span>
                          )}
                        </td>

                        {/* Laps */}
                        <td className="py-3 px-4 text-center font-mono text-xs text-[var(--color-text-secondary)]">
                          {res.laps ?? '—'}
                        </td>

                        {/* Status */}
                        <td className="py-3 px-4 text-xs">
                          <span
                            className={
                              res.status === 'Finished'
                                ? 'text-[var(--color-success)]'
                                : 'text-[var(--color-warning)]'
                            }
                          >
                            {res.status || 'Classified'}
                          </span>
                        </td>

                        {/* Points */}
                        <td className="py-3 px-4 text-right font-mono font-bold text-[var(--color-text-primary)]">
                          {Number(res.points) > 0 ? (
                            <span className="text-[var(--color-accent)] font-semibold">
                              +{Number(res.points)}
                            </span>
                          ) : (
                            <span className="text-[var(--color-text-secondary)]">0</span>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>

            <div className="p-3 bg-[var(--color-surface-raised)] border-t border-[var(--color-border)] text-xs text-[var(--color-text-secondary)] flex items-center justify-between">
              <span>Verified Classification · Times and gap intervals are omitted where not provided upstream.</span>
              <span>{race.results.length} Drivers Classified</span>
            </div>
          </div>
        )}
      </section>
    </div>
  )
}
