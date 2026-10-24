import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, BookOpen, ExternalLink, MessageSquare } from 'lucide-react'
import { PageLayout } from '../components/PageLayout'
import { EntityChips, categoryLabel, labelBadge } from '../components/news'
import { Badge, EmptyState, ErrorState, SkeletonCard } from '../components/ui'
import { api, type ClaimOut, type StoryDetail } from '../lib/api'
import { useTimezone } from '../lib/timezone'

function ClaimList({ title, claims }: { title: string; claims: ClaimOut[] }) {
  if (claims.length === 0) return null
  return (
    <section className="mb-6">
      <h2 className="text-sm font-semibold mb-2" style={{ color: 'var(--color-text-primary)' }}>
        {title}
      </h2>
      <ul className="space-y-3">
        {claims.map(claim => (
          <li key={claim.id} className="text-xs leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>
            <p style={{ color: 'var(--color-text-primary)' }}>{claim.text}</p>
            {claim.evidence_excerpt && (
              <p className="mt-1 italic">“{claim.evidence_excerpt}”</p>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function StoryDetailPage() {
  const { storyId } = useParams<{ storyId: string }>()
  const { formatDateTime } = useTimezone()
  const [story, setStory] = useState<StoryDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!storyId) return
    setLoading(true)
    api
      .getStory(storyId)
      .then(setStory)
      .catch((caught: unknown) => {
        setStory(null)
        setError(caught instanceof Error ? caught.message : 'Story not found.')
      })
      .finally(() => setLoading(false))
  }, [storyId])

  return (
    <PageLayout>
      <div className="mb-6">
        <Link
          to="/news"
          className="inline-flex items-center gap-2 text-sm no-underline"
          style={{ color: 'var(--color-text-secondary)' }}
        >
          <ArrowLeft size={14} aria-hidden />
          Back to News
        </Link>
      </div>

      {loading && <SkeletonCard />}
      {error && !loading && (
        <ErrorState title="Story not found" message={error} />
      )}
      {!loading && !error && !story && (
        <EmptyState
          icon={<BookOpen size={36} />}
          title="Story not yet available"
          description="This development has no linked articles."
        />
      )}

      {story && (
        <>
          <div className="flex flex-wrap items-center gap-2 mb-3">
            {story.labels.map(label => (
              <span key={label}>{labelBadge(label)}</span>
            ))}
            <Badge variant="technical">{categoryLabel(story.category)}</Badge>
          </div>
          <h1 className="text-2xl font-bold mb-3" style={{ color: 'var(--color-text-primary)' }}>
            {story.title}
          </h1>
          {story.summary && (
            <p className="text-sm mb-4 leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>
              {story.summary}
              {story.summary_provenance && (
                <span className="block text-[11px] mt-1">
                  Model summary · {story.summary_provenance.model}
                </span>
              )}
            </p>
          )}
          <EntityChips entities={story.entities} />

          <p className="text-xs mt-4 mb-8" style={{ color: 'var(--color-text-secondary)' }}>
            {story.item_count} {story.item_count === 1 ? 'article' : 'articles'} · updated{' '}
            {formatDateTime(story.last_updated_at)}
          </p>

          <Link
            to={`/ask?story=${story.id}&q=${encodeURIComponent(`What do we know about: ${story.title}`)}`}
            className="inline-flex items-center gap-2 mb-8 px-3 py-2 rounded-lg text-xs font-semibold no-underline"
            style={{
              background: 'rgba(225, 6, 0, 0.10)',
              color: 'var(--color-accent)',
              border: '1px solid rgba(225, 6, 0, 0.25)',
            }}
          >
            <MessageSquare size={14} aria-hidden />
            Ask Paddock about this
          </Link>

          <h2 className="text-sm font-semibold mb-3" style={{ color: 'var(--color-text-primary)' }}>
            Timeline
          </h2>
          <ol className="space-y-4 mb-10">
            {story.items.map(item => (
              <li key={item.id} className="card p-4">
                <div className="flex flex-wrap items-center gap-2 mb-2">
                  {labelBadge(item.label)}
                  <span className="text-[11px]" style={{ color: 'var(--color-text-secondary)' }}>
                    {item.source.name}
                  </span>
                  <time className="text-[11px]" style={{ color: 'var(--color-text-secondary)' }} dateTime={item.event_at}>
                    {formatDateTime(item.event_at)}
                  </time>
                </div>
                <p className="text-sm font-semibold" style={{ color: 'var(--color-text-primary)' }}>
                  <a href={item.url} target="_blank" rel="noreferrer" className="no-underline" style={{ color: 'inherit' }}>
                    {item.title}
                  </a>
                </p>
                {item.article_text ? (
                  <div className="mt-3 space-y-3 text-sm leading-relaxed" style={{ color: 'var(--color-text-primary)' }}>
                    {item.article_text.split(/\n\n+/).map((paragraph, index) => (
                      <p key={index}>{paragraph}</p>
                    ))}
                  </div>
                ) : (
                  (item.summary || item.excerpt) && (
                    <p className="text-xs mt-2 leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>
                      {item.summary || item.excerpt}
                    </p>
                  )
                )}
                <a
                  href={item.url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 mt-3 text-[11px]"
                  style={{ color: 'var(--color-text-primary)' }}
                >
                  Original article <ExternalLink size={11} aria-hidden />
                </a>
              </li>
            ))}
          </ol>

          <ClaimList title="Reported as fact" claims={story.claims.reported_as_fact} />
          <ClaimList title="Analysis" claims={story.claims.analysis} />
          <ClaimList title="Unconfirmed" claims={story.claims.unconfirmed} />
          <ClaimList title="Unclassified" claims={story.claims.unknown} />

          {story.related_stories.length > 0 && (
            <section className="mt-8">
              <h2 className="text-sm font-semibold mb-3" style={{ color: 'var(--color-text-primary)' }}>
                Related developments
              </h2>
              <ul className="space-y-2">
                {story.related_stories.map(related => (
                  <li key={related.id}>
                    <Link to={`/stories/${related.id}`} className="text-sm" style={{ color: 'var(--color-text-primary)' }}>
                      {related.title}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </PageLayout>
  )
}
