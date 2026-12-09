import { Alert, Tag } from 'antd'
import { Cpu, Database, Wrench } from 'lucide-react'
import { formatDuration } from '../../format/time'
import { Disclosure } from '../../ui/Disclosure'
import { roundLabel, stepLabel, stepStatusColor, stepStatusLabel } from './stepLabels'
import type { ExecutionStep } from './types'
import './execution.css'

export function ExecutionPayload({ label, data }: { label: string; data: unknown }) {
  return (
    <div className="execution-payload">
      <h4>{label}</h4>
      <pre tabIndex={0}>{JSON.stringify(data, null, 2)}</pre>
    </div>
  )
}

function StepDetail({
  step,
  childrenByParent,
  openDetail = false,
}: {
  step: ExecutionStep
  childrenByParent: Map<number | null, ExecutionStep[]>
  openDetail?: boolean
}) {
  const children = childrenByParent.get(step.id) ?? []
  const Icon = step.kind === 'agent' ? Cpu : step.kind === 'tool' ? Wrench : Database
  const hasPayload = step.input !== null || step.output !== null
  const expandable = !!(step.error || hasPayload || children.length)
  const label = (
    <span className="flex min-w-0 flex-wrap items-center gap-2">
      <Icon size={16} />
      <strong>{stepLabel(step)}</strong>
      <span className="execution-step-meta">
        {step.round !== null && <span>{roundLabel(step.round)}</span>}
        {step.duration_ms !== null && <span>{formatDuration(step.duration_ms)}</span>}
        <Tag color={stepStatusColor[step.status]} data-status={step.status} className="m-0">
          {stepStatusLabel[step.status]}
        </Tag>
      </span>
    </span>
  )
  if (!expandable) {
    return (
      <li className="execution-step">
        <div className="execution-step-line">{label}</div>
      </li>
    )
  }
  return (
    <li className="min-w-0">
      <Disclosure label={label} defaultOpen={openDetail || children.length > 0}>
        <div className="execution-step-body">
          {step.error && <Alert type="error" title={step.error} />}
          {hasPayload && (
            <Disclosure
              label="输入与输出"
              defaultOpen={openDetail || step.kind === 'tool' || step.kind === 'snapshot'}
            >
              {step.input !== null && <ExecutionPayload label="输入" data={step.input} />}
              {step.output !== null && <ExecutionPayload label="输出" data={step.output} />}
            </Disclosure>
          )}
          {children.length > 0 && (
            <ol className="execution-steps execution-substeps">
              {children.map((child) => (
                <StepDetail key={child.id} step={child} childrenByParent={childrenByParent} />
              ))}
            </ol>
          )}
        </div>
      </Disclosure>
    </li>
  )
}

export function ExecutionSteps({ steps, rootId }: { steps: ExecutionStep[]; rootId?: number }) {
  const childrenByParent = new Map<number | null, ExecutionStep[]>()
  for (const step of steps) {
    const children = childrenByParent.get(step.parent_id)
    if (children) children.push(step)
    else childrenByParent.set(step.parent_id, [step])
  }
  const roots = childrenByParent.get(null) ?? []
  return (
    <ol className="execution-steps">
      {roots
        .filter((step) => rootId === undefined || step.id === rootId)
        .map((step) => (
          <StepDetail
            key={step.id}
            step={step}
            childrenByParent={childrenByParent}
            openDetail={rootId !== undefined}
          />
        ))}
    </ol>
  )
}
