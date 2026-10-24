import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { ThemeProvider } from './lib/theme'
import { NavIsland } from './components/NavIsland'
import OverviewPage from './pages/OverviewPage'
import NewsPage from './pages/NewsPage'
import RacesPage from './pages/RacesPage'
import StoryDetailPage from './pages/StoryDetailPage'
import AskPage from './pages/AskPage'
import SettingsPage from './pages/SettingsPage'
import NotFoundPage from './pages/NotFoundPage'

export default function App() {
  return (
    <ThemeProvider>
      <BrowserRouter>
        <NavIsland />
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/news" element={<NewsPage />} />
          <Route path="/story/:storyId" element={<StoryDetailPage />} />
          <Route path="/races" element={<RacesPage />} />
          <Route path="/ask" element={<AskPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </BrowserRouter>
    </ThemeProvider>
  )
}
