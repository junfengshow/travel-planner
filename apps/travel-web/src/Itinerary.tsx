import { Pending } from './ui/Pending'
import { Alert, Button, Collapse, Input, Progress, Segmented, Select, Tag, Tooltip } from 'antd'
import { useState, type FormEvent } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  CalendarDays,
  Clock3,
  Footprints,
  History,
  Hotel,
  Layers3,
  ListTree,
  Lock,
  MapPin,
  Plane,
  RefreshCw,
  Route,
  Send,
  ShieldCheck,
  Sparkles,
  Ticket,
  Unlock,
  Wallet,
  X,
} from 'lucide-react'
import { dateInfo, shortDate, signed, timeOf, yuan } from './api'
import { PlanStatus } from './trips/PlanStatus'
import type { Adjustment, Day, HistoryEntry, Quote, Scope, TripEvent, Version } from './types'
import { Disclosure } from './ui/Disclosure'

const sourceLabels: Record<Quote['status'], string> = {
  demo: '模拟数据',
  estimated: '估算',
  live: '已查报价',
  pending: '待确认',
  confirmed: '已订金额',
}
const scopes: Record<Scope, string> = {
  transport: '跨城交通',
  stay: '住宿',
  activity: '景点与活动',
  route: '市内路线',
}
const stages: Record<string, string> = { ...scopes, itinerary: '编排行程', check: '规则检查' }
const categories = { ...scopes, meals: '餐饮预留' }
const changeNames: Record<string, string> = {
  added: '新增',
  removed: '移除',
  schedule: '时间/路线',
  price: '费用',
  details: '安排',
  lock: '锁定',
}

function quoteState(quote: Quote) {
  if (
    (quote.expires_at && Date.parse(quote.expires_at) <= Date.now()) ||
    (quote.status === 'live' && !quote.expires_at)
  )
    return '待确认'
  return sourceLabels[quote.status]
}
function money(quote: Quote) {
  if (quote.amount_minor === null) return '待确认'
  return quote.currency === 'CNY'
    ? yuan(quote.amount_minor)
    : `${quote.currency} ${(quote.amount_minor / 100).toFixed(2)}`
}
function Source({ quote }: { quote: Quote }) {
  return (
    <Tooltip
      title={`${quote.source} · 查询 ${timeOf(quote.queried_at)}${quote.expires_at ? ` · 有效至 ${timeOf(quote.expires_at)}` : ''}`}
    >
      <Tag className="m-0">{quoteState(quote)}</Tag>
    </Tooltip>
  )
}
function BookingLink({ quote }: { quote: Quote }) {
  if (!quote.booking_url || quoteState(quote) === '待确认' || quote.status === 'confirmed')
    return null
  return (
    <Button
      type="link"
      size="small"
      icon={<ArrowUpRight size={13} />}
      iconPlacement="end"
      href={quote.booking_url}
      target="_blank"
      rel="noopener noreferrer"
    >
      {quote.status === 'demo' ? '平台入口' : '前往预订'}
    </Button>
  )
}
function Timeline({
  day,
  locked,
  disabled,
  onLock,
}: {
  day: Day
  locked: Set<string>
  disabled: boolean
  onLock: (id: string, locked: boolean) => void
}) {
  return (
    <div className="timeline">
      {!day.events.length && <p className="muted">这一天暂无可安排的项目。</p>}
      {day.events.map((event: TripEvent) => {
        const Icon = event.kind === 'activity' ? Ticket : event.kind === 'stay' ? Hotel : Plane
        const isLocked = locked.has(event.item_id)
        const transfer = event.route_before
        return (
          <div key={event.id} className="timeline-stop">
            {transfer && (
              <div className="transfer">
                {transfer.route.mode === '步行' ? <Footprints size={14} /> : <Route size={14} />}
                <span>
                  {transfer.origin.name} → {transfer.destination.name}
                </span>
                <span>
                  {transfer.route.mode} {transfer.route.minutes} 分钟
                  {transfer.buffer_minutes ? ` · 缓冲 ${transfer.buffer_minutes} 分钟` : ''}
                </span>
                <Source quote={transfer.route.quote} />
              </div>
            )}
            <article className="event">
              <div className="event-time">
                <strong>{timeOf(event.start)}</strong>
                {event.end !== event.start && <span>{timeOf(event.end)}</span>}
              </div>
              <div className={`event-icon event-${event.kind}`}>
                <Icon size={16} />
              </div>
              <div className="event-body">
                <h3>{event.name}</h3>
                <p>
                  <MapPin size={13} /> {event.place.name}
                  {event.arrival && ` → ${event.arrival.name}`}
                </p>
                {event.detail && <p>{event.detail}</p>}
                {event.quote && (
                  <div className="event-price">
                    <strong>{money(event.quote)}</strong>
                    <Source quote={event.quote} />
                    <BookingLink quote={event.quote} />
                  </div>
                )}
              </div>
              {(event.quote || isLocked) && (
                <Button
                  type={isLocked ? 'primary' : 'default'}
                  size="small"
                  icon={isLocked ? <Lock size={15} /> : <Unlock size={15} />}
                  title={isLocked ? '解锁项目' : '锁定项目'}
                  aria-pressed={isLocked}
                  aria-label={`${isLocked ? '解锁' : '锁定'} ${event.name}`}
                  disabled={disabled}
                  onClick={() => onLock(event.item_id, !isLocked)}
                />
              )}
            </article>
          </div>
        )
      })}
    </div>
  )
}

function Alternatives({
  version,
  day,
  locked,
  disabled,
  onSelect,
}: {
  version: Version
  day: number
  locked: Set<string>
  disabled: boolean
  onSelect: (adjustment: Adjustment) => void
}) {
  const [scope, setScope] = useState<Adjustment['scope']>('stay')
  const assigned = new Set([
    ...version.plan.legs.map((item) => item.id),
    ...version.plan.activities.map((item) => item.id),
    version.plan.stay?.id,
  ])
  const slotLocks = new Set(version.locks.map((pin) => pin.slot))
  const available = version.pools[scope].filter((item) => !assigned.has(item.id))
  const dayValue = version.plan.days[day - 1]?.date
  const oldActivity = version.plan.days[day - 1]?.events.find(
    (event) => event.kind === 'activity' && !locked.has(event.item_id),
  )
  return (
    <section className="panel alternatives">
      <div className="section-line">
        <h2>
          <Layers3 size={19} /> 备选方案
        </h2>
      </div>
      <div className="my-3 overflow-x-auto">
        <Segmented<Adjustment['scope']>
          aria-label="备选类别"
          size="small"
          value={scope}
          onChange={setScope}
          options={(['stay', 'transport', 'activity'] as const).map((value) => ({
            value,
            label: scopes[value],
          }))}
        />
      </div>
      {!available.length && <p className="muted">当前暂无更多候选。</p>}
      <div className="alternative-grid">
        {available.map((item) => {
          const blocked =
            ('slot' in item && slotLocks.has(item.slot)) ||
            ('room_type' in item && slotLocks.has('stay')) ||
            ('windows' in item &&
              !item.windows.some((window) => window.start.slice(0, 10) === dayValue))
          return (
            <article key={item.id} className="alternative">
              <div className="section-line">
                <h3>{item.name}</h3>
                <Source quote={item.quote} />
              </div>
              {'slot' in item ? (
                <p>
                  {item.departure.name} → {item.arrival.name}
                  <br />
                  {timeOf(item.start)}–{timeOf(item.end)}
                </p>
              ) : 'room_type' in item ? (
                <p>
                  {item.place.area} · {item.room_type} · {item.rooms} 间房
                  <br />
                  {shortDate(item.checkin)}–{shortDate(item.checkout)} ·{' '}
                  {item.tax_included ? '含税' : '税费待确认'} · {item.cancellation}
                </p>
              ) : (
                <p>
                  {item.place.name} · {item.minutes} 分钟
                  <br />
                  {item.reservation}
                </p>
              )}
              <div className="section-line">
                <strong>{money(item.quote)}</strong>
                <div className="alternative-actions">
                  <BookingLink quote={item.quote} />
                  <Button
                    size="small"
                    disabled={disabled || blocked}
                    onClick={() =>
                      onSelect({
                        scope,
                        target_id: item.id,
                        ...(scope === 'activity' ? { day, replace_id: oldActivity?.item_id } : {}),
                      })
                    }
                  >
                    {blocked
                      ? 'windows' in item
                        ? '当日无时段'
                        : '当前已锁定'
                      : scope === 'activity'
                        ? `用于第 ${day} 天`
                        : '选用'}
                  </Button>
                </div>
              </div>
            </article>
          )
        })}
      </div>
    </section>
  )
}

function Costs({ version }: { version: Version }) {
  const { plan, requirements } = version
  const budget = (requirements.budget_yuan ?? 0) * 100
  const percent = Math.min(100, budget ? (plan.total_minor / budget) * 100 : 0)
  return (
    <section className="panel sidebar-panel costs">
      <div className="section-line">
        <h2>费用明细</h2>
        <Wallet size={19} />
      </div>
      <div className="total-amount">{yuan(plan.total_minor)}</div>
      <div className="section-line budget-meta">
        <span>{plan.cost_complete ? '全员总计' : '已知费用'}</span>
        <span>预算 {yuan(budget)}</span>
      </div>
      <Progress
        percent={percent}
        showInfo={false}
        size="small"
        status={plan.budget_gap_minor ? 'exception' : 'normal'}
      />
      {plan.budget_gap_minor > 0 && (
        <p className="error-text">超出预算 {yuan(plan.budget_gap_minor)}</p>
      )}
      <Collapse
        className="mt-2"
        size="small"
        expandIconPlacement="end"
        items={Object.entries(categories).map(([key, label]) => {
          const costs = plan.costs.filter((cost) => cost.category === key)
          const known = costs.filter(
            (cost) => cost.quote.currency === 'CNY' && cost.quote.amount_minor !== null,
          )
          return {
            key,
            label,
            extra: (
              <strong>
                {known.length
                  ? yuan(known.reduce((sum, cost) => sum + (cost.quote.amount_minor ?? 0), 0))
                  : '待确认'}
              </strong>
            ),
            children: costs.map((cost) => (
              <div className="cost-line" key={cost.id}>
                <div>
                  <span>{cost.label}</span>
                  <small>
                    {cost.quote.source} · {timeOf(cost.quote.queried_at)}
                    {cost.quote.expires_at && ` · 有效至 ${timeOf(cost.quote.expires_at)}`}
                  </small>
                  <BookingLink quote={cost.quote} />
                </div>
                <div>
                  <strong>{money(cost.quote)}</strong>
                  <Source quote={cost.quote} />
                </div>
              </div>
            )),
          }
        })}
      />
    </section>
  )
}

function Review({
  version,
  onRefresh,
  disabled,
}: {
  version: Version
  onRefresh: () => void
  disabled: boolean
}) {
  const { plan, attempts } = version
  return (
    <section className="panel sidebar-panel review">
      <div className="section-line">
        <h2>行程检查</h2>
        <ShieldCheck size={19} />
      </div>
      <PlanStatus status={plan.status} />
      {plan.notices.map((notice, index) => (
        <Alert className="mt-2" type="warning" title={notice.message} key={index} />
      ))}
      {plan.issues.length > 0 && (
        <ul className="issue-list">
          {plan.issues.map((issue, index) => (
            <li key={index}>
              <div>
                <span className={issue.severity === 'hard' ? 'issue-hard' : 'issue-warning'}>
                  {issue.severity === 'hard' ? '硬约束' : '体验提示'}
                </span>
                {issue.date && <small>{shortDate(issue.date)}</small>}
              </div>
              <p>{issue.reason}</p>
              {issue.rerun.length > 0 && (
                <small>可重跑 {issue.rerun.map((scope) => scopes[scope]).join('、')}</small>
              )}
              {issue.adjustable.length > 0 && <small>{issue.adjustable.join(' · ')}</small>}
            </li>
          ))}
        </ul>
      )}
      {plan.status !== 'ready' && (
        <Button block onClick={onRefresh} disabled={disabled}>
          <RefreshCw size={15} /> 重查报价和缺失数据
        </Button>
      )}
      {attempts.length > 1 && (
        <Disclosure className="mt-2.5" label={`自动重排 ${attempts.length - 1} 轮`}>
          <ol className="m-0 grid list-none gap-2 p-0 text-[12px] [&_small]:block [&_small]:text-muted">
            {attempts.map((attempt) => (
              <li key={attempt.number}>
                <span>
                  {attempt.number === 0 ? '首次计算' : `第 ${attempt.number} 轮`} ·{' '}
                  {yuan(attempt.plan.total_minor)}
                </span>
                <small>{attempt.stages.map((stage) => stages[stage] ?? stage).join(' → ')}</small>
                {attempt.plan.budget_gap_minor > 0 && (
                  <small>超出 {yuan(attempt.plan.budget_gap_minor)}</small>
                )}
              </li>
            ))}
          </ol>
        </Disclosure>
      )}
    </section>
  )
}

function VersionPanel({
  version,
  head,
  history,
  onHistory,
}: {
  version: Version
  head: number
  history: HistoryEntry[]
  onHistory: (number: number) => void
}) {
  return (
    <section className="panel sidebar-panel history">
      <div className="section-line">
        <h2>修改历史</h2>
        <History size={19} />
      </div>
      <Select<number>
        className="mt-2.5 w-full"
        aria-label="查看行程版本"
        value={version.number}
        labelRender={({ value }) => `当前查看 V${value}`}
        onChange={onHistory}
        options={history.map((entry) => ({
          value: entry.number,
          disabled: entry.number === version.number,
          label: (
            <span className="flex items-center gap-2">
              <strong>
                V{entry.number}
                {entry.number === head ? ' · 最新' : ''}
              </strong>
              <span className="min-w-0 flex-1 truncate">{entry.reason}</span>
              <span>{yuan(entry.total_minor)}</span>
            </span>
          ),
        }))}
      />
      {version.number > 1 && (
        <Disclosure
          key={version.number}
          className="mt-2.5"
          defaultOpen={version.changes.length > 0}
          label="与上一版本比较"
        >
          <div className="delta">
            <span>费用变化</span>
            <strong>{signed(version.price_delta_minor ?? 0)}</strong>
          </div>
          {version.changes.length ? (
            <ol className="change-list">
              {version.changes.map((change, i) => (
                <li key={i}>
                  <small>{changeNames[change.kind]}</small>
                  <strong>{change.label}</strong>
                  <span>
                    {change.before ?? '—'} → {change.after ?? '—'}
                  </span>
                </li>
              ))}
            </ol>
          ) : (
            <p className="muted">价格、时间和安排没有变化。</p>
          )}
        </Disclosure>
      )}
    </section>
  )
}

export function Itinerary({
  version,
  head,
  history,
  busy,
  error,
  onBack,
  onExecution,
  onLock,
  onHistory,
  onEdit,
  onSelect,
  onRefresh,
}: {
  version: Version
  head: number
  history: HistoryEntry[]
  busy: string
  error: string
  onBack: () => void
  onExecution: () => void
  onLock: (id: string, locked: boolean) => void
  onHistory: (number: number) => void
  onEdit: (text: string) => void
  onSelect: (adjustment: Adjustment) => void
  onRefresh: () => void
}) {
  const [index, setIndex] = useState(0)
  const [prompt, setPrompt] = useState('')
  const [dismissed, setDismissed] = useState(false)
  const { plan, requirements } = version
  const day = plan.days[index] ?? plan.days[0]
  const locked = new Set(
    version.locks.flatMap((pin) => [pin.leg?.id ?? pin.stay?.id ?? pin.activity?.id ?? '']),
  )
  const readonly = version.number !== head
  const disabled = !!busy || readonly
  const send = (event: FormEvent) => {
    event.preventDefault()
    if (prompt.trim() && !disabled) onEdit(prompt.trim())
  }
  return (
    <>
      <div className="page-heading page-heading--actions">
        <div>
          <Button type="link" size="small" className="itinerary-back" onClick={onBack}>
            <ArrowLeft size={16} /> 返回行程列表
          </Button>
          <h1>
            {plan.days.length} 天{requirements.destination}自由行
          </h1>
          <p>
            {requirements.origin} → {requirements.destination} ·{' '}
            {shortDate(requirements.start_date)}–{shortDate(requirements.end_date)} ·{' '}
            {requirements.travelers} 人
          </p>
        </div>
        <div className="result-status">
          <Button aria-haspopup="dialog" onClick={onExecution}>
            <ListTree size={15} /> 执行过程
          </Button>
          <PlanStatus status={plan.status} />
          <span>
            版本 V{version.number} · {locked.size} 项锁定
          </span>
        </div>
      </div>
      {readonly && (
        <Alert
          className="mt-3"
          type="info"
          title={`正在查看历史版本 V${version.number}`}
          action={
            <Button type="link" size="small" onClick={() => onHistory(head)}>
              返回最新版本 <ArrowRight size={15} />
            </Button>
          }
        />
      )}
      {error && <Alert className="mt-3" type="error" showIcon title={error} />}
      {busy && <Pending className="mt-3">{busy}</Pending>}

      <div className="result-layout">
        <div className="grid grid-cols-1 gap-[17px]">
          <section className="panel timeline-panel">
            <div className="section-line">
              <h2>
                <CalendarDays size={20} /> 每日行程
              </h2>
              <span className="muted">
                <Clock3 size={14} /> 北京时间 UTC+8
              </span>
            </div>
            <div className="my-4 overflow-x-auto">
              <Segmented<number>
                aria-label="选择查看日期"
                value={plan.days.indexOf(day)}
                onChange={setIndex}
                options={plan.days.map((entry, order) => ({
                  value: order,
                  label: (
                    <span className="grid px-1 py-1 text-left leading-tight">
                      <strong>第 {order + 1} 天</strong>
                      <small>{shortDate(entry.date)}</small>
                    </span>
                  ),
                }))}
              />
            </div>
            <div className="section-line day-heading">
              <h3>
                {shortDate(day.date)} · {dateInfo(day.date)}
              </h3>
              <span className="muted">
                {day.events.filter((event) => event.kind === 'activity').length} 项活动
              </span>
            </div>
            <Timeline day={day} locked={locked} disabled={disabled} onLock={onLock} />
          </section>
          <Alternatives
            version={version}
            day={index + 1}
            locked={locked}
            disabled={disabled}
            onSelect={onSelect}
          />
        </div>
        <aside className="grid grid-cols-1 gap-[17px]">
          <section className="panel sidebar-panel revise">
            <div className="section-line">
              <h2>调整行程</h2>
              <Sparkles size={18} />
            </div>
            <form onSubmit={send}>
              <label className="sr-only" htmlFor="revision">
                用自然语言说明调整
              </label>
              <Input.TextArea
                id="revision"
                rows={3}
                value={prompt}
                maxLength={300}
                disabled={disabled}
                placeholder="例如，保持航班，换一家更便宜的酒店"
                onChange={(event) => setPrompt(event.target.value)}
              />
              {!dismissed && !readonly && (
                <div className="prompt-suggestions">
                  <Button
                    size="small"
                    disabled={disabled}
                    onClick={() => setPrompt('换一家更便宜的酒店')}
                  >
                    换个便宜酒店
                  </Button>
                  <Button
                    size="small"
                    disabled={disabled}
                    onClick={() => setPrompt('第二天轻松一点')}
                  >
                    第二天少安排一点
                  </Button>
                  <Button
                    type="text"
                    size="small"
                    aria-label="隐藏修改示例"
                    onClick={() => setDismissed(true)}
                  >
                    <X size={14} />
                  </Button>
                </div>
              )}
              <Button type="primary" block htmlType="submit" disabled={disabled || !prompt.trim()}>
                应用修改 <Send size={15} />
              </Button>
            </form>
          </section>
          <Costs version={version} />
          <Review version={version} onRefresh={onRefresh} disabled={disabled} />
          <VersionPanel version={version} head={head} history={history} onHistory={onHistory} />
        </aside>
      </div>
    </>
  )
}
