import {
  Background,
  Handle,
  MarkerType,
  Panel,
  Position,
  ReactFlow,
  useReactFlow,
  useViewportStore,
  type Edge,
  type FitViewOptions,
  type Node,
  type NodeOrigin,
  type NodeProps,
} from '@xyflow/react'
import { Button, Space, Tag } from 'antd'
import { Maximize, Minus, Plus, type LucideIcon } from 'lucide-react'
import { createContext, useContext } from 'react'

type WorkflowNodeData = {
  label: string
  icon: LucideIcon
  tone?: 'search' | 'retry'
  status?: { value: string; label: string; color: string }
  round?: string
  duration?: string
  sideHandles?: boolean
}

export type WorkflowNode = Node<WorkflowNodeData, 'workflow'>

type WorkflowSelection = { id: string; onSelect: (id: string) => void }
// 选中状态独立于图数据，切换详情时保留 React Flow 已测量的节点和连线。
const SelectionContext = createContext<WorkflowSelection | undefined>(undefined)

function WorkflowNodeCard({ id, data }: NodeProps<WorkflowNode>) {
  const selection = useContext(SelectionContext)
  const Icon = data.icon
  const iconTone =
    data.tone === 'search'
      ? 'bg-[#eaf1fb] text-[#365785]'
      : data.tone === 'retry'
        ? 'bg-[#fff4df] text-[#754d29]'
        : 'bg-accent-soft text-accent'
  const content = (
    <>
      <span className="flex min-w-0 items-center gap-1.5">
        <span className={`grid size-6 shrink-0 place-items-center rounded-md ${iconTone}`}>
          <Icon size={14} aria-hidden="true" />
        </span>
        <strong className="min-w-0 truncate text-[14px] font-[650]" title={data.label}>
          {data.label}
        </strong>
        {data.round && (
          <span className="ml-auto shrink-0 text-[11px] leading-none text-muted">{data.round}</span>
        )}
      </span>
      {data.status && (
        <span className="flex items-center justify-between gap-1 pl-[30px]">
          <Tag
            color={data.status.color}
            data-status={data.status.value}
            className="m-0 whitespace-nowrap"
          >
            {data.status.label}
          </Tag>
          {data.duration && (
            <span className="text-[11px] whitespace-nowrap text-muted">{data.duration}</span>
          )}
        </span>
      )}
    </>
  )
  const base = 'grid size-full content-center gap-1 rounded-lg border px-2 text-left text-ink'
  const active = selection?.id === id
  const appearance = active ? 'border-accent! bg-accent-soft!' : ''
  const handleClass = 'pointer-events-none opacity-0'
  return (
    <>
      {selection ? (
        <Button
          aria-pressed={active}
          onClick={() => selection.onSelect(id)}
          className={`nopan nodrag pointer-events-auto grid! size-full! content-center! items-stretch! justify-stretch! gap-1 px-2! text-left! ${appearance}`}
        >
          {content}
        </Button>
      ) : (
        <div className={`${base} border-line bg-white`}>{content}</div>
      )}
      <Handle type="target" id="top" position={Position.Top} className={handleClass} />
      <Handle type="source" id="bottom" position={Position.Bottom} className={handleClass} />
      {data.sideHandles && (
        <>
          <Handle type="target" id="left" position={Position.Left} className={handleClass} />
          <Handle type="target" id="right-in" position={Position.Right} className={handleClass} />
          <Handle type="source" id="right-out" position={Position.Right} className={handleClass} />
        </>
      )}
    </>
  )
}

const nodeTypes = { workflow: WorkflowNodeCard }
const nodeOrigin: NodeOrigin = [0.5, 0]
const connectorColor = '#8290a8'
const defaultEdgeOptions = {
  type: 'smoothstep',
  sourceHandle: 'bottom',
  targetHandle: 'top',
  markerEnd: { type: MarkerType.ArrowClosed, width: 13, height: 13, color: connectorColor },
  style: { stroke: connectorColor, strokeWidth: 1.5 },
}
const executionFit: FitViewOptions<WorkflowNode> = {
  padding: { x: '5%', top: '6%', bottom: '14%' },
  maxZoom: 1,
}
const overviewFit: FitViewOptions<WorkflowNode> = {
  padding: { top: '11px', right: '16px', bottom: '40px', left: '9px' },
  maxZoom: 1.45,
}
const minZoom = 0.22
const maxZoom = 1.8

function CanvasActions({ fitOptions }: { fitOptions: FitViewOptions<WorkflowNode> }) {
  const { zoomIn, zoomOut, fitView } = useReactFlow<WorkflowNode>()
  const zoom = useViewportStore((state) => state.transform[2])
  return (
    <Panel position="bottom-left" className="nopan nodrag">
      <Space.Compact size="small" role="group" aria-label="关系图视图操作">
        <Button
          aria-label="放大"
          title="放大"
          icon={<Plus size={15} />}
          disabled={zoom >= maxZoom}
          onClick={() => void zoomIn()}
        />
        <Button
          aria-label="缩小"
          title="缩小"
          icon={<Minus size={15} />}
          disabled={zoom <= minZoom}
          onClick={() => void zoomOut()}
        />
        <Button
          aria-label="适应画布"
          title="适应画布"
          icon={<Maximize size={15} />}
          onClick={() => void fitView(fitOptions)}
        />
      </Space.Compact>
    </Panel>
  )
}

export default function WorkflowCanvas({
  label,
  nodes,
  edges,
  overview = false,
  selection,
}: {
  label: string
  nodes: WorkflowNode[]
  edges: Edge[]
  overview?: boolean
  selection?: WorkflowSelection
}) {
  const fitOptions = overview ? overviewFit : executionFit
  return (
    <div
      role="region"
      aria-label={label}
      className={`min-w-0 overflow-hidden rounded-lg border border-line bg-surface ${overview ? 'h-[clamp(380px,62dvh,600px)]' : 'h-[min(55dvh,440px)] min-h-[280px]'}`}
    >
      <SelectionContext.Provider value={selection}>
        <ReactFlow<WorkflowNode>
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          nodeOrigin={nodeOrigin}
          defaultEdgeOptions={defaultEdgeOptions}
          forceColorMode="light"
          fitView
          fitViewOptions={fitOptions}
          minZoom={minZoom}
          maxZoom={maxZoom}
          nodesDraggable={false}
          nodesConnectable={false}
          edgesReconnectable={false}
          elementsSelectable={false}
          nodesFocusable={false}
          edgesFocusable={false}
          deleteKeyCode={null}
          zoomOnScroll={false}
          zoomOnDoubleClick={false}
          preventScrolling={false}
        >
          <Background gap={16} size={1} color="#d8e0ec" />
          <CanvasActions fitOptions={fitOptions} />
        </ReactFlow>
      </SelectionContext.Provider>
    </div>
  )
}
