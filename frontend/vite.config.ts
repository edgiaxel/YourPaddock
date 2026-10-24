import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { sentryVitePlugin } from '@sentry/vite-plugin'
import { defineConfig } from 'vite'

const sentryAuthToken = process.env.SENTRY_AUTH_TOKEN
const sentryOrg = process.env.SENTRY_ORG
const sentryProject = process.env.SENTRY_PROJECT

export default defineConfig({
  build: {
    sourcemap: sentryAuthToken && sentryOrg && sentryProject ? 'hidden' : false,
  },
  plugins: [
    react(),
    tailwindcss(),
    ...(sentryAuthToken && sentryOrg && sentryProject
      ? [sentryVitePlugin({
          org: sentryOrg,
          project: sentryProject,
          authToken: sentryAuthToken,
          release: { name: process.env.VITE_SENTRY_RELEASE || 'your-paddock@0.1.0' },
          sourcemaps: { filesToDeleteAfterUpload: ['./dist/**/*.map'] },
        })]
      : []),
  ],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
