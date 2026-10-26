/** Followed names and briefing categories. Stored in this browser only. */

const KEY = 'your-paddock-watchlist'

export interface Watchlist {
  drivers: string[]
  constructors: string[]
  categories: string[]
}

export const STORY_CATEGORIES = [
  'technical',
  'team_driver',
  'fia_regulation',
  'race_weekend',
  'result',
  'other',
] as const

const EMPTY: Watchlist = { drivers: [], constructors: [], categories: [] }

export function readWatchlist(): Watchlist {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return EMPTY
    const parsed = JSON.parse(raw) as Partial<Watchlist>
    return {
      drivers: Array.isArray(parsed.drivers) ? parsed.drivers.filter(item => typeof item === 'string') : [],
      constructors: Array.isArray(parsed.constructors) ? parsed.constructors.filter(item => typeof item === 'string') : [],
      categories: Array.isArray(parsed.categories) ? parsed.categories.filter(item => typeof item === 'string') : [],
    }
  } catch {
    return EMPTY
  }
}

export function writeWatchlist(value: Watchlist): void {
  localStorage.setItem(KEY, JSON.stringify(value))
}

export function watchlistQuery(value: Watchlist = readWatchlist()): string {
  const params = new URLSearchParams()
  if (value.drivers.length) params.set('drivers', value.drivers.join(','))
  if (value.constructors.length) params.set('constructors', value.constructors.join(','))
  if (value.categories.length) params.set('categories', value.categories.join(','))
  const text = params.toString()
  return text ? `?${text}` : ''
}
