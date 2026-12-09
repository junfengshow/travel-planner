import type { Edge } from '@xyflow/react'
import {
  Compass,
  Cpu,
  Hotel,
  Plane,
  RotateCcw,
  Route,
  ShieldCheck,
  Sparkles,
  Ticket,
} from 'lucide-react'
import { formatDuration } from '../../format/time'
import type { WorkflowNode } from '../../workflow/WorkflowCanvas'
import { roundLabel, stepLabel, stepStatusColor, stepStatusLabel } from './stepLabels'
import type { ExecutionStep } from './types'

const searchScopes = ['transport', 'stay', 'activity']
const agentIcons: Record<string, WorkflowNode['data']['icon']> = {
  requirements: Compass,
  transport: Plane,
  stay: Hotel,
  activity: Ticket,
  itinerary: Route,
  check: ShieldCheck,
  prepare_retry: RotateCcw,
  interpret_revision: Sparkles,
}

function isSearch(step: ExecutionStep) {
  return step.kind === 'agent' && searchScopes.includes(step.name)
}

export function buildExecutionGraph(roots: ExecutionStep[]) {
  const rows: ExecutionStep[][] = []
  // 第一步，把同轮相邻的并行搜索排在同一行。工具调用保留在父步骤详情中。
  for (const step of [...roots].sort((left, right) => left.id - right.id)) {
    const previous = rows.at(-1)
    if (previous && isSearch(previous[0]) && isSearch(step) && previous[0].round === step.round) {
      previous.push(step)
    } else {
      rows.push([step])
    }
  }

  // 第二步，只连相邻两行，显示并行分支的分派和汇总关系。
  const edges: Edge[] = []
  const nodes = rows.flatMap((row, rowIndex) => {
    if (row.length > 1) {
      row.sort((left, right) => searchScopes.indexOf(left.name) - searchScopes.indexOf(right.name))
    }
    return row.map((step, column): WorkflowNode => {
      const id = String(step.id)
      for (const upstream of rows[rowIndex - 1] ?? []) {
        edges.push({ id: `${upstream.id}-${id}`, source: String(upstream.id), target: id })
      }
      return {
        id,
        type: 'workflow',
        position: { x: (column - (row.length - 1) / 2) * 186, y: rowIndex * 96 },
        width: 164,
        height: 60,
        data: {
          label: stepLabel(step),
          icon: agentIcons[step.name] ?? Cpu,
          tone: isSearch(step) ? 'search' : step.name === 'prepare_retry' ? 'retry' : undefined,
          status: {
            value: step.status,
            label: stepStatusLabel[step.status],
            color: stepStatusColor[step.status],
          },
          round: step.round !== null ? roundLabel(step.round) : undefined,
          duration: formatDuration(step.duration_ms),
        },
      }
    })
  })
  return { nodes, edges }
}
