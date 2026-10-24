/* eslint-disable react-refresh/only-export-components */
import React, { createContext, useContext, useState, useMemo } from 'react'
import { STORAGE_KEY, POPULAR_TIMEZONES } from './timezone-constants'

export { POPULAR_TIMEZONES }

export interface TimezoneContextValue {
  timezone: string
  effectiveTimezone: string
  setTimezone: (tz: string) => void
  detectedTimezone: string
  formatDate: (dateStr: string) => string
  formatTime: (isoStr: string) => string
  formatDateTime: (isoStr: string) => string
  formatSessionName: (type: string) => string
  getRelativeTime: (isoStr: string) => { text: string; isPast: boolean; isLive: boolean }
}

const TimezoneContext = createContext<TimezoneContextValue | null>(null)

export function TimezoneProvider({ children }: { children: React.ReactNode }) {
  const detectedTimezone = useMemo(() => {
    try {
      return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
    } catch {
      return 'UTC'
    }
  }, [])

  const [timezone, setTimezoneState] = useState<string>(() => {
    try {
      return localStorage.getItem(STORAGE_KEY) || 'local'
    } catch {
      return 'local'
    }
  })

  const effectiveTimezone = timezone === 'local' ? detectedTimezone : timezone

  const setTimezone = (tz: string) => {
    setTimezoneState(tz)
    try {
      localStorage.setItem(STORAGE_KEY, tz)
    } catch {
      // Storage access may be restricted
    }
  }

  const formatDate = (dateStr: string) => {
    try {
      const d = new Date(dateStr)
      if (isNaN(d.getTime())) return dateStr
      return new Intl.DateTimeFormat('en-GB', {
        timeZone: effectiveTimezone,
        weekday: 'short',
        day: 'numeric',
        month: 'short',
        year: 'numeric',
      }).format(d)
    } catch {
      return dateStr
    }
  }

  const formatTime = (isoStr: string) => {
    try {
      const d = new Date(isoStr)
      if (isNaN(d.getTime())) return 'TBA'
      return new Intl.DateTimeFormat('en-GB', {
        timeZone: effectiveTimezone,
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      }).format(d)
    } catch {
      return 'TBA'
    }
  }

  const formatDateTime = (isoStr: string) => {
    try {
      const d = new Date(isoStr)
      if (isNaN(d.getTime())) return 'Time not published'
      return new Intl.DateTimeFormat('en-GB', {
        timeZone: effectiveTimezone,
        weekday: 'short',
        day: 'numeric',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      }).format(d)
    } catch {
      return 'Time not published'
    }
  }

  const formatSessionName = (type: string) => {
    switch (type.toLowerCase()) {
      case 'fp1':
        return 'Practice 1'
      case 'fp2':
        return 'Practice 2'
      case 'fp3':
        return 'Practice 3'
      case 'qualifying':
        return 'Qualifying'
      case 'sprint_qualifying':
        return 'Sprint Qualifying'
      case 'sprint':
        return 'Sprint'
      case 'race':
        return 'Grand Prix Race'
      default:
        return type.toUpperCase()
    }
  }

  const getRelativeTime = (isoStr: string) => {
    try {
      const target = new Date(isoStr).getTime()
      if (isNaN(target)) return { text: 'TBA', isPast: false, isLive: false }
      const now = Date.now()
      const diffMs = target - now
      const diffHrs = diffMs / (1000 * 60 * 60)
      const diffDays = Math.round(diffMs / (1000 * 60 * 60 * 24))

      if (diffHrs < 0 && diffHrs > -2.5) {
        return { text: 'Track Action Live', isPast: false, isLive: true }
      }
      if (diffMs < 0) {
        return { text: 'Completed', isPast: true, isLive: false }
      }
      if (diffHrs < 1) {
        const mins = Math.max(1, Math.round(diffMs / (1000 * 60)))
        return { text: `Starts in ${mins}m`, isPast: false, isLive: false }
      }
      if (diffHrs < 24) {
        return { text: `Starts in ${Math.round(diffHrs)}h`, isPast: false, isLive: false }
      }
      if (diffDays === 1) {
        return { text: 'Starts tomorrow', isPast: false, isLive: false }
      }
      return { text: `In ${diffDays} days`, isPast: false, isLive: false }
    } catch {
      return { text: 'Upcoming', isPast: false, isLive: false }
    }
  }

  return (
    <TimezoneContext.Provider
      value={{
        timezone,
        effectiveTimezone,
        setTimezone,
        detectedTimezone,
        formatDate,
        formatTime,
        formatDateTime,
        formatSessionName,
        getRelativeTime,
      }}
    >
      {children}
    </TimezoneContext.Provider>
  )
}

export function useTimezone() {
  const ctx = useContext(TimezoneContext)
  if (!ctx) throw new Error('useTimezone must be used within a TimezoneProvider')
  return ctx
}
