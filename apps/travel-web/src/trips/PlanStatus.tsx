import { Tag } from 'antd'
import { Check, CircleAlert } from 'lucide-react'
import type { PlanStatus as PlanStatusValue } from '../types'

const statuses: Record<PlanStatusValue, string> = {
  ready: '硬约束已通过',
  partial: '部分结果',
  conflict: '有待解决的冲突',
}

export function PlanStatus({ status }: { status: PlanStatusValue }) {
  const Icon = status === 'ready' ? Check : CircleAlert
  const color = { ready: 'success', partial: 'warning', conflict: 'error' }[status]
  return (
    <Tag color={color} icon={<Icon size={14} />} className="status-pill">
      {statuses[status]}
    </Tag>
  )
}
