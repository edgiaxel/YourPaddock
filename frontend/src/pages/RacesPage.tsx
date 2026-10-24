import { Trophy } from 'lucide-react'
import { PageLayout } from '../components/PageLayout'
import { Badge, EmptyState } from '../components/ui'

export default function RacesPage() {
  return (
    <PageLayout
      title="Race Centre"
      description="2026 Formula 1 calendar, results, and championship standings."
      action={<Badge variant="technical">Jolpica adapter — Stage 3</Badge>}
    >
      {/* Season selector placeholder */}
      <div
        className="inline-flex items-center gap-2 mb-6 px-3 py-2 rounded-lg text-sm"
        style={{
          background: 'var(--color-surface)',
          border: '1px solid var(--color-border)',
          color: 'var(--color-text-secondary)',
        }}
      >
        <span className="font-semibold" style={{ color: 'var(--color-text-primary)' }}>
          2026
        </span>
        <span>season</span>
      </div>

      <EmptyState
        icon={<Trophy size={36} />}
        title="Race data not yet loaded"
        description="The Jolpica-F1 adapter will be implemented in Stage 3. Calendar, results, and standings will appear here."
      />
    </PageLayout>
  )
}
