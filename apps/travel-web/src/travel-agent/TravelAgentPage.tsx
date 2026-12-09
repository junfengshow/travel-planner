import { Compass, House, Menu, MessageSquare, Network, Plus, Settings2, Trash2 } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { api, deleteApi } from '../api'
import type { AppNavigate, AppPage, TravelAgentRoute } from '../routes'
import { PageLink } from '../ui/PageLink'
import { ModelSettingsPage } from './ModelSettingsPage'
import type { StreamedExecution } from './process/types'
import { SessionDeleteDialog } from './SessionDeleteDialog'
import {
  deletedSessionId,
  deleteStoredSession,
  isSessionDeleted,
  newSessionId,
  readSessions,
  sessionSnapshot,
  storeSession,
  type ChatSession,
} from './sessions'
import { TravelAgentChat } from './TravelAgentChat'
import type { Capabilities, ConversationMessage } from './types'
import './layout.css'
import './styles.css'
import './itinerary.css'

const AgentDetailsPage = lazy(() => import('./agent-details/AgentDetailsPage'))
const SessionProcess = lazy(() => import('./process/SessionProcess'))

export default function TravelAgentPage({
  page,
  onNavigate,
}: {
  page: TravelAgentRoute
  onNavigate: AppNavigate
}) {
  const [sessions, setSessions] = useState(readSessions)
  const [draftId] = useState(newSessionId)
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null)
  const [settingsRevision, setSettingsRevision] = useState(0)
  const [streamedExecution, setStreamedExecution] = useState<StreamedExecution | null>(null)
  const [storageError, setStorageError] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<ChatSession | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')
  const [navOpen, setNavOpen] = useState(false)
  const menu = useRef<HTMLButtonElement>(null)
  const firstNavLink = useRef<HTMLAnchorElement>(null)
  const deleted = useRef(new Set<string>())
  const sessionId = page.sessionId ?? draftId
  const current = sessions.find((item) => item.id === sessionId)
  const showingProcess = page.view === 'process'
  const activeSessionDeleted = deleted.current.has(sessionId) || isSessionDeleted(sessionId)
  const currentExecution =
    streamedExecution?.run.session_id === sessionId ? streamedExecution : null

  useEffect(() => {
    let active = true
    api<Capabilities>('/travel-agent/capabilities')
      .then((result) => {
        if (active) setCapabilities(result)
      })
      .catch(() => undefined)
    return () => {
      active = false
    }
  }, [settingsRevision])

  useEffect(() => {
    if (navOpen) firstNavLink.current?.focus()
  }, [navOpen])

  const saveSession = useCallback((id: string, messages: ConversationMessage[]) => {
    if (deleted.current.has(id) || isSessionDeleted(id)) return
    const session = sessionSnapshot(id, messages)
    setStorageError(storeSession(session) ? '' : '浏览器未能保存会话。')
    setSessions((items) => [session, ...items.filter((item) => item.id !== id)])
  }, [])

  const forgetSession = useCallback((id: string) => {
    deleted.current.add(id)
    setStreamedExecution((execution) => (execution?.run.session_id === id ? null : execution))
    setSessions((items) => items.filter((item) => item.id !== id))
  }, [])

  useEffect(() => {
    function syncDeletion(event: StorageEvent) {
      const id = deletedSessionId(event)
      if (id) forgetSession(id)
    }
    window.addEventListener('storage', syncDeletion)
    return () => window.removeEventListener('storage', syncDeletion)
  }, [forgetSession])

  useEffect(() => {
    if (!activeSessionDeleted) return
    const view = page.view === 'process' ? undefined : page.view
    onNavigate({ name: 'travel-agent', sessionId: newSessionId(), view })
  }, [activeSessionDeleted, onNavigate, page.view])

  async function confirmDelete() {
    if (!deleteTarget || deleting) return
    setDeleting(true)
    setDeleteError('')
    try {
      await deleteApi(`/travel-agent/sessions/${encodeURIComponent(deleteTarget.id)}`)
      // 先禁止旧流保存，再清除本地快照，避免切走时的清理回调恢复会话。
      forgetSession(deleteTarget.id)
      setStorageError(deleteStoredSession(deleteTarget.id) ? '' : '浏览器未能清除聊天记录。')
      setDeleteTarget(null)
    } catch {
      setDeleteError('暂时无法删除会话，请重试。')
    } finally {
      setDeleting(false)
    }
  }

  function closeNavigation() {
    setNavOpen(false)
    menu.current?.focus()
  }

  function navigate(next: AppPage) {
    if (navOpen) closeNavigation()
    onNavigate(next)
  }

  return (
    <div
      className="travel-agent-layout"
      onKeyDown={(event) => {
        if (event.key === 'Escape' && navOpen) closeNavigation()
      }}
    >
      <div className="assistant-mobile-bar">
        <button
          ref={menu}
          type="button"
          onClick={() => setNavOpen(!navOpen)}
          aria-label="会话导航"
          aria-expanded={navOpen}
          aria-controls="assistant-sidebar"
        >
          <Menu size={19} aria-hidden="true" />
        </button>
        <PageLink page={{ name: 'home' }} onNavigate={navigate} aria-label="返回首页">
          <House size={18} aria-hidden="true" />
        </PageLink>
      </div>

      <aside
        id="assistant-sidebar"
        className="assistant-sidebar"
        data-open={navOpen}
        aria-label="旅行助手侧栏"
      >
        <PageLink
          ref={firstNavLink}
          page={{ name: 'home' }}
          onNavigate={navigate}
          className="assistant-sidebar-brand"
          aria-label="返回首页"
        >
          <Compass size={19} aria-hidden="true" /> <span>行间</span>{' '}
          <House size={15} aria-hidden="true" />
        </PageLink>
        <button
          className="assistant-new-session"
          type="button"
          onClick={() => navigate({ name: 'travel-agent', sessionId: newSessionId() })}
        >
          <Plus size={18} aria-hidden="true" /> 新建对话
        </button>
        <nav className="assistant-sessions" aria-labelledby="assistant-session-title">
          <h2 id="assistant-session-title">会话列表</h2>
          {sessions.length ? (
            <ul>
              {sessions.map((item) => (
                <li className="assistant-session-row" key={item.id}>
                  <PageLink
                    page={{ name: 'travel-agent', sessionId: item.id }}
                    onNavigate={navigate}
                    className="assistant-nav-link"
                    aria-current={
                      (!page.view || showingProcess) && sessionId === item.id ? 'page' : undefined
                    }
                    title={item.title}
                  >
                    <MessageSquare size={15} aria-hidden="true" /> <span>{item.title}</span>
                  </PageLink>
                  <button
                    className="assistant-session-delete"
                    type="button"
                    title="删除会话"
                    aria-label={`删除会话 ${item.title}`}
                    onClick={() => {
                      setDeleteError('')
                      setDeleteTarget(item)
                    }}
                  >
                    <Trash2 size={15} aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p>暂无会话</p>
          )}
          {storageError && <p role="alert">{storageError}</p>}
        </nav>
        <nav className="assistant-utility-links" aria-label="旅行助手配置">
          <PageLink
            page={{ name: 'travel-agent', view: 'model', sessionId }}
            onNavigate={navigate}
            className="assistant-nav-link"
            aria-current={page.view === 'model' ? 'page' : undefined}
          >
            <Settings2 size={15} aria-hidden="true" /> 模型配置
          </PageLink>
          <PageLink
            page={{ name: 'travel-agent', view: 'agent', sessionId }}
            onNavigate={navigate}
            className="assistant-nav-link"
            aria-current={page.view === 'agent' ? 'page' : undefined}
          >
            <Network size={15} aria-hidden="true" /> Agent 详情
          </PageLink>
        </nav>
      </aside>
      {navOpen && (
        <button
          className="assistant-nav-backdrop"
          type="button"
          onClick={closeNavigation}
          aria-label="关闭会话导航"
        />
      )}
      {deleteTarget && (
        <SessionDeleteDialog
          title={deleteTarget.title}
          pending={deleting}
          error={deleteError}
          onCancel={() => setDeleteTarget(null)}
          onDelete={() => void confirmDelete()}
        />
      )}

      <main className="assistant-main">
        {page.view === 'model' ? (
          <ModelSettingsPage onSave={() => setSettingsRevision((value) => value + 1)} />
        ) : page.view === 'agent' ? (
          <Suspense fallback={<p role="status">正在加载 Agent 详情</p>}>
            <AgentDetailsPage />
          </Suspense>
        ) : (
          <section
            className="travel-agent-page assistant-session-page"
            aria-labelledby="agent-chat-title"
          >
            <header className="chat-header">
              <span className="chat-avatar" aria-hidden="true">
                <Compass />
              </span>
              <div className="assistant-session-heading">
                <h1 id="agent-chat-title">旅行助手</h1>
                {capabilities && (
                  <p>
                    <span className="status-dot" />
                    {capabilities.modelEnabled
                      ? 'AI 规划'
                      : `本地规划 · ${capabilities.localDestinations.join('、')}`}
                  </p>
                )}
              </div>
              <nav className="assistant-session-tabs" aria-label="会话视图">
                <PageLink
                  page={{ name: 'travel-agent', sessionId }}
                  onNavigate={navigate}
                  aria-current={!showingProcess ? 'page' : undefined}
                >
                  对话
                </PageLink>
                <PageLink
                  page={{ name: 'travel-agent', sessionId, view: 'process' }}
                  onNavigate={navigate}
                  aria-current={showingProcess ? 'page' : undefined}
                >
                  执行过程
                </PageLink>
              </nav>
            </header>
            <div className="assistant-session-panel" hidden={showingProcess}>
              <TravelAgentChat
                key={sessionId}
                sessionId={sessionId}
                initialMessages={current?.messages ?? []}
                capabilities={capabilities}
                visible={!showingProcess}
                onStart={(id) => {
                  if (!page.sessionId) navigate({ name: 'travel-agent', sessionId: id })
                }}
                onExecution={(execution) => {
                  if (!deleted.current.has(execution.run.session_id))
                    setStreamedExecution(execution)
                }}
                onSave={saveSession}
              />
            </div>
            {showingProcess && (
              <div className="assistant-session-panel">
                <Suspense fallback={<p role="status">正在加载执行过程</p>}>
                  <SessionProcess
                    key={sessionId}
                    sessionId={sessionId}
                    execution={currentExecution}
                  />
                </Suspense>
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  )
}
