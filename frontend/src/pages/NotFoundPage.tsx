import { Link } from 'react-router-dom'
import { ArrowLeft, Flag } from 'lucide-react'
import { PageLayout } from '../components/PageLayout'

export default function NotFoundPage() {
  return (
    <PageLayout>
      <div className="flex flex-col items-center justify-center py-20 text-center gap-4">
        <div
          className="w-16 h-16 rounded-2xl flex items-center justify-center mb-2"
          style={{
            background: 'rgba(225, 6, 0, 0.1)',
            border: '1px solid rgba(225, 6, 0, 0.2)',
          }}
        >
          <Flag size={28} style={{ color: 'var(--color-accent)' }} aria-hidden />
        </div>
        <h1 className="text-3xl font-extrabold" style={{ color: 'var(--color-text-primary)' }}>
          404 — Off Track
        </h1>
        <p className="text-sm max-w-md" style={{ color: 'var(--color-text-secondary)' }}>
          The paddock sector you requested does not exist or has been relocated.
        </p>
        <div className="mt-4">
          <Link
            to="/"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold transition-colors no-underline"
            style={{
              background: 'var(--color-surface-raised)',
              color: 'var(--color-text-primary)',
              border: '1px solid var(--color-border)',
            }}
          >
            <ArrowLeft size={14} aria-hidden />
            Return to Overview
          </Link>
        </div>
      </div>
    </PageLayout>
  )
}
