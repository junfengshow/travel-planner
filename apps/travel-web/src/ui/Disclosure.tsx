import { Collapse } from 'antd'
import type { ReactNode } from 'react'

export function Disclosure({
  label,
  children,
  defaultOpen = false,
  className,
}: {
  label: ReactNode
  children: ReactNode
  defaultOpen?: boolean
  className?: string
}) {
  return (
    <Collapse
      className={className}
      size="small"
      expandIconPlacement="end"
      defaultActiveKey={defaultOpen ? ['details'] : []}
      items={[{ key: 'details', label, children }]}
    />
  )
}
