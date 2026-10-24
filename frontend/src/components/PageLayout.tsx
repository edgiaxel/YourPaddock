interface PageLayoutProps {
  children: React.ReactNode
  title?: string
  description?: string
  action?: React.ReactNode
}

/**
 * Standard page wrapper — enforces consistent max-width, nav clearance,
 * and a consistent heading + optional action-area pattern.
 */
export function PageLayout({ children, title, description, action }: PageLayoutProps) {
  return (
    <main className="nav-offset min-h-screen" style={{ background: 'var(--color-canvas)' }}>
      <div className="mx-auto max-w-5xl px-4 py-8">
        {(title ?? action) && (
          <div className="mb-8 flex items-start justify-between gap-4">
            <div>
              {title && (
                <h1
                  className="text-2xl font-bold leading-tight"
                  style={{ color: 'var(--color-text-primary)' }}
                >
                  {title}
                </h1>
              )}
              {description && (
                <p
                  className="mt-1 text-sm"
                  style={{ color: 'var(--color-text-secondary)' }}
                >
                  {description}
                </p>
              )}
            </div>
            {action && <div className="shrink-0">{action}</div>}
          </div>
        )}
        {children}
      </div>
    </main>
  )
}

/**
 * Section divider with optional label.
 */
export function SectionDivider({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 my-6">
      {label && (
        <span
          className="text-xs font-semibold uppercase tracking-widest shrink-0"
          style={{ color: 'var(--color-text-secondary)', letterSpacing: '0.1em' }}
        >
          {label}
        </span>
      )}
      <div className="flex-1 h-px" style={{ background: 'var(--color-border)' }} />
    </div>
  )
}
