import * as Sentry from '@sentry/react'

const DSN = import.meta.env.VITE_SENTRY_DSN as string | undefined
const RELEASE = (import.meta.env.VITE_SENTRY_RELEASE as string | undefined) || 'your-paddock@0.1.0'

function scrub(event: Sentry.ErrorEvent): Sentry.ErrorEvent {
  if (event.request) {
    delete event.request.cookies
    delete event.request.data
    const headers = event.request.headers
    if (headers) {
      for (const key of Object.keys(headers)) {
        if (/authorization|cookie|token|key|secret/i.test(key)) headers[key] = '[redacted]'
      }
    }
  }
  return event
}

export function initSentry(): void {
  if (!DSN) return
  Sentry.init({
    dsn: DSN,
    environment: import.meta.env.MODE,
    release: RELEASE,
    tracesSampleRate: 0,
    dataCollection: {
      userInfo: false,
      cookies: false,
      httpHeaders: false,
      httpBodies: [],
      urlQueryParams: false,
      graphQL: { document: false, variables: false },
      genAI: { inputs: false, outputs: false },
    },
    beforeSend: scrub,
  })
}

export function captureFrontendTestError(): string | undefined {
  const eventId = Sentry.captureException(new Error('Your Paddock frontend connectivity check'))
  return eventId || undefined
}
