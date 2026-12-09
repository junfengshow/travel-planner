import { Pending } from '../../ui/Pending'
import { Segmented, Select } from 'antd'
import { lazy, Suspense, useMemo, useState } from 'react'
import { buildExecutionGraph } from './executionGraph'
import { ExecutionSteps } from './ExecutionSteps'
import { roundLabel, stepLabel } from './stepLabels'
import type { ExecutionRun, ExecutionStep } from './types'

const WorkflowCanvas = lazy(() => import('../../workflow/WorkflowCanvas'))

function RecordedWorkflow({ steps, roots }: { steps: ExecutionStep[]; roots: ExecutionStep[] }) {
  const [view, setView] = useState<'graph' | 'list'>('graph')
  const [round, setRound] = useState('all')
  const [selected, setSelected] = useState<string>()
  const rounds = [
    ...new Set(roots.flatMap((step) => (step.round === null ? [] : [step.round]))),
  ].sort((left, right) => left - right)
  const visible = useMemo(
    () => (round === 'all' ? roots : roots.filter((step) => step.round === Number(round))),
    [round, roots],
  )
  const { nodes, edges } = useMemo(() => buildExecutionGraph(visible), [visible])
  const active =
    visible.find((step) => String(step.id) === selected) ??
    visible.find((step) => step.status === 'error' || step.status === 'timeout') ??
    visible[0]
  return (
    <div className="grid min-w-0 gap-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Segmented<'graph' | 'list'>
          aria-label="执行视图"
          size="small"
          options={[
            { label: '流程图', value: 'graph' },
            { label: '步骤列表', value: 'list' },
          ]}
          value={view}
          onChange={setView}
        />
        {view === 'graph' && rounds.length > 1 && (
          <Select<string>
            aria-label="执行轮次"
            size="small"
            value={round}
            options={[
              { label: '全部轮次', value: 'all' },
              ...rounds.map((number) => ({ label: roundLabel(number), value: String(number) })),
            ]}
            onChange={(value) => {
              setRound(value)
              setSelected(undefined)
            }}
          />
        )}
      </div>
      {view === 'graph' ? (
        <>
          <Suspense fallback={<Pending>正在加载流程图</Pending>}>
            <WorkflowCanvas
              key={round}
              label="实际执行流程"
              nodes={nodes}
              edges={edges}
              selection={{ id: String(active.id), onSelect: setSelected }}
            />
          </Suspense>
          <h3 aria-live="polite" className="text-[13px] text-muted">
            {stepLabel(active)} · 步骤详情
          </h3>
          <ExecutionSteps steps={steps} rootId={active.id} />
        </>
      ) : (
        <ExecutionSteps steps={steps} />
      )}
    </div>
  )
}

export function ExecutionWorkflow({ run }: { run: ExecutionRun }) {
  const roots = useMemo(() => run.steps.filter((step) => step.parent_id === null), [run.steps])
  if (run.source === 'snapshot' || roots.length === 0) return <ExecutionSteps steps={run.steps} />
  return <RecordedWorkflow steps={run.steps} roots={roots} />
}
