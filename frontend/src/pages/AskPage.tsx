import { useState } from 'react'
import { MessageSquare, Sparkles, ShieldCheck, Search, CornerDownLeft, ArrowRight } from 'lucide-react'
import { PageLayout } from '../components/PageLayout'
import { Badge } from '../components/ui'

const EXAMPLE_QUERIES = [
  'What aerodynamic changes were introduced for the 2026 regulations?',
  'Why did tyre degradation vary significantly between sprint and main race sessions?',
  'Summarize the latest FIA technical directives regarding power unit deployment.',
  'What evidence supports claims of cooling package upgrades on the leading cars?',
]

export default function AskPage() {
  const [query, setQuery] = useState('')

  return (
    <PageLayout
      title="Ask Paddock"
      description="Evidence-grounded paddock intelligence. Understand the technical story behind the timing screen."
      action={<Badge variant="technical">Gemma RAG — Stage 6</Badge>}
    >
      {/* Search Input Box */}
      <div
        className="card p-4 mb-8"
        style={{
          background: 'var(--color-surface)',
          borderColor: 'var(--color-border)',
        }}
      >
        <div className="flex items-center gap-3">
          <Search size={18} style={{ color: 'var(--color-text-secondary)' }} aria-hidden />
          <input
            type="text"
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder="Ask about team upgrades, technical directives, pace analysis, or rumours…"
            className="flex-1 bg-transparent text-sm outline-none placeholder:text-[var(--color-text-secondary)]"
            style={{ color: 'var(--color-text-primary)' }}
            disabled
          />
          <button
            type="button"
            disabled
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold opacity-50 cursor-not-allowed"
            style={{
              background: 'var(--color-surface-raised)',
              color: 'var(--color-text-primary)',
              border: '1px solid var(--color-border)',
            }}
          >
            <span>Ask</span>
            <CornerDownLeft size={13} aria-hidden />
          </button>
        </div>

        <div className="mt-3 pt-3 flex flex-wrap items-center gap-2 border-t border-[var(--color-border)]">
          <span className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
            Suggested:
          </span>
          {EXAMPLE_QUERIES.slice(0, 2).map((example, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => setQuery(example)}
              className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-md transition-colors cursor-pointer text-left"
              style={{
                background: 'var(--color-surface-raised)',
                color: 'var(--color-text-secondary)',
                border: '1px solid var(--color-border)',
              }}
              onMouseEnter={e => {
                ;(e.currentTarget as HTMLButtonElement).style.color =
                  'var(--color-text-primary)'
              }}
              onMouseLeave={e => {
                ;(e.currentTarget as HTMLButtonElement).style.color =
                  'var(--color-text-secondary)'
              }}
            >
              <span className="truncate max-w-xs">{example}</span>
              <ArrowRight size={11} aria-hidden />
            </button>
          ))}
        </div>
      </div>

      {/* How Ask Paddock Works (Architecture & Provenance Promise) */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-8">
        <div className="card p-5">
          <div className="flex items-center gap-2 mb-2">
            <Search size={16} style={{ color: 'var(--color-accent)' }} aria-hidden />
            <h2 className="text-sm font-semibold" style={{ color: 'var(--color-text-primary)' }}>
              1. Retrieval First
            </h2>
          </div>
          <p className="text-xs leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>
            Queries search verified source records, official FIA bulletins, and claims first.
            No hallucinated race stats or ungrounded generative speculation.
          </p>
        </div>

        <div className="card p-5">
          <div className="flex items-center gap-2 mb-2">
            <Sparkles size={16} style={{ color: 'var(--color-accent)' }} aria-hidden />
            <h2 className="text-sm font-semibold" style={{ color: 'var(--color-text-primary)' }}>
              2. Bounded Evidence Pack
            </h2>
          </div>
          <p className="text-xs leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>
            The open-weight Gemma model receives strict context boundaries with stable internal IDs.
            Deterministic calculations (points, standings) are produced by code, not the LLM.
          </p>
        </div>

        <div className="card p-5">
          <div className="flex items-center gap-2 mb-2">
            <ShieldCheck size={16} style={{ color: 'var(--color-success)' }} aria-hidden />
            <h2 className="text-sm font-semibold" style={{ color: 'var(--color-text-primary)' }}>
              3. Provenance Validation
            </h2>
          </div>
          <p className="text-xs leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>
            Every citation is verified against the retrieved evidence pack before the response is shown.
            Confirmed facts are clearly distinguished from technical hypotheses and paddock rumours.
          </p>
        </div>
      </div>

      {/* Stage status indicator */}
      <div
        className="card p-6 flex flex-col items-center justify-center text-center gap-3"
        style={{ background: 'var(--color-surface)' }}
      >
        <MessageSquare size={36} style={{ color: 'var(--color-text-secondary)' }} aria-hidden />
        <div>
          <h3 className="font-semibold text-base mb-1" style={{ color: 'var(--color-text-primary)' }}>
            Investigation Engine in Development
          </h3>
          <p className="text-xs max-w-md mx-auto" style={{ color: 'var(--color-text-secondary)' }}>
            The retrieval service, evidence pack builder, and Gemma citation validator are scheduled
            for Stage 6 implementation. Once active, questions submitted here will generate
            verifiable, cited briefings.
          </p>
        </div>
      </div>
    </PageLayout>
  )
}
