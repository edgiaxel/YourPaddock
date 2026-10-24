import { NavLink, useLocation } from 'react-router-dom'
import {
  LayoutDashboard,
  Newspaper,
  Trophy,
  MessageSquare,
  Settings,
  Sun,
  Moon,
  Flag,
  type LucideIcon,
} from 'lucide-react'
import { useTheme } from '../lib/theme'

interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  end?: boolean
}

const NAV_ITEMS: readonly NavItem[] = [
  { to: '/',        label: 'Overview',    icon: LayoutDashboard, end: true },
  { to: '/news',    label: 'News',        icon: Newspaper },
  { to: '/races',   label: 'Races',       icon: Trophy },
  { to: '/ask',     label: 'Ask Paddock', icon: MessageSquare },
  { to: '/settings',label: 'Settings',    icon: Settings },
]

export function NavIsland() {
  const { theme, toggle } = useTheme()
  const location = useLocation()

  return (
    <header className="fixed top-0 left-0 right-0 z-50 flex justify-center pt-3 px-4">
      <nav
        aria-label="Main navigation"
        style={{
          background: 'rgba(20, 20, 24, 0.80)',
          backdropFilter: 'blur(12px)',
          WebkitBackdropFilter: 'blur(12px)',
          border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-lg)',
          height: '48px',
        }}
        className="flex items-center gap-1 px-2 w-full max-w-3xl"
      >
        {/* Wordmark */}
        <NavLink
          to="/"
          className="flex items-center gap-1.5 px-2 mr-1 text-[var(--color-text-primary)] no-underline"
          aria-label="Your Paddock home"
        >
          <Flag size={16} style={{ color: 'var(--color-accent)' }} aria-hidden />
          <span
            className="hidden sm:block font-bold tracking-wider text-xs uppercase"
            style={{ letterSpacing: '0.1em' }}
          >
            Your Paddock
          </span>
        </NavLink>

        {/* Divider */}
        <div
          className="hidden sm:block self-stretch w-px my-2"
          style={{ background: 'var(--color-border)' }}
          aria-hidden
        />

        {/* Nav links */}
        <div className="flex items-center gap-0.5 flex-1" role="list">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => {
            const isActive = end
              ? location.pathname === to
              : location.pathname.startsWith(to)
            return (
              <NavLink
                key={to}
                to={to}
                end={end}
                role="listitem"
                className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition-colors duration-150 no-underline"
                style={{
                  color: isActive
                    ? 'var(--color-text-primary)'
                    : 'var(--color-text-secondary)',
                  background: isActive
                    ? 'rgba(225, 6, 0, 0.10)'
                    : 'transparent',
                  borderBottom: isActive
                    ? '2px solid var(--color-accent)'
                    : '2px solid transparent',
                }}
                aria-current={isActive ? 'page' : undefined}
              >
                <Icon size={14} aria-hidden />
                <span className="hidden md:inline">{label}</span>
              </NavLink>
            )
          })}
        </div>

        {/* Theme toggle */}
        <button
          onClick={toggle}
          aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
          className="flex items-center justify-center w-8 h-8 rounded-lg transition-colors duration-150 cursor-pointer"
          style={{
            color: 'var(--color-text-secondary)',
            background: 'transparent',
            border: 'none',
          }}
          onMouseEnter={e => {
            ;(e.currentTarget as HTMLButtonElement).style.color =
              'var(--color-text-primary)'
            ;(e.currentTarget as HTMLButtonElement).style.background =
              'var(--color-surface-raised)'
          }}
          onMouseLeave={e => {
            ;(e.currentTarget as HTMLButtonElement).style.color =
              'var(--color-text-secondary)'
            ;(e.currentTarget as HTMLButtonElement).style.background = 'transparent'
          }}
        >
          {theme === 'dark' ? <Sun size={15} aria-hidden /> : <Moon size={15} aria-hidden />}
        </button>
      </nav>
    </header>
  )
}
