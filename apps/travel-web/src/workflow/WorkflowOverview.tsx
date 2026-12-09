import { MarkerType, type BuiltInEdge } from '@xyflow/react'
import {
  Check,
  Compass,
  GitFork,
  Hotel,
  Plane,
  RotateCcw,
  Route,
  ShieldCheck,
  Sparkles,
  Ticket,
} from 'lucide-react'
import { useState } from 'react'
import { RevisionPromptEditor } from './RevisionPromptEditor'
import WorkflowCanvas, { type WorkflowNode } from './WorkflowCanvas'
import { WorkflowNodeInspector } from './WorkflowNodeInspector'

const revisionNodeId = 'interpret_revision'
// 流程总览对应后端 dispatch 和 retry。各搜索分支由需求和锁定项决定。
const stages: {
  id: string
  x: number
  y: number
  width?: number
  data: WorkflowNode['data']
}[] = [
  { id: 'requirements', x: 0, y: 0, data: { label: '需求 Agent', icon: Compass } },
  {
    id: revisionNodeId,
    x: 145,
    y: 0,
    width: 138,
    data: { label: '解析修改指令', icon: Sparkles },
  },
  { id: 'dispatch', x: 0, y: 61, data: { label: '按需分派', icon: GitFork, sideHandles: true } },
  {
    id: 'transport',
    x: -94,
    y: 122,
    width: 86,
    data: { label: '出行', icon: Plane, tone: 'search' },
  },
  { id: 'stay', x: 0, y: 122, width: 86, data: { label: '住宿', icon: Hotel, tone: 'search' } },
  {
    id: 'activity',
    x: 94,
    y: 122,
    width: 86,
    data: { label: '游玩', icon: Ticket, tone: 'search' },
  },
  { id: 'itinerary', x: 0, y: 183, data: { label: '行程 Agent', icon: Route } },
  {
    id: 'check',
    x: 0,
    y: 244,
    data: { label: '检查 Agent', icon: ShieldCheck, sideHandles: true },
  },
  {
    id: 'prepare_retry',
    x: 127,
    y: 244,
    width: 106,
    data: { label: '定向重排', icon: RotateCcw, tone: 'retry', sideHandles: true },
  },
  { id: 'result', x: 0, y: 305, data: { label: '返回结果', icon: Check } },
]
const nodes: WorkflowNode[] = stages.map(({ id, x, y, width = 120, data }) => ({
  id,
  type: 'workflow',
  position: { x, y },
  width,
  height: 38,
  data,
}))

const edges: BuiltInEdge[] = [
  { id: 'requirements-dispatch', source: 'requirements', target: 'dispatch' },
  // 自然语言修改先解析指令，再带着已有需求进入按需分派。
  {
    id: 'revision-dispatch',
    source: revisionNodeId,
    target: 'dispatch',
    type: 'smoothstep',
    pathOptions: { offset: 10 },
    style: { stroke: '#8290a8', strokeWidth: 1.5, strokeDasharray: '4 3' },
  },
  ...['transport', 'stay', 'activity'].flatMap((scope) => [
    { id: `dispatch-${scope}`, source: 'dispatch', target: scope },
    { id: `${scope}-itinerary`, source: scope, target: 'itinerary' },
  ]),
  { id: 'itinerary-check', source: 'itinerary', target: 'check' },
  { id: 'check-result', source: 'check', target: 'result' },
]
const retryColor = '#a47538'
const retryEdgeStyle = {
  style: { stroke: retryColor, strokeWidth: 1.5, strokeDasharray: '4 3' },
  markerEnd: { type: MarkerType.ArrowClosed, width: 13, height: 13, color: retryColor },
}
edges.push(
  {
    id: 'check-prepare-retry',
    source: 'check',
    sourceHandle: 'right-out',
    target: 'prepare_retry',
    targetHandle: 'left',
    type: 'straight',
    ...retryEdgeStyle,
  },
  {
    id: 'retry-dispatch',
    source: 'prepare_retry',
    sourceHandle: 'right-out',
    target: 'dispatch',
    targetHandle: 'right-in',
    type: 'smoothstep',
    pathOptions: { offset: 15, borderRadius: 6 },
    ...retryEdgeStyle,
  },
)

export default function WorkflowOverview() {
  const [selected, setSelected] = useState(revisionNodeId)
  return (
    <div className="grid min-w-0 items-start gap-4 min-[1100px]:grid-cols-[minmax(0,1.15fr)_minmax(300px,1fr)]">
      <div className="panel p-3">
        <WorkflowCanvas
          label="行程规划工作流"
          nodes={nodes}
          edges={edges}
          overview
          selection={{ id: selected, onSelect: setSelected }}
        />
      </div>
      <WorkflowNodeInspector nodes={nodes} selected={selected} onSelect={setSelected}>
        <div hidden={selected !== revisionNodeId}>
          <RevisionPromptEditor />
        </div>
      </WorkflowNodeInspector>
    </div>
  )
}
