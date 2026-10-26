import type { TrendsResponse } from '../lib/api'

function LineChart({
  title,
  caption,
  series,
}: {
  title: string
  caption: string
  series: { name: string; points: { round_number: number; cumulative: number }[] }[]
}) {
  const shown = series.slice(0, 5)
  const rounds = shown[0]?.points.map(point => point.round_number) ?? []
  const max = Math.max(1, ...shown.flatMap(item => item.points.map(point => point.cumulative)))
  const width = 640
  const height = 180
  const pad = 16
  const x = (index: number) => pad + (rounds.length < 2 ? 0 : (index / (rounds.length - 1)) * (width - pad * 2))
  const y = (value: number) => height - pad - (value / max) * (height - pad * 2)
  return (
    <figure className="min-w-0">
      <figcaption className="mb-2">
        <p className="text-sm font-bold" style={{ color: 'var(--color-text-primary)' }}>{title}</p>
        <p className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>{caption}</p>
      </figcaption>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={title} className="w-full h-auto">
        {shown.map((item, index) => (
          <polyline
            key={item.name}
            fill="none"
            stroke="var(--color-accent)"
            strokeOpacity={1 - index * 0.18}
            strokeWidth="2"
            points={item.points.map((point, pointIndex) => `${x(pointIndex)},${y(point.cumulative)}`).join(' ')}
          />
        ))}
      </svg>
      <ul className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs" style={{ color: 'var(--color-text-secondary)' }}>
        {shown.map(item => (
          <li key={item.name}>{item.name}</li>
        ))}
      </ul>
    </figure>
  )
}

function FinishChart({
  driver,
}: {
  driver: TrendsResponse['finish_trend'][number] | undefined
}) {
  if (!driver) return null
  const rounds = driver.rounds
  const width = 640
  const height = 180
  const pad = 16
  const x = (index: number) => pad + (rounds.length < 2 ? 0 : (index / (rounds.length - 1)) * (width - pad * 2))
  const y = (position: number) => pad + ((position - 1) / 19) * (height - pad * 2)
  const finished = rounds.filter(round => round.position != null)
  return (
    <figure className="min-w-0">
      <figcaption className="mb-2">
        <p className="text-sm font-bold" style={{ color: 'var(--color-text-primary)' }}>
          Finishing position, {driver.name}
        </p>
        <p className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
          Position 1 is at the top. This is not pace. Retirements and did-not-starts are marked and left off the line.
        </p>
      </figcaption>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Finishing position for ${driver.name}`} className="w-full h-auto">
        <polyline
          fill="none"
          stroke="var(--color-accent)"
          strokeWidth="2"
          points={finished.map(round => {
            const index = rounds.indexOf(round)
            return `${x(index)},${y(round.position ?? 1)}`
          }).join(' ')}
        />
        {rounds.map((round, index) => round.outcome === 'dnf' ? (
          <text key={round.round_number} x={x(index)} y={height - 4} fontSize="10" fill="var(--color-text-secondary)" textAnchor="middle">
            DNF
          </text>
        ) : null)}
      </svg>
    </figure>
  )
}

export function TrendCharts({
  trends,
  variant,
}: {
  trends: TrendsResponse
  variant: 'overview' | 'race'
}) {
  const leader = trends.finish_trend.find(item => item.key === trends.driver_points_by_round[0]?.key) ?? trends.finish_trend[0]
  return (
    <section className="mb-10" aria-label="Race result trends">
      <p className="text-xs mb-4" style={{ color: 'var(--color-text-secondary)' }}>
        {trends.season} season. {trends.note} Updated {trends.last_updated_at ?? 'unknown'}. {trends.attribution}
        {trends.gaps.length > 0 ? ` ${trends.gaps.length} rounds have no stored results.` : ''}
      </p>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        {variant === 'overview' ? (
          <>
            <figure className="min-w-0">
              <figcaption className="mb-2">
                <p className="text-sm font-bold" style={{ color: 'var(--color-text-primary)' }}>
                  Race points, last {trends.recent_points.last} completed rounds
                </p>
                <p className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
                  Sum of grand prix points in that window. Not the official championship.
                </p>
              </figcaption>
              <ul className="space-y-2">
                {trends.recent_points.drivers.slice(0, 5).map(driver => (
                  <li key={driver.key} className="grid grid-cols-[8rem_1fr_3rem] items-center gap-2 text-xs">
                    <span style={{ color: 'var(--color-text-primary)' }}>{driver.name}</span>
                    <span className="h-2 rounded-sm" style={{ background: 'var(--color-border)' }}>
                      <span
                        className="block h-2 rounded-sm"
                        style={{
                          width: `${Math.max(4, (driver.points / Math.max(1, ...trends.recent_points.drivers.map(item => item.points))) * 100)}%`,
                          background: 'var(--color-accent)',
                        }}
                      />
                    </span>
                    <span className="text-right font-mono" style={{ color: 'var(--color-text-secondary)' }}>{driver.points}</span>
                  </li>
                ))}
              </ul>
            </figure>
            <FinishChart driver={leader} />
          </>
        ) : (
          <>
            <LineChart
              title="Driver race points by round"
              caption="Cumulative grand prix points. Sprint points are not included."
              series={trends.driver_points_by_round}
            />
            <LineChart
              title="Constructor race points by round"
              caption="Sum of both cars' grand prix points. Temporal context only, not a cause of pace."
              series={trends.constructor_points_by_round}
            />
          </>
        )}
      </div>
    </section>
  )
}
