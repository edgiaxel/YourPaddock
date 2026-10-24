import { Link } from 'react-router-dom'
import { ExternalLink } from 'lucide-react'
import type {
  EntityOut,
  FreshnessState,
  NewsItemOut,
  ReportLabel,
  SourceFreshness,
  StoryCard,
  StoryCategory,
} from '../lib/api'
import { useTimezone } from '../lib/timezone'
import { Badge } from './ui'

const LABEL_COPY: Record<ReportLabel, string> = {
  official: 'Official',
  confirmed: 'Confirmed',
  analysis: 'Analysis',
  rumour: 'Rumour',
}

const CATEGORY_COPY: Record<StoryCategory, string> = {
  technical: 'Technical',
  team_driver: 'Team / driver',
  fia_regulation: 'FIA',
  race_weekend: 'Race weekend',
  result: 'Result',
  other: 'Other',
}

export function labelBadge(label: ReportLabel | null) {
  if (!label) return <Badge>Unprocessed</Badge>
  return <Badge variant={label}>{LABEL_COPY[label]}</Badge>
}

export function categoryLabel(category: StoryCategory | null | undefined): string {
  return category ? CATEGORY_COPY[category] : ''
}

export function EntityChips({ entities }: { entities: EntityOut[] }) {
  if (entities.length === 0) return null
  return (
    <ul className="flex flex-wrap gap-1.5 mt-2">
      {entities.map(entity => {
        const to = entity.type === 'race' ? `/races/${entity.key}` : undefined
        const chip = (
          <span
            className="inline-flex items-center px-2 py-0.5 rounded text-[11px]"
            style={{
              background: 'var(--color-surface-raised)',
              color: 'var(--color-text-secondary)',
              border: '1px solid var(--color-border)',
            }}
          >
            {entity.name}
          </span>
        )
        return (
          <li key={`${entity.type}:${entity.key}`}>
            {to ? (
              <Link to={to} className="no-underline">
                {chip}
              </Link>
            ) : (
              chip
            )}
          </li>
        )
      })}
    </ul>
  )
}

function ArticleImage({ src, alt }: { src: string | null; alt: string }) {
  if (!src) return null
  return (
    <img
      src={src}
      alt={alt}
      className="w-full h-40 object-cover rounded-md mb-3"
      style={{ background: 'var(--color-surface-raised)' }}
      onError={event => {
        event.currentTarget.style.display = 'none'
      }}
    />
  )
}

export function NewsItemCard({
  item,
  isNew = false,
}: {
  item: NewsItemOut
  isNew?: boolean
}) {
  const { formatDateTime } = useTimezone()
  return (
    <article className="card p-4 h-full flex flex-col">
      <ArticleImage src={item.image_url} alt={item.title} />
      <div className="flex flex-wrap items-center gap-2 mb-2">
        {labelBadge(item.label)}
        {item.category && <Badge variant="technical">{categoryLabel(item.category)}</Badge>}
        {isNew && <Badge variant="warning">New since last visit</Badge>}
        <span className="text-[11px]" style={{ color: 'var(--color-text-secondary)' }}>
          {item.source.name}
        </span>
      </div>
      <h3 className="text-sm font-semibold leading-snug" style={{ color: 'var(--color-text-primary)' }}>
        <a href={item.url} target="_blank" rel="noreferrer" className="no-underline" style={{ color: 'inherit' }}>
          {item.title}
        </a>
      </h3>
      {(item.summary || item.excerpt) && (
        <p className="text-xs mt-2 leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>
          {item.summary || item.excerpt}
        </p>
      )}
      <EntityChips entities={item.entities} />
      <div className="flex flex-wrap items-center gap-3 mt-3 text-[11px]" style={{ color: 'var(--color-text-secondary)' }}>
        <time dateTime={item.event_at}>{formatDateTime(item.event_at)}</time>
        {!item.published_at && <span>First seen (publisher gave no date)</span>}
        <a
          href={item.url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1"
          style={{ color: 'var(--color-text-primary)' }}
        >
          Original article <ExternalLink size={11} aria-hidden />
        </a>
        {item.story && (
          <Link to={`/stories/${item.story.id}`} style={{ color: 'var(--color-text-secondary)' }}>
            Development
          </Link>
        )}
      </div>
    </article>
  )
}

export function StoryCardView({ story }: { story: StoryCard }) {
  const { formatDateTime } = useTimezone()
  return (
    <article className="card p-4 h-full flex flex-col">
      <ArticleImage src={story.image_url} alt={story.title} />
      <div className="flex flex-wrap items-center gap-2 mb-2">
        {story.labels.map(label => (
          <span key={label}>{labelBadge(label)}</span>
        ))}
        <Badge variant="technical">{categoryLabel(story.category)}</Badge>
        <span className="text-[11px]" style={{ color: 'var(--color-text-secondary)' }}>
          {story.item_count} {story.item_count === 1 ? 'article' : 'articles'}
          {story.source_count > 1 ? ` · ${story.source_count} sources` : ''}
        </span>
      </div>
      <h3 className="text-sm font-semibold leading-snug">
        <Link to={`/stories/${story.id}`} className="no-underline" style={{ color: 'var(--color-text-primary)' }}>
          {story.title}
        </Link>
      </h3>
      {story.summary && (
        <p className="text-xs mt-2 leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>
          {story.summary}
        </p>
      )}
      <EntityChips entities={story.entities} />
      <p className="text-[11px] mt-3" style={{ color: 'var(--color-text-secondary)' }}>
        Updated {formatDateTime(story.last_updated_at)}
      </p>
    </article>
  )
}

const FRESHNESS_COPY: Record<FreshnessState, string> = {
  fresh: 'Sources are up to date.',
  stale: 'Last successful check is older than six hours.',
  failed: 'The last check failed. Items below are what we already have.',
  never: 'This source has not been checked yet.',
}

export function FreshnessNotice({ sources }: { sources: SourceFreshness[] }) {
  if (sources.length === 0) return null
  const worst =
    sources.find(s => s.state === 'failed') ??
    sources.find(s => s.state === 'stale') ??
    sources.find(s => s.state === 'never') ??
    sources[0]
  const color =
    worst.state === 'failed'
      ? 'var(--color-error)'
      : worst.state === 'stale' || worst.state === 'never'
        ? 'var(--color-warning)'
        : 'var(--color-text-secondary)'
  return (
    <p className="text-xs mb-4" style={{ color }} role="status">
      {worst.state === 'fresh'
        ? FRESHNESS_COPY.fresh
        : `${worst.name}: ${worst.last_error || FRESHNESS_COPY[worst.state]}`}
    </p>
  )
}
