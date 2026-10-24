import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, BookOpen } from 'lucide-react'
import { PageLayout } from '../components/PageLayout'
import { Badge, EmptyState } from '../components/ui'

export default function StoryDetailPage() {
  const { storyId } = useParams<{ storyId: string }>()

  return (
    <PageLayout>
      <div className="mb-6">
        <Link
          to="/news"
          className="inline-flex items-center gap-2 text-sm no-underline transition-colors duration-150"
          style={{ color: 'var(--color-text-secondary)' }}
          onMouseEnter={e =>
            ((e.currentTarget as HTMLAnchorElement).style.color =
              'var(--color-text-primary)')
          }
          onMouseLeave={e =>
            ((e.currentTarget as HTMLAnchorElement).style.color =
              'var(--color-text-secondary)')
          }
        >
          <ArrowLeft size={14} aria-hidden />
          Back to News
        </Link>
      </div>

      <div className="flex items-center gap-2 mb-3">
        <Badge variant="technical">Story detail</Badge>
        {storyId && (
          <span
            className="text-xs font-mono"
            style={{ color: 'var(--color-text-secondary)' }}
          >
            {storyId}
          </span>
        )}
      </div>

      <h1
        className="text-2xl font-bold mb-8"
        style={{ color: 'var(--color-text-primary)' }}
      >
        Story timeline
      </h1>

      <EmptyState
        icon={<BookOpen size={36} />}
        title="Story not yet available"
        description="Story detail and evidence timelines will be populated in Stage 5 after source ingestion and Gemma extraction are complete."
      />
    </PageLayout>
  )
}
