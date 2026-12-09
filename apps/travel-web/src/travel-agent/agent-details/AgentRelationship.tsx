import type { Edge } from '@xyflow/react'
import {
  Compass,
  Database,
  MapPin,
  Route,
  ClipboardCheck,
  Wrench,
  type LucideIcon,
} from 'lucide-react'
import { useMemo } from 'react'
import WorkflowCanvas, { type WorkflowNode } from '../../workflow/WorkflowCanvas'
import type { AgentTool } from './types'

export const agentNode = 'agent'
export const fallbackNode = 'local-fallback'

const toolIcons: Record<string, LucideIcon> = {
  lookup_destination: MapPin,
  lookup_transport: Route,
  submit_itinerary: ClipboardCheck,
}

export function AgentRelationship({
  name,
  tools,
  selected,
  onSelect,
}: {
  name: string
  tools: AgentTool[]
  selected: string
  onSelect: (id: string) => void
}) {
  const { nodes, edges } = useMemo(() => {
    const children = [
      ...tools.map(({ id, name }) => ({ id, label: name, icon: toolIcons[id] ?? Wrench })),
      { id: fallbackNode, label: '本地规划回退', icon: Database },
    ]
    const distance = 167
    const nodes: WorkflowNode[] = [
      {
        id: agentNode,
        type: 'workflow',
        position: { x: ((children.length - 1) * distance) / 2, y: 0 },
        width: 180,
        height: 53,
        data: { label: name, icon: Compass },
      },
      ...children.map(({ id, label, icon }, index): WorkflowNode => ({
        id,
        type: 'workflow',
        position: { x: index * distance, y: 136 },
        width: 150,
        height: 47,
        data: { label, icon, tone: id === fallbackNode ? 'retry' : 'search' },
      })),
    ]
    // 这些连线表示 Agent 可以按需使用的能力，工具之间没有固定先后关系。
    const edges: Edge[] = children.map(({ id }) => ({
      id: `agent-${id}`,
      source: agentNode,
      target: id,
      ...(id === fallbackNode ? { style: { strokeDasharray: '5 4' } } : {}),
    }))
    return { nodes, edges }
  }, [name, tools])

  return (
    <WorkflowCanvas
      label="Agent 关系图"
      nodes={nodes}
      edges={edges}
      selection={{ id: selected, onSelect }}
    />
  )
}
