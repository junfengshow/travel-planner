import { Spin } from 'antd'
import type { ReactNode } from 'react'

export function Pending({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <div className={`flex items-center gap-2 text-[13px] text-muted ${className}`} role="status">
      <Spin size="small" />
      <span>{children}</span>
    </div>
  )
}
