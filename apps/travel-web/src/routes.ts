export type WorkspacePage =
  | { name: 'create' }
  | { name: 'recent' }
  | { name: 'trip'; tripId: string }
  | { name: 'evaluations' }
  | { name: 'logs' }
  | { name: 'settings' }

export type TravelAgentRoute = {
  name: 'travel-agent'
  sessionId?: string
  view?: 'model' | 'agent' | 'process'
}
export type AppPage = WorkspacePage | { name: 'home' } | TravelAgentRoute
export type AppNavigate = (page: AppPage) => void

const homePath = '/'
const plannerPath = '/planner'
const assistantPath = '/travel-agent'

export function readAppPage(pathname: string, search: string): AppPage {
  const path = pathname === '/' ? pathname : pathname.replace(/\/$/, '')
  if (path === assistantPath) {
    const params = new URLSearchParams(search)
    const sessionId = params.get('session')
    const view = params.get('view')
    return {
      name: 'travel-agent',
      ...(sessionId ? { sessionId } : {}),
      ...(view === 'model' || view === 'agent' || view === 'process' ? { view } : {}),
    }
  }
  if (path !== homePath && path !== plannerPath) return { name: 'home' }

  // 原工作台分享链接从首页的查询参数读取，新入口统一使用 /planner。
  const params = new URLSearchParams(search)
  const tripId = params.get('trip')
  if (tripId) return { name: 'trip', tripId }
  const view = params.get('view')
  if (view === 'trips') return { name: 'recent' }
  if (view === 'evaluations' || view === 'logs' || view === 'settings') return { name: view }
  return path === plannerPath ? { name: 'create' } : { name: 'home' }
}

export function pageHref(page: AppPage): string {
  switch (page.name) {
    case 'home':
      return homePath
    case 'travel-agent': {
      const params = new URLSearchParams()
      if (page.view) params.set('view', page.view)
      if (page.sessionId) params.set('session', page.sessionId)
      return params.size ? `${assistantPath}?${params}` : assistantPath
    }
    case 'create':
      return plannerPath
    case 'trip':
      return `${plannerPath}?${new URLSearchParams({ trip: page.tripId })}`
    case 'recent':
      return `${plannerPath}?view=trips`
    case 'evaluations':
    case 'logs':
    case 'settings':
      return `${plannerPath}?view=${page.name}`
  }
}
