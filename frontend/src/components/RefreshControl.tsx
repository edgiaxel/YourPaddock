import { useCallback, useEffect, useRef, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { ApiError, api, type RefreshRunRead } from '../lib/api'

const TERMINAL = new Set(['success', 'partial_success', 'failed'])

export function useRefreshRun(onSettled?: () => void) {
  const [run, setRun] = useState<RefreshRunRead | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const onSettledRef = useRef(onSettled)
  const timerRef = useRef<number | null>(null)

  useEffect(() => {
    onSettledRef.current = onSettled
  }, [onSettled])

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current)
    }
  }, [])

  const poll = useCallback(async (runId: string) => {
    const tick = async () => {
      try {
        const current = await api.getRefreshStatus(runId)
        setRun(current)
        if (TERMINAL.has(current.status)) {
          setBusy(false)
          onSettledRef.current?.()
          return
        }
        timerRef.current = window.setTimeout(tick, 1500)
      } catch {
        setBusy(false)
        setError('Lost contact with the refresh.')
      }
    }
    await tick()
  }, [])

  const start = useCallback(async () => {
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      const accepted = await api.triggerRefresh()
      await poll(accepted.run_id)
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409 && caught.details?.run_id) {
        await poll(caught.details.run_id)
        return
      }
      setBusy(false)
      setError(caught instanceof ApiError ? caught.message : 'Refresh could not start.')
    }
  }, [busy, poll])

  return { run, busy, error, start }
}

function phaseLabel(run: RefreshRunRead | null, busy: boolean): string {
  if (!busy && !run) return 'Refresh'
  if (!run) return 'Starting…'
  if (run.phase === 'fetching') return 'Fetching sources…'
  if (run.phase === 'analysing') {
    const extra = run.items_processed ? ` · ${run.items_processed} labelled` : ''
    return `Analysing items${extra}…`
  }
  if (run.status === 'success') return 'Refresh'
  if (run.status === 'partial_success') return 'Refresh (partial)'
  if (run.status === 'failed') return 'Refresh failed'
  return 'Refresh'
}

export function RefreshControl({
  onSettled,
  compact = false,
}: {
  onSettled?: () => void
  compact?: boolean
}) {
  const { run, busy, error, start } = useRefreshRun(onSettled)

  return (
    <div className={compact ? 'flex items-center gap-2' : 'space-y-2'}>
      <button
        type="button"
        onClick={start}
        disabled={busy}
        className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold cursor-pointer transition-opacity disabled:opacity-50 disabled:cursor-not-allowed"
        style={{
          background: 'rgba(225, 6, 0, 0.10)',
          color: 'var(--color-accent)',
          border: '1px solid rgba(225, 6, 0, 0.25)',
        }}
      >
        <RefreshCw size={13} className={busy ? 'animate-spin' : ''} aria-hidden />
        <span>{phaseLabel(run, busy)}</span>
      </button>

      {error && (
        <p className="text-xs" style={{ color: 'var(--color-error)' }} role="status">
          {error}
        </p>
      )}

      {run && !compact && (
        <div className="text-xs space-y-1" style={{ color: 'var(--color-text-secondary)' }} role="status">
          {(run.items_new > 0 || run.items_updated > 0) && (
            <p>
              {run.items_new} new · {run.items_updated} updated
              {run.items_extracted > 0 ? ` · ${run.items_extracted} extracted` : ''}
              {run.extraction_pending > 0 ? ` · ${run.extraction_pending} still waiting` : ''}
            </p>
          )}
          {run.sources.map(source => (
            <p key={source.source_id}>
              {source.source_name}: {source.status.replace('_', ' ')}
              {source.error_message ? ` — ${source.error_message}` : ''}
            </p>
          ))}
          {run.analysis_error && <p style={{ color: 'var(--color-warning)' }}>{run.analysis_error}</p>}
        </div>
      )}
    </div>
  )
}
