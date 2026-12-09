import { Tag, type TableColumnsType } from 'antd'
import { formatDuration, formatTimestamp } from '../../format/time'
import { LogTable } from '../LogTable'

type SystemLog = {
  timestamp: string
  event: 'http_request' | 'service_started' | 'service_stopped'
  level: 'info' | 'warning' | 'error'
  request_id: string | null
  method: string | null
  route: string | null
  status_code: number | null
  duration_ms: number | null
  error_type: string | null
}

const levels = {
  info: { label: '信息', color: 'default' },
  warning: { label: '警告', color: 'warning' },
  error: { label: '错误', color: 'error' },
}

const columns: TableColumnsType<SystemLog> = [
  { title: '时间', key: 'timestamp', render: (_, entry) => formatTimestamp(entry.timestamp) },
  {
    title: '级别',
    key: 'level',
    render: (_, entry) => <Tag color={levels[entry.level].color}>{levels[entry.level].label}</Tag>,
  },
  {
    title: '事件',
    key: 'event',
    rowScope: 'row',
    render: (_, entry) =>
      entry.event === 'http_request' ? (
        <>
          {entry.method} {entry.route ?? '未匹配路由'}
          {entry.error_type && <small className="muted block">{entry.error_type}</small>}
        </>
      ) : entry.event === 'service_started' ? (
        '服务启动'
      ) : (
        '服务停止'
      ),
  },
  { title: 'HTTP 状态', key: 'status', render: (_, entry) => entry.status_code ?? '—' },
  {
    title: '耗时',
    key: 'duration',
    render: (_, entry) => formatDuration(entry.duration_ms) || '—',
  },
  {
    title: '请求 ID',
    key: 'request',
    render: (_, entry) => (entry.request_id ? <code>{entry.request_id}</code> : '—'),
  },
]

export function SystemLogTable() {
  return (
    <LogTable<SystemLog>
      path="/logs/system"
      title="系统日志"
      columns={columns}
      rowKey={(entry) => entry.request_id ?? entry.timestamp + entry.event}
    />
  )
}
