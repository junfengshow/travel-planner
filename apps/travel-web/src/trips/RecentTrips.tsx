import { Button, Empty, Table, type TableColumnsType } from 'antd'
import { ArrowRight, CalendarDays, List, ListTree, Plus, Route } from 'lucide-react'
import { WorkspaceLink, type Navigate } from '../admin/AdminShell'
import { shortDate, yuan } from '../api'
import type { RecentTrip } from './recent'
import { PlanStatus } from './PlanStatus'
import './recent.css'

export function RecentTrips({
  trips,
  onNavigate,
  onExecution,
}: {
  trips: RecentTrip[]
  onNavigate: Navigate
  onExecution: (tripId: string) => void
}) {
  const columns: TableColumnsType<RecentTrip> = [
    {
      title: '行程',
      key: 'route',
      rowScope: 'row',
      render: (_, trip) => (
        <span className="recent-route">
          <Route size={16} /> {trip.origin} → {trip.destination}
        </span>
      ),
    },
    {
      title: '旅行日期',
      key: 'dates',
      render: (_, trip) => (
        <span className="inline-flex items-center gap-1">
          <CalendarDays size={14} /> {shortDate(trip.startDate)}–{shortDate(trip.endDate)}
        </span>
      ),
    },
    { title: '状态', key: 'status', render: (_, trip) => <PlanStatus status={trip.status} /> },
    {
      title: '费用',
      key: 'cost',
      render: (_, trip) => (
        <>
          {yuan(trip.totalMinor)}
          {!trip.costComplete && <small className="block text-muted">已知费用</small>}
        </>
      ),
    },
    { title: '版本', key: 'version', render: (_, trip) => `V${trip.version}` },
    {
      title: '操作',
      key: 'actions',
      render: (_, trip) => (
        <div className="flex items-center gap-2">
          <WorkspaceLink
            page={{ name: 'trip', tripId: trip.tripId }}
            onNavigate={onNavigate}
            buttonType="link"
          >
            查看 <ArrowRight size={14} />
          </WorkspaceLink>
          <Button
            type="link"
            size="small"
            aria-haspopup="dialog"
            icon={<ListTree size={14} />}
            onClick={() => onExecution(trip.tripId)}
          >
            执行过程
          </Button>
        </div>
      ),
    },
  ]
  return (
    <>
      <div className="page-heading page-heading--actions">
        <h1>行程列表</h1>
        <WorkspaceLink page={{ name: 'create' }} onNavigate={onNavigate} buttonType="primary">
          <Plus size={16} /> 新建行程
        </WorkspaceLink>
      </div>
      <section className="panel overflow-hidden" aria-labelledby="recent-title">
        <div className="recent-heading">
          <h2 id="recent-title">
            <List size={18} /> 最近行程
          </h2>
          <span className="muted">{trips.length} 条记录</span>
        </div>
        {trips.length ? (
          <div className="min-w-0" role="region" aria-label="行程表格" tabIndex={0}>
            <Table<RecentTrip>
              columns={columns}
              dataSource={trips}
              rowKey="tripId"
              pagination={false}
              size="small"
              scroll={{ x: 'max-content' }}
            />
          </div>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无行程" />
        )}
      </section>
    </>
  )
}
