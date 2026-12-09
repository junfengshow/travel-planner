import { Alert, Tag } from 'antd'
import { formatDuration, formatTimestamp } from '../../format/time'
import { Disclosure } from '../../ui/Disclosure'
import { ExecutionPayload } from './ExecutionSteps'
import { ExecutionWorkflow } from './ExecutionWorkflow'
import type { ExecutionRun, ExecutionSummary } from './types'

const operationNames: Record<string, string> = {
  requirements: '确认旅行约束',
  generate: '生成行程',
  edit: '修改行程',
  lock: '更新锁定项',
  refresh: '重查报价和缺失数据',
  snapshot: '历史快照',
}
const runStatus = {
  ready: '完成',
  partial: '部分结果',
  conflict: '存在冲突',
  failed: '失败',
  needs_input: '待补充需求',
}

export function operationLabel(operation: string) {
  return operationNames[operation] ?? operation
}

export function runLabel(run: ExecutionSummary) {
  const version = run.version ? `V${run.version}` : runStatus[run.status]
  return `${version} · ${operationLabel(run.operation)} · ${formatTimestamp(run.started_at)}`
}

export function ExecutionStatusTag({ status }: { status: ExecutionSummary['status'] }) {
  const color = {
    ready: 'success',
    partial: 'warning',
    conflict: 'error',
    failed: 'error',
    needs_input: 'warning',
  }[status]
  return (
    <Tag color={color} data-status={status} className="m-0">
      {runStatus[status]}
    </Tag>
  )
}

export function ExecutionDetails({ run }: { run: ExecutionRun }) {
  return (
    <div className="grid gap-3">
      <div className="execution-info">
        <ExecutionStatusTag status={run.status} />
        {run.duration_ms !== null && (
          <span className="muted">共 {formatDuration(run.duration_ms)}</span>
        )}
      </div>
      {run.source === 'snapshot' && (
        <Alert type="warning" title="历史快照，仅包含当时已保存的行程与候选结果。" />
      )}
      {run.error && <Alert type="error" showIcon title={run.error} />}
      {run.input !== null && (
        <Disclosure label={run.source === 'snapshot' ? '已保存的需求' : '用户输入'}>
          <ExecutionPayload label="请求" data={run.input} />
        </Disclosure>
      )}
      {run.steps.length > 0 && <ExecutionWorkflow run={run} />}
    </div>
  )
}
