import { lazy, Suspense, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { HomePage } from './home/HomePage'
import { pageHref, readAppPage, type AppPage } from './routes'
import './styles.css'

const PlannerWorkspace = lazy(() => import('./PlannerWorkspace'))
const TravelAgentPage = lazy(() => import('./travel-agent/TravelAgentPage'))

function currentPage() {
  return readAppPage(location.pathname, location.search)
}

function App() {
  const [page, setPage] = useState(currentPage)

  useEffect(() => {
    const restoreLocation = () => setPage(currentPage())
    window.addEventListener('popstate', restoreLocation)
    return () => window.removeEventListener('popstate', restoreLocation)
  }, [])

  useEffect(() => {
    const title =
      page.name === 'home' ? '旅行规划' : page.name === 'travel-agent' ? '旅行助手' : '行程'
    document.title = `${title} · 行间`
  }, [page.name])

  function navigate(next: AppPage) {
    const href = pageHref(next)
    if (href !== location.pathname + location.search) history.pushState(null, '', href)
    setPage(next)
    window.scrollTo({ top: 0 })
  }

  if (page.name === 'home') return <HomePage onNavigate={navigate} />

  return (
    <Suspense
      fallback={
        <main className="route-loading" role="status">
          正在加载{page.name === 'travel-agent' ? '旅行助手' : '行程'}
        </main>
      }
    >
      {page.name === 'travel-agent' ? (
        <TravelAgentPage page={page} onNavigate={navigate} />
      ) : (
        <PlannerWorkspace page={page} onNavigate={navigate} />
      )}
    </Suspense>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
