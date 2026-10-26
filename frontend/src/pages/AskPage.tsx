import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { CornerDownLeft, ExternalLink } from 'lucide-react'
import { PageLayout } from '../components/PageLayout'
import { ErrorState } from '../components/ui'
import { ApiError, api, type InvestigationRead } from '../lib/api'
import { useTimezone } from '../lib/timezone'

const SUGGESTED = [
  'What changed in the latest floor upgrades?',
  'What have the stewards decided recently?',
  'Which developments are still unconfirmed?',
]

function AnswerText({
  text,
  onCite,
}: {
  text: string
  onCite: (label: string) => void
}) {
  const parts = text.split(/(\[S\d+(?:,\s*S\d+)*\])/g)
  return (
    <p className="text-sm leading-relaxed whitespace-pre-wrap" style={{ color: 'var(--color-text-primary)' }}>
      {parts.map((part, index) => {
        const match = part.match(/^\[(S\d+(?:,\s*S\d+)*)\]$/)
        if (!match) return <span key={index}>{part}</span>
        const labels = match[1].split(/,\s*/)
        return (
          <span key={index}>
            [
            {labels.map((label, labelIndex) => (
              <span key={label}>
                {labelIndex > 0 && ', '}
                <button
                  type="button"
                  onClick={() => onCite(label)}
                  className="cursor-pointer underline"
                  style={{ color: 'var(--color-accent)', background: 'none', border: 'none', padding: 0 }}
                >
                  {label}
                </button>
              </span>
            ))}
            ]
          </span>
        )
      })}
    </p>
  )
}

export default function AskPage() {
  const [params] = useSearchParams()
  const { formatDateTime } = useTimezone()
  const storyId = params.get('story')
  const [draft, setDraft] = useState(() => params.get('q') ?? '')
  const [storyTitle, setStoryTitle] = useState<string | null>(null)
  const [requestFresh, setRequestFresh] = useState(false)
  const [discover, setDiscover] = useState(false)
  const [thread, setThread] = useState<InvestigationRead[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const fromUrl = params.get('q')
    if (fromUrl) setDraft(fromUrl)
  }, [params])

  useEffect(() => {
    if (!storyId) return
    api.getStory(storyId).then(story => setStoryTitle(story.title)).catch(() => setStoryTitle(null))
  }, [storyId])

  const submit = async (question: string) => {
    const trimmed = question.trim()
    if (trimmed.length < 3 || loading) return
    setLoading(true)
    setError(null)
    const prior = thread.at(-1)
    try {
      const result = await api.ask({
        question: trimmed,
        story_id: storyId ?? undefined,
        prior_investigation_id: prior?.id,
        request_fresh: requestFresh,
        discover,
      })
      setThread(current => [...current, result])
      setDraft('')
      setRequestFresh(false)
      setDiscover(false)
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'The question could not be answered.')
    } finally {
      setLoading(false)
    }
  }

  const focusEvidence = (investigationId: string, label: string) => {
    document.getElementById(`evidence-${investigationId}-${label}`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    const details = document.getElementById(`evidence-${investigationId}-${label}`)
    if (details instanceof HTMLDetailsElement) details.open = true
  }

  return (
    <PageLayout
      title="Ask Paddock"
      description="Answers use stored articles from BBC Sport, Motorsport.com, Autosport, RaceFans, and Formula 1. If none state the exact point, the reply is marked as an assumption."
    >
      <form
        className="card p-4 mb-6"
        onSubmit={event => {
          event.preventDefault()
          void submit(draft)
        }}
      >
        <label className="block text-xs mb-2" htmlFor="ask-question" style={{ color: 'var(--color-text-secondary)' }}>
          Question
        </label>
        <div className="flex items-center gap-3">
          <input
            id="ask-question"
            type="text"
            value={draft}
            onChange={event => setDraft(event.target.value)}
            placeholder="Ask about a development, a decision, or a car change…"
            className="flex-1 bg-transparent text-sm outline-none"
            style={{ color: 'var(--color-text-primary)' }}
            disabled={loading}
          />
          <button
            type="submit"
            disabled={loading || draft.trim().length < 3}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
            style={{ background: 'var(--color-accent)', color: '#fff', border: 'none' }}
          >
            Ask
            <CornerDownLeft size={13} aria-hidden />
          </button>
        </div>
        {storyId && (
          <p className="mt-3 text-xs" style={{ color: 'var(--color-text-secondary)' }}>
            Context:{' '}
            <Link to={`/stories/${storyId}`} style={{ color: 'var(--color-text-primary)' }}>
              {storyTitle ?? 'this development'}
            </Link>
          </p>
        )}
        <label className="mt-3 flex items-center gap-2 text-xs" style={{ color: 'var(--color-text-secondary)' }}>
          <input
            type="checkbox"
            checked={requestFresh}
            onChange={event => setRequestFresh(event.target.checked)}
            disabled={loading}
          />
          Check Formula 1, BBC, Motorsport.com, Autosport, and RaceFans before answering
        </label>
        <label className="mt-2 flex items-center gap-2 text-xs" style={{ color: 'var(--color-text-secondary)' }}>
          <input
            type="checkbox"
            checked={discover}
            onChange={event => setDiscover(event.target.checked)}
            disabled={loading}
          />
          Search permitted news sites if stored articles are not enough
        </label>
      </form>

      {thread.length === 0 && !loading && (
        <div className="flex flex-wrap gap-2 mb-6">
          {SUGGESTED.map(question => (
            <button
              key={question}
              type="button"
              onClick={() => {
                setDraft(question)
                void submit(question)
              }}
              className="text-xs px-2.5 py-1.5 rounded-lg cursor-pointer text-left"
              style={{
                background: 'var(--color-surface)',
                color: 'var(--color-text-secondary)',
                border: '1px solid var(--color-border)',
              }}
            >
              {question}
            </button>
          ))}
        </div>
      )}

      {loading && (
        <p className="text-sm mb-4" role="status" style={{ color: 'var(--color-text-secondary)' }}>
          Retrieving stored evidence…
        </p>
      )}
      {error && <ErrorState title="Ask Paddock could not finish" message={error} onRetry={() => void submit(draft)} />}

      <ol className="space-y-8">
        {thread.map(investigation => (
          <li key={investigation.id}>
            <p className="text-xs mb-2" style={{ color: 'var(--color-text-secondary)' }}>
              {investigation.question}
            </p>
            {investigation.status === 'failed' ? (
              <p className="text-sm" role="alert" style={{ color: 'var(--color-error)' }}>
                {investigation.error ?? 'The model did not answer.'}
              </p>
            ) : (
              investigation.answer && (
                <AnswerText
                  text={investigation.answer}
                  onCite={label => focusEvidence(investigation.id, label)}
                />
              )
            )}
            {investigation.model_name && (
              <p className="text-[11px] mt-2" style={{ color: 'var(--color-text-secondary)' }}>
                {investigation.model_provider} · {investigation.model_name}
                {investigation.latency_ms != null ? ` · ${(investigation.latency_ms / 1000).toFixed(1)}s` : ''}
              </p>
            )}
            {investigation.research_status && (
              <p className="text-xs mt-2" style={{ color: 'var(--color-text-secondary)' }}>
                Research: {investigation.research_status.replaceAll('_', ' ')}
              </p>
            )}
            {investigation.discovery_error && (
              <p className="text-xs mt-2" style={{ color: 'var(--color-warning)' }}>
                {investigation.discovery_error}
              </p>
            )}
            {investigation.discovery.length > 0 && (
              <ul className="mt-3 space-y-1 text-xs">
                {investigation.discovery.map(hit => (
                  <li key={hit.url}>
                    <a href={hit.url} target="_blank" rel="noreferrer" style={{ color: 'var(--color-text-primary)' }}>
                      {hit.title}
                    </a>
                    <span style={{ color: 'var(--color-text-secondary)' }}> · unverified {hit.provider} link</span>
                  </li>
                ))}
              </ul>
            )}
            {investigation.story_id && (
              <Link
                to={`/stories/${investigation.story_id}`}
                className="inline-block mt-2 text-xs"
                style={{ color: 'var(--color-accent)' }}
              >
                Open the related development
              </Link>
            )}
            {investigation.evidence.length > 0 && (
              <div className="mt-4 space-y-2">
                {investigation.evidence.map(item => (
                  <details
                    key={item.label}
                    id={`evidence-${investigation.id}-${item.label}`}
                    className="card p-3"
                    open={item.used_in_answer}
                  >
                    <summary className="text-xs cursor-pointer" style={{ color: 'var(--color-text-primary)' }}>
                      {item.label} · {item.publisher} · {item.title}
                    </summary>
                    <p className="text-[11px] mt-2" style={{ color: 'var(--color-text-secondary)' }}>
                      {formatDateTime(item.event_at)}
                      {item.published_at ? '' : ' · publisher gave no date'}
                    </p>
                    {item.supporting_excerpts[0] && (
                      <p className="text-xs mt-2 leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>
                        {item.supporting_excerpts[0]}
                      </p>
                    )}
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 mt-2 text-[11px]"
                      style={{ color: 'var(--color-text-primary)' }}
                    >
                      Original <ExternalLink size={11} aria-hidden />
                    </a>
                    {item.story_id && (
                      <Link to={`/stories/${item.story_id}`} className="block mt-1 text-[11px]" style={{ color: 'var(--color-accent)' }}>
                        Story timeline
                      </Link>
                    )}
                  </details>
                ))}
              </div>
            )}
          </li>
        ))}
      </ol>
    </PageLayout>
  )
}
