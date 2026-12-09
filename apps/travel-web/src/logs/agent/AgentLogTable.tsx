import { Pending } from '../../ui/Pending'
import { Alert, Button, Table, type TableColumnsType } from 'antd'
import { useEffect, useState } from 'react'
import { ChevronDown, ChevronUp } from 'lucide-react'
import { WorkspaceLink, type Navigate } from '../../admin/AdminShell'
import { api } from '../../api'
import { formatDuration, formatTimestamp } from '../../format/time'
import { LogTable } from '../LogTable'
import { ExecutionStatusTag, operationLabel } from './ExecutionDetails'
import { ExecutionWorkflow } from './ExecutionWorkflow'
import type { AgentLog, ExecutionRun } from './types'

function AgentRunDetails({ id }: { id: string }) {
  const [run, setRun] = useState<ExecutionRun | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let active = true
    api<ExecutionRun>(`/logs/agent/${encodeURIComponent(id)}`)
      .then((record) => {
        if (active) setRun(record)
      })
      .catch((failure: Error) => {
        if (active) setError(failure.message)
      })
    return () => {
      active = false
    }
  }, [id, attempt])

  if (error)
    return (
      <Alert
        type="error"
        title={error}
        showIcon
        action={
          <Button
            type="link"
            size="small"
            onClick={() => {
              setError('')
              setAttempt((value) => value + 1)
            }}
          >
            重试
          </Button>
        }
      />
    )
  if (!run) return <Pending>正在读取执行步骤</Pending>
  if (!run.steps.length) return <p className="muted">暂无执行步骤</p>
  return <ExecutionWorkflow run={run} />
}

export function AgentLogTable({ onNavigate }: { onNavigate: Navigate }) {
  const columns: TableColumnsType<AgentLog> = [
    {
      title: '开始时间',
      key: 'started_at',
      render: (_, entry) => formatTimestamp(entry.started_at),
    },
    {
      title: '执行',
      key: 'operation',
      rowScope: 'row',
      render: (_, entry) => operationLabel(entry.operation),
    },
    {
      title: '状态',
      key: 'status',
      render: (_, entry) => <ExecutionStatusTag status={entry.status} />,
    },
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
    {
      title: '行程',
      key: 'trip',
      render: (_, entry) =>
        entry.trip_id ? (
          <WorkspaceLink
            buttonType="link"
            page={{ name: 'trip', tripId: entry.trip_id }}
            onNavigate={onNavigate}
          >
            {entry.version === null ? '查看行程' : `查看行程 · V${entry.version}`}
          </WorkspaceLink>
        ) : (
          '—'
        ),
    },
    Table.EXPAND_COLUMN,
  ]
  return (
    <LogTable<AgentLog>
      path="/logs/agent"
      title="Agent 执行日志"
      columns={columns}
      rowKey={(entry) => entry.id}
      clearDescription="将清空运行日志中的全部 Agent 记录。行程详情中的执行过程仍可查看。"
      expandable={{
        columnTitle: '操作',
        expandedRowClassName: 'log-details-row',
        expandedRowRender: (entry, _, __, expanded) =>
          expanded ? (
            <div id={`agent-run-${entry.id}`}>
              <AgentRunDetails id={entry.id} />
            </div>
          ) : null,
      }}
      components={{
        ExpandIcon: ({ type, expanded, onClick, record }) =>
          type === 'row' ? (
            <Button
              type="link"
              size="small"
              aria-expanded={expanded}
              aria-controls={expanded ? `agent-run-${record.id}` : undefined}
              icon={expanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
              onClick={onClick}
            >
              执行步骤
            </Button>
          ) : null,
      }}
    />
  )
}
