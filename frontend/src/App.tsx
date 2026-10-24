import { BrowserRouter, Navigate, Routes, Route, useParams } from 'react-router-dom'
import { ThemeProvider } from './lib/theme'
import { TimezoneProvider } from './lib/timezone'
import { NavIsland } from './components/NavIsland'
import OverviewPage from './pages/OverviewPage'
import NewsPage from './pages/NewsPage'
import RacesPage from './pages/RacesPage'
import StoryDetailPage from './pages/StoryDetailPage'
import AskPage from './pages/AskPage'
import SettingsPage from './pages/SettingsPage'
import NotFoundPage from './pages/NotFoundPage'

function LegacyStoryRedirect() {
  const { storyId } = useParams()
  return <Navigate to={`/stories/${storyId}`} replace />
}

export default function App() {
  return (
    <ThemeProvider>
      <TimezoneProvider>
        <BrowserRouter>
          <NavIsland />
          <Routes>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/news" element={<NewsPage />} />
            <Route path="/stories/:storyId" element={<StoryDetailPage />} />
            <Route path="/story/:storyId" element={<LegacyStoryRedirect />} />
            <Route path="/races" element={<RacesPage />} />
            <Route path="/races/:raceId" element={<RacesPage />} />
            <Route path="/ask" element={<AskPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </BrowserRouter>
      </TimezoneProvider>
    </ThemeProvider>
  )
}
