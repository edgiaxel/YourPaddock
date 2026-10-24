import { AlertTriangle, RefreshCw } from 'lucide-react'

// ── Skeleton ─────────────────────────────────────────────────────────────────
export function Skeleton({ className = '' }: { className?: string }) {
  return (
    <div
      role="status"
      aria-label="Loading…"
      className={`animate-pulse rounded ${className}`}
      style={{ background: 'var(--color-surface-raised)' }}
    />
  )
}

export function SkeletonCard() {
  return (
    <div className="card p-4 space-y-3">
      <Skeleton className="h-4 w-2/3" />
      <Skeleton className="h-3 w-full" />
      <Skeleton className="h-3 w-4/5" />
    </div>
  )
}

// ── Error state ───────────────────────────────────────────────────────────────
interface ErrorStateProps {
  title?: string
  message?: string
  onRetry?: () => void
}

export function ErrorState({
  title = 'Something went wrong',
  message = 'An unexpected error occurred.',
  onRetry,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className="flex flex-col items-center justify-center py-16 text-center gap-4"
    >
      <AlertTriangle size={36} style={{ color: 'var(--color-error)' }} aria-hidden />
      <div>
        <p className="font-semibold" style={{ color: 'var(--color-text-primary)' }}>
          {title}
        </p>
        <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>
          {message}
        </p>
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold transition-colors cursor-pointer"
          style={{
            background: 'var(--color-surface-raised)',
            color: 'var(--color-text-primary)',
            border: '1px solid var(--color-border)',
          }}
        >
          <RefreshCw size={14} aria-hidden />
          Retry
        </button>
      )}
    </div>
  )
}

// ── Empty state ───────────────────────────────────────────────────────────────
interface EmptyStateProps {
  icon?: React.ReactNode
  title: string
  description?: string
  action?: React.ReactNode
}

export function EmptyState({ icon, title, description, action }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center py-16 text-center gap-4">
      {icon && (
        <div style={{ color: 'var(--color-text-secondary)' }} aria-hidden>
          {icon}
        </div>
      )}
      <div>
        <p className="font-semibold" style={{ color: 'var(--color-text-primary)' }}>
          {title}
        </p>
        {description && (
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>
            {description}
          </p>
        )}
      </div>
      {action}
    </div>
  )
}

// ── Status badge ──────────────────────────────────────────────────────────────
type BadgeVariant = 'official' | 'confirmed' | 'technical' | 'rumour' | 'analysis' | 'warning' | 'default'

const BADGE_STYLES: Record<BadgeVariant, React.CSSProperties> = {
  official: {
    background: 'rgba(75, 174, 120, 0.15)',
    color: 'var(--color-success)',
    border: '1px solid rgba(75, 174, 120, 0.3)',
  },
  confirmed: {
    background: 'rgba(75, 174, 120, 0.08)',
    color: 'var(--color-text-primary)',
    border: '1px solid rgba(75, 174, 120, 0.25)',
  },
  technical: {
    background: 'rgba(166, 166, 174, 0.10)',
    color: 'var(--color-text-primary)',
    border: '1px solid var(--color-border)',
  },
  rumour: {
    background: 'rgba(229, 162, 59, 0.15)',
    color: 'var(--color-warning)',
    border: '1px solid rgba(229, 162, 59, 0.3)',
  },
  analysis: {
    background: 'rgba(166, 166, 174, 0.10)',
    color: 'var(--color-text-secondary)',
    border: '1px solid var(--color-border)',
  },
  warning: {
    background: 'rgba(229, 162, 59, 0.12)',
    color: 'var(--color-warning)',
    border: '1px solid rgba(229, 162, 59, 0.28)',
  },
  default: {
    background: 'var(--color-surface-raised)',
    color: 'var(--color-text-secondary)',
    border: '1px solid var(--color-border)',
  },
}

export function Badge({ variant = 'default', children }: { variant?: BadgeVariant; children: React.ReactNode }) {
  return (
    <span
      className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold tracking-wide"
      style={{ letterSpacing: '0.05em', ...BADGE_STYLES[variant] }}
    >
      {children}
    </span>
  )
}
