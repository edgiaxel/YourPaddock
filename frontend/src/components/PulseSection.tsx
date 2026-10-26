import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError, type PulseOut } from '../lib/api'
import { useTimezone } from '../lib/timezone'
import { readWatchlist } from '../lib/watchlist'

const STATE_LINE: Record<string, string> = {
  fresh: 'Written from the latest stored articles.',
  stale: 'The articles have changed since this briefing was written.',
  generating: 'A new briefing is being written. This is the last saved one.',
  failed: 'The last attempt to write a briefing did not succeed.',
  unavailable: 'A briefing has not been generated yet.',
  disabled: 'No model is configured, so a briefing has not been generated.',
}

export function PulseSection({
  pulse,
  loading,
  refreshStatus,
  sourceFailures,
  onChange,
}: {
  pulse: PulseOut | null
  loading: boolean
  refreshStatus: string | null
  sourceFailures: string[]
  onChange: () => void
}) {
  const { formatDateTime } = useTimezone()
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState<string | null>(null)
  const state = loading ? 'loading' : (pulse?.state ?? 'unavailable')
  const hasBody = Boolean(pulse?.headline && pulse.developments.length > 0)
  const partial = refreshStatus === 'partial_success' || sourceFailures.length > 0

  async function regenerate() {
    setBusy(true)
    setNote(null)
    try {
      await api.regeneratePulse(readWatchlist())
      setNote('Writing a briefing from the stored articles.')
      onChange()
    } catch (caught) {
      setNote(caught instanceof ApiError ? caught.message : 'Could not start a briefing.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="mb-10" aria-labelledby="paddock-pulse-heading">
      <div className="flex flex-wrap items-end justify-between gap-3 mb-3">
        <div>
          <h2 id="paddock-pulse-heading" className="text-lg font-bold" style={{ color: 'var(--color-text-primary)' }}>
            Paddock Pulse
          </h2>
          <p className="text-xs mt-1" style={{ color: 'var(--color-text-secondary)' }}>
            {loading
              ? 'Loading the saved briefing.'
              : (STATE_LINE[state] ?? STATE_LINE.unavailable)}
            {pulse && !pulse.model_enabled && hasBody ? ' The model is off, so this copy will not refresh.' : ''}
          </p>
        </div>
        {pulse?.model_enabled && (
          <button
            type="button"
            onClick={() => void regenerate()}
            disabled={busy || state === 'generating' || loading}
            className="text-xs font-semibold px-3 py-2 rounded-lg"
            style={{ color: 'var(--color-text-primary)', border: '1px solid var(--color-border)' }}
          >
            {state === 'generating' || busy ? 'Writing' : 'Write briefing'}
          </button>
        )}
      </div>
      {partial && !loading && (
        <p className="text-xs mb-3" role="status" style={{ color: 'var(--color-text-secondary)' }}>
          The last refresh did not finish cleanly
          {sourceFailures.length > 0 ? `: ${sourceFailures.join(', ')}` : '.'}
        </p>
      )}

      {note && (
        <p className="text-xs mb-3" role="status" style={{ color: 'var(--color-text-secondary)' }}>
          {note}
        </p>
      )}
      {pulse?.error && state === 'failed' && (
        <p className="text-xs mb-3" role="alert" style={{ color: 'var(--color-error)' }}>
          {pulse.error}
        </p>
      )}

      {hasBody && pulse ? (
        <div className="card p-5 sm:p-6">
          <h3 className="text-xl font-extrabold tracking-tight mb-1" style={{ color: 'var(--color-text-primary)' }}>
            {pulse.headline}
          </h3>
          <p className="text-xs mb-5" style={{ color: 'var(--color-text-secondary)' }}>
            {pulse.generated_at ? formatDateTime(pulse.generated_at) : 'Not dated'}
            {pulse.model_name ? ` · ${pulse.model_provider ?? 'model'} · ${pulse.model_name}` : ''}
          </p>
          <ol className="space-y-5">
            {pulse.developments.map(item => (
              <li key={`${item.story_id}-${item.title}`}>
                <h4 className="font-bold text-sm" style={{ color: 'var(--color-text-primary)' }}>
                  <Link to={`/stories/${item.story_id}`} className="no-underline" style={{ color: 'inherit' }}>
                    {item.title}
                  </Link>
                </h4>
                <p className="text-sm mt-1" style={{ color: 'var(--color-text-primary)' }}>
                  <span className="font-semibold">
                    {item.status === 'inference' ? 'Inference. ' : 'Reported. '}
                  </span>
                  {item.reported}
                </p>
                <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>
                  Why it might matter: {item.why_it_matters}
                </p>
                <p className="text-xs mt-1" style={{ color: 'var(--color-text-secondary)' }}>
                  <Link to={`/stories/${item.story_id}`}>Story</Link>
                  {' · '}
                  {item.source_count} source{item.source_count === 1 ? '' : 's'}
                </p>
              </li>
            ))}
          </ol>
          {pulse.watch_items.length > 0 && (
            <p className="text-sm mt-5" style={{ color: 'var(--color-text-primary)' }}>
              Watch: {pulse.watch_items.join('; ')}
            </p>
          )}
          {pulse.open_questions.length > 0 && (
            <div className="mt-5">
              <h4 className="text-xs font-bold mb-2" style={{ color: 'var(--color-text-secondary)' }}>
                Still open
              </h4>
              <ul className="space-y-1">
                {pulse.open_questions.map(question => (
                  <li key={question} className="text-sm" style={{ color: 'var(--color-text-primary)' }}>
                    {question}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      ) : (
        state === 'generating' && (
          <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>
            Reading the stored articles. This page will not wait on the model.
          </p>
        )
      )}
    </section>
  )
}
