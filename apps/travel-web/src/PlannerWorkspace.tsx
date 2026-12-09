import { Pending } from './ui/Pending'
import { Alert, ConfigProvider } from 'antd'
import zhCN from 'antd/es/locale/zh_CN'
import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import './itinerary.css'
import { AdminShell, WorkspaceLink } from './admin/AdminShell'
import { antdTheme } from './admin/theme'
import { ApiError, api, draftPayload } from './api'
import type { ExecutionTarget } from './logs/agent/types'
import type { AppNavigate, WorkspacePage } from './routes'
import { demoDraft } from './trips/demoDraft'
import { persistRecentTrips, readRecentTrips, rememberTrip } from './trips/recent'
import type { Adjustment, Draft, Health, HistoryEntry, Intake, Options, Version } from './types'

// 下拉控件只随新建行程页加载，查看已有行程时无需加载表单组件。
const TripPlannerPage = lazy(() => import('./trips/TripPlannerPage'))
const Itinerary = lazy(() =>
  import('./Itinerary').then(({ Itinerary }) => ({ default: Itinerary })),
)
const RecentTrips = lazy(() =>
  import('./trips/RecentTrips').then(({ RecentTrips }) => ({ default: RecentTrips })),
)
const SettingsPage = lazy(() => import('./settings/SettingsPage'))
const EvaluationPage = lazy(() => import('./evaluations/EvaluationPage'))
const LogsPage = lazy(() => import('./logs/LogsPage'))
const ExecutionDrawer = lazy(() => import('./logs/agent/ExecutionDrawer'))

export default function PlannerWorkspace({
  page,
  onNavigate,
}: {
  page: WorkspacePage
  onNavigate: AppNavigate
}) {
  const pageRef = useRef<WorkspacePage | null>(page)
  const [draft, setDraft] = useState<Draft>(() => demoDraft())
  const [options, setOptions] = useState<Options | null>(null)
  const [health, setHealth] = useState<Health | null>()
  const [intake, setIntake] = useState<Intake | null>(null)
  const [version, setVersion] = useState<Version | null>(null)
  const [head, setHead] = useState<Version | null>(null)
  const [versions, setVersions] = useState<{ tripId: string; entries: HistoryEntry[] }>()
  const [recentTrips, setRecentTrips] = useState(readRecentTrips)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [tripError, setTripError] = useState<{ tripId: string; message: string }>()
  const [executionTarget, setExecutionTarget] = useState<ExecutionTarget | null>(null)
  const autoRefresh = useRef(new Set<string>())

  const tripId = page.name === 'trip' ? page.tripId : null
  const currentVersion = version?.trip_id === tripId ? version : null
  const currentHead = head?.trip_id === tripId ? head : null

  function recordTrip(next: Version) {
    setRecentTrips((trips) => rememberTrip(trips, next))
  }

  function showTrip(next: Version) {
    setVersion(next)
    setHead(next)
    recordTrip(next)
  }

  function navigate(next: WorkspacePage) {
    pageRef.current = next
    if (next.name === 'trip' && next.tripId === head?.trip_id) setVersion(head)
    onNavigate(next)
  }

  useLayoutEffect(() => {
    pageRef.current = page
    setError('')
    setTripError(undefined)
    setExecutionTarget(null)
    return () => {
      pageRef.current = null
    }
  }, [page])

  useEffect(() => {
    api<Options>('/options')
      .then(setOptions)
      .catch(() => setError('无法连接规划服务。请确认后端已启动。'))
    api<Health>('/health')
      .then(setHealth)
      .catch(() => setHealth(null))
  }, [])

  useEffect(() => {
    persistRecentTrips(recentTrips)
  }, [recentTrips])

  useEffect(() => {
    if (!tripId || currentHead) return
    let active = true
    // 从列表或旧链接打开行程时，只有当前页面可以接收异步请求的结果。
    api<Version>(`/trips/${encodeURIComponent(tripId)}`)
      .then((next) => {
        if (active && isViewingTrip(tripId)) showTrip(next)
      })
      .catch((failure: Error) => {
        if (active && isViewingTrip(tripId)) setTripError({ tripId, message: failure.message })
      })
    return () => {
      active = false
    }
  }, [tripId, currentHead?.trip_id])

  useEffect(() => {
    if (!currentHead) return
    const current = currentHead
    let active = true
    api<HistoryEntry[]>(`/trips/${current.trip_id}/versions`)
      .then((entries) => {
        if (active) setVersions({ tripId: current.trip_id, entries })
      })
      .catch(() => {
        if (!active) return
        setVersions({
          tripId: current.trip_id,
          entries: [
            {
              number: current.number,
              reason: current.reason,
              created_at: current.created_at,
              total_minor: current.plan.total_minor,
              status: current.plan.status,
              price_delta_minor: current.price_delta_minor,
            },
          ],
        })
      })
    return () => {
      active = false
    }
  }, [currentHead])

  useEffect(() => {
    if (!currentVersion || currentVersion.number !== currentHead?.number || busy) return
    const current = currentVersion
    function check() {
      const expired = current.plan.costs.filter(
        (cost) => cost.quote.expires_at && Date.parse(cost.quote.expires_at) <= Date.now(),
      )
      const keys = expired.map((cost) => `${current.trip_id}/${cost.id}/${cost.quote.expires_at}`)
      if (!keys.some((key) => !autoRefresh.current.has(key))) return
      keys.forEach((key) => autoRefresh.current.add(key))
      void mutate('refresh', { retry_failed: false }, '报价过期，正在重新查询')
    }
    const timer = window.setInterval(check, 15000)
    check()
    return () => window.clearInterval(timer)
  }, [currentVersion, currentHead, busy])

  function changeDraft(next: Draft) {
    setDraft(next)
    setIntake(null)
    setError('')
  }

  async function review() {
    setBusy('正在检查约束')
    setError('')
    try {
      const result = await api<Intake>('/requirements', draftPayload(draft))
      setIntake(result)
      if (result.requirements && pageRef.current?.name === 'create') {
        window.requestAnimationFrame(() =>
          document.querySelector<HTMLButtonElement>('.confirmation button')?.focus(),
        )
      }
    } catch (failure) {
      if (pageRef.current?.name === 'create') setError((failure as Error).message)
    } finally {
      setBusy('')
    }
  }

  async function generate() {
    setBusy('Agent 正在生成行程')
    setError('')
    try {
      const result = await api<Version | Intake>('/trips', draftPayload(draft))
      if ('trip_id' in result) {
        if (pageRef.current?.name === 'create') {
          showTrip(result)
          navigate({ name: 'trip', tripId: result.trip_id })
        } else recordTrip(result)
      } else setIntake(result)
    } catch (failure) {
      if (pageRef.current?.name === 'create') setError((failure as Error).message)
    } finally {
      setBusy('')
    }
  }

  function isViewingTrip(id: string) {
    return pageRef.current?.name === 'trip' && pageRef.current.tripId === id
  }

  async function mutate(action: string, payload: object, message: string) {
    if (!currentVersion || currentVersion.number !== currentHead?.number) return
    const id = currentVersion.trip_id
    setBusy(message)
    setError('')
    try {
      const next = await api<Version>(`/trips/${id}/${action}`, {
        base_version: currentVersion.number,
        ...payload,
      })
      if (isViewingTrip(id)) showTrip(next)
      else recordTrip(next)
    } catch (failure) {
      if (isViewingTrip(id)) setError((failure as Error).message)
      if (failure instanceof ApiError && failure.status === 409) {
        try {
          const next = await api<Version>(`/trips/${id}`)
          if (isViewingTrip(id)) showTrip(next)
        } catch {
          // 保留当前版本和本次操作的提示。
        }
      }
    } finally {
      setBusy('')
    }
  }

  async function loadHistory(number: number) {
    if (!currentHead || busy) return
    const id = currentHead.trip_id
    setError('')
    if (number === currentHead.number) {
      setVersion(currentHead)
      return
    }
    setBusy('正在读取历史版本')
    try {
      const selected = await api<Version>(`/trips/${id}/versions/${number}`)
      if (isViewingTrip(id)) setVersion(selected)
    } catch (failure) {
      if (isViewingTrip(id)) setError((failure as Error).message)
    } finally {
      setBusy('')
    }
  }

  function renderPage() {
    if (page.name === 'create') {
      return (
        <Suspense fallback={<Pending className="mt-3">正在加载行程表单</Pending>}>
          <TripPlannerPage
            draft={draft}
            options={options}
            intake={intake}
            busy={busy}
            error={error}
            onChange={changeDraft}
            onReview={() => void review()}
            onGenerate={() => void generate()}
          />
        </Suspense>
      )
    }
    if (page.name === 'recent') {
      return (
        <Suspense fallback={<Pending className="mt-3">正在加载行程列表</Pending>}>
          <RecentTrips
            trips={recentTrips}
            onNavigate={navigate}
            onExecution={(tripId) => setExecutionTarget({ tripId })}
          />
        </Suspense>
      )
    }
    if (page.name === 'settings') {
      return (
        <Suspense fallback={<Pending className="mt-3">正在加载配置</Pending>}>
          <SettingsPage />
        </Suspense>
      )
    }
    if (page.name === 'evaluations') {
      return (
        <Suspense fallback={<Pending className="mt-3">正在加载评测集</Pending>}>
          <EvaluationPage onNavigate={navigate} />
        </Suspense>
      )
    }
    if (page.name === 'logs') {
      return (
        <Suspense fallback={<Pending className="mt-3">正在加载运行日志</Pending>}>
          <LogsPage onNavigate={navigate} />
        </Suspense>
      )
    }
    if (!currentVersion || !currentHead) {
      const message = tripError?.tripId === page.tripId ? tripError.message : null
      return (
        <div>
          <div className="page-heading">
            <h1>行程详情</h1>
          </div>
          <div className="panel sidebar-panel">
            {message ? (
              <>
                <Alert type="error" showIcon title={message} className="mt-3" />
                <WorkspaceLink buttonType="link" page={{ name: 'recent' }} onNavigate={navigate}>
                  <ArrowLeft size={16} /> 返回行程列表
                </WorkspaceLink>
              </>
            ) : (
              <Pending className="mt-3">正在读取行程</Pending>
            )}
          </div>
        </div>
      )
    }
    return (
      <Suspense fallback={<Pending className="mt-3">正在加载行程详情</Pending>}>
        <Itinerary
          key={currentVersion.trip_id}
          version={currentVersion}
          head={currentHead.number}
          history={versions?.tripId === currentVersion.trip_id ? versions.entries : []}
          busy={busy}
          error={error}
          onBack={() => navigate({ name: 'recent' })}
          onExecution={() =>
            setExecutionTarget({ tripId: currentVersion.trip_id, version: currentVersion.number })
          }
          onHistory={loadHistory}
          onLock={(item_id, locked) =>
            void mutate('lock', { item_id, locked }, locked ? '正在锁定项目' : '正在解锁项目')
          }
          onEdit={(text: string) => void mutate('edit', { text }, '正在局部重排并校验')}
          onSelect={(adjustment: Adjustment) =>
            void mutate('edit', { adjustment }, '正在替换并校验')
          }
          onRefresh={() => void mutate('refresh', { retry_failed: true }, '正在重查缺失报价')}
        />
      </Suspense>
    )
  }

  return (
    <ConfigProvider locale={zhCN} theme={antdTheme}>
      <AdminShell
        page={page}
        onNavigate={navigate}
        onHome={() => {
          pageRef.current = null
          onNavigate({ name: 'home' })
        }}
        health={health}
      >
        {renderPage()}
        {executionTarget && (
          <Suspense fallback={<Pending className="mt-3">正在加载执行过程</Pending>}>
            <ExecutionDrawer target={executionTarget} onClose={() => setExecutionTarget(null)} />
          </Suspense>
        )}
      </AdminShell>
    </ConfigProvider>
  )
}
