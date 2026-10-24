import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Newspaper } from 'lucide-react'
import { PageLayout } from '../components/PageLayout'
import { RefreshControl } from '../components/RefreshControl'
import { FreshnessNotice, NewsItemCard, StoryCardView } from '../components/news'
import { EmptyState, ErrorState, SkeletonCard } from '../components/ui'
import {
  api,
  type NewsFacets,
  type NewsItemOut,
  type NewsListResponse,
  type ReportLabel,
  type StoryCard,
  type StoryCategory,
  type StoryListResponse,
} from '../lib/api'

const LAST_SEEN_KEY = 'yp.news.lastSeen'
const LABELS: ReportLabel[] = ['official', 'confirmed', 'analysis', 'rumour']
const CATEGORIES: StoryCategory[] = [
  'technical',
  'team_driver',
  'fia_regulation',
  'race_weekend',
  'result',
  'other',
]

function readLastSeen(): string | null {
  try {
    return localStorage.getItem(LAST_SEEN_KEY)
  } catch {
    return null
  }
}

function writeLastSeen() {
  try {
    localStorage.setItem(LAST_SEEN_KEY, new Date().toISOString())
  } catch {
    // private mode
  }
}

function selectClass() {
  return 'bg-[var(--color-surface)] border border-[var(--color-border)] text-[var(--color-text-primary)] text-xs rounded-lg px-2.5 py-2 cursor-pointer outline-none'
}

export default function NewsPage() {
  const [params, setParams] = useSearchParams()
  const view = params.get('view') === 'articles' ? 'articles' : 'timeline'
  const q = params.get('q') ?? ''
  const label = (params.get('label') as ReportLabel | null) ?? undefined
  const category = (params.get('category') as StoryCategory | null) ?? undefined
  const source = params.get('source') ?? undefined

  const [news, setNews] = useState<NewsListResponse | null>(null)
  const [stories, setStories] = useState<StoryListResponse | null>(null)
  const [facets, setFacets] = useState<NewsFacets | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [lastSeen] = useState(readLastSeen)
  const [draft, setDraft] = useState(q)

  useEffect(() => {
    setDraft(q)
  }, [q])

  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (draft !== q) {
        const next = new URLSearchParams(params)
        if (draft) next.set('q', draft)
        else next.delete('q')
        setParams(next, { replace: true })
      }
    }, 400)
    return () => window.clearTimeout(timer)
  }, [draft, q, params, setParams])

  const filter = useMemo(
    () => ({ q: q || undefined, label, category, source }),
    [q, label, category, source],
  )

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    const newsQuery = { ...filter, page: 1, page_size: 20 }
    Promise.all([
      api.getNews(newsQuery),
      api.getStories({ q: filter.q, category: filter.category, page: 1, page_size: 20 }),
      api.getNewsFacets(newsQuery),
    ])
      .then(([newsRes, storyRes, facetRes]) => {
        setNews(newsRes)
        setStories(storyRes)
        setFacets(facetRes)
        writeLastSeen()
      })
      .catch((caught: unknown) => {
        setError(caught instanceof Error ? caught.message : 'Could not load news.')
      })
      .finally(() => setLoading(false))
  }, [filter])

  useEffect(() => {
    load()
  }, [load])

  const setFilter = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
  }

  const loadMoreNews = async () => {
    if (!news) return
    const next = await api.getNews({ ...filter, page: news.page + 1, page_size: news.page_size })
    setNews({ ...next, items: [...news.items, ...next.items] })
  }

  const loadMoreStories = async () => {
    if (!stories) return
    const next = await api.getStories({
      q: filter.q,
      category: filter.category,
      page: stories.page + 1,
      page_size: stories.page_size,
    })
    setStories({ ...next, items: [...stories.items, ...next.items] })
  }

  const isNew = (item: NewsItemOut) =>
    Boolean(lastSeen && new Date(item.event_at).getTime() > new Date(lastSeen).getTime())

  return (
    <PageLayout
      title="News & Timeline"
      description="Developments grouped from source items, with the original articles still attached."
      action={<RefreshControl onSettled={load} />}
    >
      <div className="flex flex-wrap items-center gap-2 mb-4">
        <div
          className="inline-flex rounded-lg p-0.5"
          style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}
          role="tablist"
          aria-label="News view"
        >
          {(['timeline', 'articles'] as const).map(option => (
            <button
              key={option}
              type="button"
              role="tab"
              aria-selected={view === option}
              onClick={() => setFilter('view', option === 'timeline' ? '' : option)}
              className="px-3 py-1.5 rounded-md text-xs font-semibold cursor-pointer"
              style={{
                background: view === option ? 'var(--color-surface-raised)' : 'transparent',
                color: view === option ? 'var(--color-text-primary)' : 'var(--color-text-secondary)',
                border: 'none',
              }}
            >
              {option === 'timeline' ? 'Timeline' : 'Articles'}
            </button>
          ))}
        </div>
        <input
          type="search"
          value={draft}
          onChange={e => setDraft(e.target.value)}
          placeholder="Search titles, excerpts, claims…"
          aria-label="Search news"
          className={`${selectClass()} flex-1 min-w-[12rem]`}
        />
        <select
          value={label ?? ''}
          onChange={e => setFilter('label', e.target.value)}
          aria-label="Reporting label"
          className={selectClass()}
        >
          <option value="">All labels</option>
          {LABELS.map(value => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
        <select
          value={category ?? ''}
          onChange={e => setFilter('category', e.target.value)}
          aria-label="Category"
          className={selectClass()}
        >
          <option value="">All categories</option>
          {CATEGORIES.map(value => (
            <option key={value} value={value}>
              {value.replace('_', ' ')}
            </option>
          ))}
        </select>
        {facets && facets.sources.length > 0 && (
          <select
            value={source ?? ''}
            onChange={e => setFilter('source', e.target.value)}
            aria-label="Source"
            className={selectClass()}
          >
            <option value="">All sources</option>
            {facets.sources.map(row => (
              <option key={row.key} value={row.key}>
                {row.name} ({row.count})
              </option>
            ))}
          </select>
        )}
      </div>

      {news && <FreshnessNotice sources={news.sources} />}

      {error && <ErrorState title="Could not load news" message={error} onRetry={load} />}

      {loading && !news && !stories && (
        <div className="space-y-3">
          <SkeletonCard />
          <SkeletonCard />
        </div>
      )}

      {!error && view === 'timeline' && stories && (
        <>
          {stories.items.length === 0 ? (
            <EmptyState
              icon={<Newspaper size={36} />}
              title="No developments yet"
              description="Refresh to collect the latest official F1 items. Stories appear after processing."
            />
          ) : (
            <ul className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {stories.items.map((story: StoryCard) => (
                <li key={story.id}>
                  <StoryCardView story={story} />
                </li>
              ))}
            </ul>
          )}
          {stories.items.length < stories.total && (
            <button type="button" onClick={loadMoreStories} className={`${selectClass()} mt-4`}>
              Load more
            </button>
          )}
        </>
      )}

      {!error && view === 'articles' && news && (
        <>
          {news.items.length === 0 ? (
            <EmptyState
              icon={<Newspaper size={36} />}
              title="No articles match"
              description="Clear a filter, or refresh to collect more items."
            />
          ) : (
            <ul className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {news.items.map(item => (
                <li key={item.id}>
                  <NewsItemCard item={item} isNew={isNew(item)} />
                </li>
              ))}
            </ul>
          )}
          {news.items.length < news.total && (
            <button type="button" onClick={loadMoreNews} className={`${selectClass()} mt-4`}>
              Load more
            </button>
          )}
        </>
      )}
    </PageLayout>
  )
}
