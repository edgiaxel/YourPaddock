import { Filter, RefreshCw, Newspaper } from 'lucide-react'
import { PageLayout } from '../components/PageLayout'
import { EmptyState } from '../components/ui'

export default function NewsPage() {
  return (
    <PageLayout
      title="News & Timeline"
      description="Source-linked developments, filtered and ordered by time."
      action={
        <button
          disabled
          title="Source ingestion is implemented in Stage 4"
          className="flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-semibold opacity-40 cursor-not-allowed"
          style={{
            background: 'var(--color-surface)',
            color: 'var(--color-text-primary)',
            border: '1px solid var(--color-border)',
          }}
        >
          <RefreshCw size={14} aria-hidden />
          Refresh
        </button>
      }
    >
      {/* Filter bar placeholder */}
      <div
        className="flex items-center gap-2 mb-6 p-3 rounded-xl"
        style={{
          background: 'var(--color-surface)',
          border: '1px solid var(--color-border)',
        }}
      >
        <Filter size={14} style={{ color: 'var(--color-text-secondary)' }} aria-hidden />
        <span className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
          Filters — Official · Technical · Team/Driver · FIA · Race Weekend · Rumour · Analysis
        </span>
      </div>

      <EmptyState
        icon={<Newspaper size={36} />}
        title="No news items yet"
        description="Source ingestion will be implemented in Stage 4. Items will appear here after the first successful refresh."
      />
    </PageLayout>
  )
}
